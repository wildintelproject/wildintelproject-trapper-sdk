# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Reading the HTML pages of Django that Trapper answers: the CSRF token and why a form was rejected."""
from __future__ import annotations

import html
import json
import re
from typing import Any, Dict

_ATTRIBUTE_RE = re.compile(r"""([\w:-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'))?""")
_ERROR_BLOCK_RE = re.compile(
    r'<(div|ul|p|span)\b[^>]*?class="[^"]*\b(?:alert-danger|errorlist|invalid-feedback)\b[^"]*"[^>]*>',
    re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")
# A crispy-forms field error: ``<span id="error_1_id_acronym" class="help-block"><strong>...``
_FIELD_ERROR_RE = re.compile(
    r'<span[^>]*id="error_\d+_id_([\w-]+)"[^>]*class="help-block"[^>]*>\s*<strong>(.*?)</strong>',
    re.DOTALL,
)
# Trapper v2's admin (Unfold) renders import failures with these Tailwind-classed blocks.
_ADMIN_PANEL_RE = re.compile(r'<(div) class="[^"]*\bborder-red-600\b[^"]*">')
_ADMIN_COLUMNS_RE = re.compile(r'font-medium text-font-important-light[^"]*ml-2">(.*?)</span>', re.DOTALL)
_ADMIN_ROW_RE = re.compile(r'<tr class="hover:bg-base-50[^"]*">(.*?)</tr>', re.DOTALL)
_ADMIN_CELL_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)
_ADMIN_BOILERPLATE_RE = re.compile(
    r"Error:\s*Unfortunately, your table could not be imported;[^.]*\.\s*"
    r"(?:Please note that the number of reported errors is limited to \d+\.)?\s*"
)
_FRICTIONLESS_REPORT_RE = re.compile(r"const\s+report\s*=\s*(?=\{)")


def tag_attributes(html_text: str, tag: str) -> list[Dict[str, str]]:
    """The attributes of every ``<tag ...>``, in any order; one without a value (``selected``) maps to ``""``.

    Returns:
        One dict per tag, in the order of the page.
    """
    return [
        {name.lower(): html.unescape(double or single) for name, double, single in _ATTRIBUTE_RE.findall(inside)}
        for inside in re.findall(rf"""<{tag}\b((?:"[^"]*"|'[^']*'|[^'">])*)>""", html_text, re.IGNORECASE)
    ]


def csrf_token_from_html(html_text: str) -> str | None:
    """Scrape the CSRF token from a rendered Django form's hidden input.

    Fallback for servers where the token isn't (also) exposed as a
    ``csrftoken`` cookie — e.g. ``CSRF_USE_SESSIONS=True`` deployments,
    or a cookie dropped somewhere between us and Django (reverse proxy,
    an unfollowed redirect, ...).

    Args:
        html_text: Raw HTML body of a page containing ``{% csrf_token %}``.

    Returns:
        The token value if found, otherwise ``None``.
    """
    for attributes in tag_attributes(html_text, "input"):
        if attributes.get("name") == "csrfmiddlewaretoken" and attributes.get("value"):
            return attributes["value"]
    return None


def extract_frictionless_errors(html_text: str, max_errors: int = 20
) -> list[str] | None:
    """Extract per-row/per-field validation messages from an embedded frictionless report.

    ``common/table_errors.html`` (rendered on CSV/table import failures —
    e.g. :meth:`~trapper_client.components.locations.LocationsComponent.import_locations`,
    :meth:`~trapper_client.components.deployments.DeploymentsComponent.import_deployments`)
    embeds the *full* validation report as a ``const report = {...};`` JSON
    blob inside a ``<script type="module">``, meant to be rendered by a JS
    widget (``frictionless-components``) — it never appears as plain HTML
    text, so :func:`extract_html_error_text`'s tag-based extraction only
    ever sees the generic "your table could not be imported" banner above
    it, not the actual per-row reasons. This parses that JSON directly
    instead.

    Args:
        html_text: Raw HTML response body.
        max_errors: Maximum number of individual error messages to return.

    Returns:
        One message per validation error (row/column-level detail, e.g. a
        blacklist collision with an existing ``locationID``, a missing
        required value, ...), capped at ``max_errors``. ``None`` if no
        parseable report was found (the page may not be a table-import
        failure at all, or the server's template may have changed).
    """
    match = _FRICTIONLESS_REPORT_RE.search(html_text)
    if not match:
        return None
    try:
        report, _ = json.JSONDecoder().raw_decode(html_text, match.end())  # a message may hold "};"
    except json.JSONDecodeError:
        return None

    errors: list[Any] = list(report.get("errors", []))
    for task in report.get("tasks", []):
        errors.extend(task.get("errors", []))
    if not errors:
        return None

    messages = []
    for error in errors[:max_errors]:
        if isinstance(error, str):
            messages.append(error)
        elif isinstance(error, dict):
            messages.append(
                error.get("message") or error.get("note") or error.get("type") or str(error)
            )
        else:
            messages.append(str(error))

    if len(errors) > max_errors:
        messages.append(f"(+{len(errors) - max_errors} more errors, truncated)")
    return messages


def _elements(opening: re.Pattern, html_text: str) -> list[str]:
    """The inner HTML of each element ``opening`` matches (its group 1 is the tag), with its nested ones.

    An element inside one already taken is not taken again, and one that is never closed is left out.
    """
    found: list[str] = []
    end = 0
    for start in opening.finditer(html_text):
        if start.start() < end:
            continue
        depth = 1
        for tag in re.compile(rf"<(/?){start.group(1)}\b[^>]*>", re.IGNORECASE).finditer(html_text, start.end()):
            depth += -1 if tag.group(1) else 1
            if not depth:
                found.append(html_text[start.end():tag.start()])
                end = tag.end()
                break
    return found


def extract_admin_import_errors(html_text: str, max_errors: int = 20) -> str | None:
    """Read the error panel of a failed import in Trapper v2's Django admin.

    Returns the server's message, the provided/required columns when it complains
    about them, and up to ``max_errors`` ``row N, field F: message`` lines from the
    validation table; ``None`` when the page has no such panel.
    """
    def clean(fragment: str) -> str:
        return " ".join(html.unescape(_TAG_RE.sub(" ", fragment)).split())

    panel = next(iter(_elements(_ADMIN_PANEL_RE, html_text)), None)
    if panel is None:
        return None
    parts = []
    message = _ADMIN_BOILERPLATE_RE.sub("", clean(panel)).strip()
    if message:
        parts.append(message)
    columns = [clean(c) for c in _ADMIN_COLUMNS_RE.findall(html_text)]
    if len(columns) >= 2:
        parts.append(f"provided columns: {columns[0]}; required columns: {columns[1]}")
    for row in _ADMIN_ROW_RE.findall(html_text)[:max_errors]:
        cells = [clean(c) for c in _ADMIN_CELL_RE.findall(row)]
        if len(cells) >= 6:
            _, kind, row_no, field, cell, msg = cells[:6]
            where = f"row {row_no}" if row_no != "—" else "table"
            if field != "—":
                where += f", field {field}"
            parts.append(f"{where}: {msg if msg != '—' else kind}" + (f" (cell {cell})" if cell != "—" else ""))
    return "; ".join(parts) or None


def extract_form_field_errors(html_text: str, prefix: str | None = None) -> str | None:
    """Field-level errors of a re-rendered Django form, as ``"field: message; ..."``.

    The page-level banner ("Error creating new project") says nothing about *which* field is
    wrong; the reason is in the ``help-block`` next to each invalid input.

    Args:
        html_text: The re-rendered page.
        prefix: Keep only the fields of the form with this prefix (``"classificator-"``) and
            show them without it. A page that carries several forms re-renders the others with
            errors that are not the cause.
    """
    errors = []
    for field, message in _FIELD_ERROR_RE.findall(html_text):
        if prefix:
            if not field.startswith(prefix):
                continue
            field = field[len(prefix):]
        text = " ".join(html.unescape(_TAG_RE.sub(" ", message)).split())
        if text:
            errors.append(f"{field}: {text}")
    return "; ".join(dict.fromkeys(errors)) or None


def extract_html_error_text(html_text: str, max_len: int = 2000) -> str:
    """Best-effort extraction of a human-readable error from a Django page.

    Session-based views (see :meth:`~trapper_client.api_client_base.APIClientBase.session_post_multipart`) return full
    HTML pages on failure, not structured JSON. This tries, in order:

    1. :func:`extract_frictionless_errors` — the specific per-row/per-field
       validation errors, when the page is a table-import failure.
    2. The error panel of a failed import in Trapper v2's admin (:func:`extract_admin_import_errors`).
    3. Field-level errors of a re-rendered form (``help-block`` next to each invalid input).
    4. Common Bootstrap/Django error markup (``alert-danger``, ``errorlist``,
       ``invalid-feedback``) — e.g. a form's ``clean()``/field validation
       errors — stripped and deduplicated.
    5. A plain-text snippet of the whole ``<body>``, if none of the above
       found anything (the page structure may differ from what's handled here).

    Args:
        html_text: Raw HTML response body.
        max_len: Maximum length of the returned string.

    Returns:
        A short, human-readable error string.
    """
    frictionless_errors = extract_frictionless_errors(html_text)
    if frictionless_errors:
        return "; ".join(frictionless_errors)[:max_len]

    admin_errors = extract_admin_import_errors(html_text)
    if admin_errors:
        return admin_errors[:max_len]

    field_errors = extract_form_field_errors(html_text)
    if field_errors:
        return field_errors[:max_len]

    blocks = _elements(_ERROR_BLOCK_RE, html_text)
    if blocks:
        texts = [" ".join(html.unescape(_TAG_RE.sub(" ", b)).split()) for b in blocks]
        texts = [t for t in texts if t]
        if texts:
            return " | ".join(dict.fromkeys(texts))[:max_len]

    body_match = re.search(r"<body[^>]*>(.*)</body>", html_text, re.IGNORECASE | re.DOTALL)
    body = body_match.group(1) if body_match else html_text
    text = " ".join(html.unescape(_TAG_RE.sub(" ", body)).split())
    return text[:max_len]
