# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""The cookie session of Trapper's web views, for what its REST API cannot do (imports, forms, downloads).

The functions take the client, which keeps the ``httpx.Client`` of the session and its CSRF token.
"""
from __future__ import annotations

import re
import time
from typing import TYPE_CHECKING, Any, Dict
from urllib.parse import urlsplit

import httpx

from trapper_client import _html_errors, err

if TYPE_CHECKING:
    from trapper_client.api_client_base import APIClientBase


_REDIRECTS = (301, 302, 303, 307, 308)
#: Seconds during which a login that failed is not tried again for the same expired session.
RENEW_RETRY_AFTER = 10.0


def to_login(response: Any) -> bool:
    """Whether a redirect goes to a login page of Trapper or of its admin (a project slug may say "login" too)."""
    path = urlsplit(str(response.headers.get("location") or "")).path.lower()
    return re.search(r"/(?:accounts?|admin)/login/?$", path) is not None


def epoch(client: "APIClientBase") -> int:
    """How many web logins the client has made: read it before a request, and give it to :func:`renew`."""
    return client._web_epoch


def _raise_if_just_refused(client: "APIClientBase") -> None:
    """Raise the error of a renewal that failed a moment ago, instead of asking the server again for every file."""
    failed = client._web_renew_failed
    if failed and failed[0] == client._web_epoch and time.monotonic() - failed[1] < RENEW_RETRY_AFTER:
        raise failed[2]


def renew(client: "APIClientBase", since: int | None = None) -> bool:
    """Log in again if the web session has expired.

    Trapper does not always say so: an expired session gets ``404`` from the file views and ``403`` from some forms,
    the same as a lack of permission. So the login page is asked, which shows its form only to who is not logged in.

    Threads that share the client may fail with the same expired session. Only one logs in: the others wait, and
    must not take the new session for "it was alive, so the refusal was real". They say which session they used
    (``since``, the :func:`epoch` they read before the request): if there has been a login since, it is worth a retry.

    Args:
        client: The client.
        since: The :func:`epoch` before the request that was refused.

    Returns:
        ``True`` if it had expired and there is a new one: what failed is worth one more try.

    Raises:
        err.APIError: The login was refused (a rate limit, a changed password). It is not asked again for
            :data:`RENEW_RETRY_AFTER` seconds: the same error is raised again.
    """
    if not (client.user_name and client.user_password):
        return False
    with client._web_lock:
        if since is not None and client._web_epoch != since:
            return True  # another thread has already logged in again
        _raise_if_just_refused(client)
        try:
            page = client._web_client.get(f"{client.base_url.rstrip('/')}/account/login/", follow_redirects=True)
        except httpx.HTTPError:  # let the error that brought us here be the one reported
            return False
        if page.status_code != 200 or 'name="password"' not in str(page.text):
            return False
        try:
            client.session_login(force=True)
        except err.APIError as exc:  # rate limited, wrong password...: the next file would get the same
            client._web_renew_failed = (client._web_epoch, time.monotonic(), exc)
            raise
        return True


def refused_by_expiry(client: "APIClientBase", response: Any) -> bool:
    """:func:`renew`, only if ``response`` is one an expired session could get.

    Returns:
        ``True`` if the request is worth repeating.
    """
    status = response.status_code
    if status in _REDIRECTS:
        return to_login(response) and renew(client)  # any other redirect is how a saved form answers
    return status in (403, 404) and renew(client)


def get(client: "APIClientBase", url: str) -> httpx.Response:
    """``GET`` a web view, logging in again once if the session had expired.

    Returns:
        The response; redirects are not followed.
    """
    response = client._web_client.get(url)
    if refused_by_expiry(client, response):
        response = client._web_client.get(url)
    return response


def csrf_cookie_value(client: "APIClientBase") -> str:
    """The CSRF token of the session: from the cookie jar, or the one :func:`login` read in the HTML.

    Returns:
        The token.

    Raises:
        err.APIError: There is no token yet: log in first.
    """
    token = client._web_client.cookies.get("csrftoken") or client._web_csrf_token
    if not token:
        raise err.APIError(
            "No CSRF token available (no csrftoken cookie, and none scraped "
            "from HTML yet) — call session_login() first"
        )
    return token


def login(client: "APIClientBase", force: bool = False) -> None:
    """Log in on the web form; see :meth:`~trapper_client.api_client_base.APIClientBase.session_login`.

    Raises:
        ValueError: The client has no ``user_name``/``user_password``.
        err.APIError: The server did not open a session.
    """
    with client._web_lock:
        if not force and not client._web_client.cookies.get("sessionid"):
            _raise_if_just_refused(client)  # the cookie went with the session that expired
        _login(client, force)


def _login(client: "APIClientBase", force: bool) -> None:
    if not force and client._web_client.cookies.get("sessionid"):
        return
    if force:  # an old cookie would pass for the new session, and the login form redirects who has one
        client._web_client.cookies.delete("sessionid")

    if not (client.user_name and client.user_password):
        raise ValueError(
            "session_login() requires user_name/user_password — an access_token "
            "alone cannot authenticate the web login form"
        )

    login_url = f"{client.base_url.rstrip('/')}/account/login/"
    # follow_redirects=True here: some deployments redirect this GET
    # (http->https, a reverse proxy, a trailing-slash/`next=` bounce, ...)
    # before rendering the actual login form — and only the *rendered*
    # response sets the CSRF cookie / embeds the csrfmiddlewaretoken
    # input. The login POST below deliberately does NOT follow redirects,
    # since a 302 there is how we detect a successful login.
    login_page = client._web_client.get(login_url, follow_redirects=True)
    csrf_token = client._web_client.cookies.get("csrftoken") or _html_errors.csrf_token_from_html(login_page.text)

    if not csrf_token:
        raise err.APIError(
            f"Could not find a CSRF token at {login_page.url} (status "
            f"{login_page.status_code}) — no csrftoken cookie and none embedded "
            "in the page's HTML. The login form may have a different structure "
            "on this server; inspect that URL in a browser to compare."
        )
    client._web_csrf_token = csrf_token

    response = client._web_client.post(
        str(login_page.url),
        data={
            "login": client.user_name,
            "password": client.user_password,
            "csrfmiddlewaretoken": csrf_token,
        },
        headers={"Referer": str(login_page.url)},
    )

    back_to_the_form = urlsplit(str(response.headers.get("location") or "")).path == urlsplit(str(login_page.url)).path
    if response.status_code != 302 or back_to_the_form or not client._web_client.cookies.get("sessionid"):
        raise err.APIError(
            f"Web session login failed (status {response.status_code} from "
            f"{response.url}) — check user_name/user_password (user_name must "
            "be the account email on this server), or inspect the response body "
            "for a rendered error message."
        )
    client._web_epoch += 1


def post_multipart(
    client: "APIClientBase",
    endpoint: str,
    data: Dict[str, Any] | None = None,
    files: Dict[str, Any] | None = None,
    csrf_from_page: bool = False,
) -> httpx.Response:
    """POST a classic Django form; see :meth:`~trapper_client.api_client_base.APIClientBase.session_post_multipart`.

    Returns:
        The raw response; redirects are not followed.
    """
    client.session_login()
    url = f"{client.base_url.rstrip('/')}/{endpoint.lstrip('/')}"
    response = _post_form(client, url, data, files, csrf_from_page)
    if refused_by_expiry(client, response):  # refused before reaching the form: nothing was saved
        for part in (files or {}).values():
            content = part[1] if isinstance(part, tuple) else part
            if hasattr(content, "seek"):
                content.seek(0)
        response = _post_form(client, url, data, files, csrf_from_page)
    return response


def _post_form(
    client: "APIClientBase",
    url: str,
    data: Dict[str, Any] | None,
    files: Dict[str, Any] | None,
    csrf_from_page: bool,
) -> httpx.Response:
    """One attempt at :func:`post_multipart`.

    Returns:
        The raw response; redirects are not followed.
    """
    form_data = dict(data or {})
    token = None
    if csrf_from_page:
        page = client._web_client.get(url)
        if page.status_code != 200:
            # Not allowed to see the form (redirect to login, 403, ...): hand that back
            # instead of POSTing with a token the server would reject for the wrong reason.
            return page
        token = _html_errors.csrf_token_from_html(page.text)
    form_data["csrfmiddlewaretoken"] = token or csrf_cookie_value(client)
    return client._web_client.post(url, data=form_data, files=files, headers={"Referer": url})
