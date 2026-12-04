# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/wildintelproject-trapper-sdk
"""The cookie session of Trapper's web views, for what its REST API cannot do (imports, forms, downloads).

The functions take the client, which keeps the ``httpx.Client`` of the session and its CSRF token.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict
from urllib.parse import urlsplit

import httpx

from trapper_client import _html_errors, err

if TYPE_CHECKING:
    from trapper_client.api_client_base import APIClientBase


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
