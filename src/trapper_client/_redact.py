# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""Hide secrets before the SDK writes a URL, a query or a server's text to a log or an error message.

Trapper puts a token in the address of a download (``?rt=<token>``): whoever reads a log that holds it can use it.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, Mapping

import httpx

MASK = "***"

#: Names (lower case) of the parameters whose value is a secret.
SENSITIVE_PARAMS = frozenset({
    "rt", "token", "access_token", "refresh_token", "api_key", "apikey", "key", "secret", "password", "passwd",
    "signature", "sig", "auth", "authorization", "csrfmiddlewaretoken",
    # signed URLs of the object stores (AWS, Google, Azure)
    "x-amz-signature", "x-amz-credential", "x-amz-security-token", "awsaccesskeyid",
    "x-goog-signature", "x-goog-credential",
})

#: A quoted value, with the quotes it may hold escaped (``\\"``) or doubled, as in a CSV cell (``""``).
_QUOTED = r"""'(?:\\[\s\S]|''|[^'\\])*'|"(?:\\[\s\S]|""|[^"\\])*\""""

#: ``name=value``. Spaces around the ``=`` count only before a quoted value: without it the text may be a sentence.
_PARAM = re.compile(
    r"(?P<lead>[?&;]|\b)(?P<name>" + "|".join(sorted(map(re.escape, SENSITIVE_PARAMS), key=len, reverse=True))
    + r")(?P<eq>=|\s*=\s*(?=['\"]))(?P<value>" + _QUOTED + r"|[^&\s\"'#<>,;]+)",
    re.I,
)

#: An ``Authorization`` header written as text: the credential after its scheme.
_HEADER = re.compile(
    r"(?P<lead>\bauthorization\s*:\s*['\"]?(?:token|bearer|basic|apikey)\s+)(?P<value>" + _QUOTED + r"|[^\s\"',;]+)", re.I)

#: ``'name': 'value'`` or ``"name": ["a", "b"]``: a dict or JSON written as text (a log line, an error message).
_PAIR = re.compile(
    r"(?P<key>(?P<q>['\"])(?:" + "|".join(sorted(map(re.escape, SENSITIVE_PARAMS), key=len, reverse=True))
    + r")(?P=q)\s*:\s*)(?P<value>\[[^\]]*\]|" + _QUOTED + r"|[^\s,}\]]+)",
    re.I,
)


def redact_text(text: Any) -> str:
    """The text with the value of every sensitive pair masked: ``name=value``, quoted or not (a URL, a query string,
    a CSV row), ``'name': 'value'`` (a dict or JSON written as text) and ``Authorization: Token value``."""
    text = _PARAM.sub(lambda m: f"{m['lead']}{m['name']}{m['eq']}{MASK}", str(text))
    text = _HEADER.sub(lambda m: f"{m['lead']}{MASK}", text)
    return _PAIR.sub(lambda m: f"{m['key']}{m['q']}{MASK}{m['q']}", text)


def redact_json(value: Any) -> Any:
    """A copy of parsed JSON with the value of every sensitive key masked and the secrets in its strings hidden."""
    if isinstance(value, dict):
        out = {k: MASK if str(k).lower() in SENSITIVE_PARAMS else redact_json(v) for k, v in value.items()}
        # an error item about a secret parameter (``{"field": "rt", "message": ...}``): its message may quote the value
        if str(value.get("field", "")).lower() in SENSITIVE_PARAMS and "message" in out:
            out["message"] = MASK
        return out
    if isinstance(value, list):
        return [redact_json(v) for v in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def redact_query(query: Mapping[str, Any] | None) -> Dict[str, Any] | None:
    """A copy of a query dict with the value of every sensitive parameter masked (``None`` stays ``None``)."""
    if query is None:
        return None
    return {k: MASK if str(k).lower() in SENSITIVE_PARAMS else v for k, v in query.items()}


class _HttpxRedactFilter(logging.Filter):
    """Mask the secrets in what ``httpx`` logs (at INFO it writes the whole URL of every request)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(redact_text(a) if isinstance(a, (str, httpx.URL)) else a for a in record.args)
        return True


def protect_httpx_logs() -> None:
    """Install, once, the filter that hides tokens in the ``httpx`` logger's records."""
    logger = logging.getLogger("httpx")
    if not any(isinstance(f, _HttpxRedactFilter) for f in logger.filters):
        logger.addFilter(_HttpxRedactFilter())
