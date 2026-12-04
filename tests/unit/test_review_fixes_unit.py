"""Bugs found by an external review: credentials, paging, version detection, CSV and HTML reading."""
from __future__ import annotations

import gzip
import itertools

import httpx
import pytest

from trapper_client import _codecs, _html_errors, err
from trapper_client._pk import as_pk
from trapper_client.api_client_base import APIClientBase
from trapper_client.api_query import APIQuery
from trapper_client.components._web_forms import selected_option
from trapper_client.trapper_client import TrapperClient

BASE = "https://trapper.test"


def _client(handler, **kwargs):
    kwargs.setdefault("access_token", "SECRET")
    kwargs.setdefault("trapper_version", "v1")
    client = APIClientBase(base_url=BASE, **kwargs)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    client._web_client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


# ── credentials only for the server ───────────────────────────────────────────

@pytest.mark.parametrize("url, sent", [
    ("https://trapper.test/x", True),
    ("https://TRAPPER.test:443/x", True),
    ("x", True),
    ("https://s3.example.net/x", False),
    ("http://trapper.test/x", False),       # the token would travel in clear
    ("https://trapper.test:8443/x", False),
    ("https://trapper.test.evil.net/x", False),
])
@pytest.mark.parametrize("auth", [{}, {"access_token": None, "user_name": "u", "user_password": "p"}])
def test_credentials_are_sent_to_the_server_only(url, sent, auth):
    seen = []
    client = _client(lambda r: seen.append("authorization" in r.headers) or httpx.Response(200, json={}), **auth)
    client.make_request(url, "GET")
    client.post_multipart(url, data={"a": "1"})
    assert seen == [sent, sent]


# ── paging and version ────────────────────────────────────────────────────────

def test_a_page_without_its_number_does_not_loop():
    asked = []

    def handler(request):
        asked.append(request.url.params.get("page"))
        return httpx.Response(200, json={"pagination": {"pages": 3}, "results": [{"pk": len(asked)}]})

    rows = list(itertools.islice(APIQuery(_client(handler), "x"), 10))
    assert asked == ["1", "2", "3"] and len(rows) == 3


@pytest.mark.parametrize("status", [500, 502])
def test_a_server_error_while_detecting_is_not_v1(status):
    def handler(request):
        return httpx.Response(status if "api/v2/" in request.url.path and "upload-auth" in request.url.path else 404)

    with pytest.raises(err.APIError, match=str(status)):
        _client(handler, trapper_version="auto").detect_server_version()


# ── values ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("component", ["classification_results", "ai_classifications"])
@pytest.mark.parametrize("value", ["yes", 1])
def test_camtrapdp_that_is_not_a_boolean_is_refused_on_the_new_api(component, value):
    client = TrapperClient(base_url=BASE, access_token="t", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))
    with pytest.raises(ValueError, match="camtrapdp"):
        if component == "ai_classifications":
            client.ai_classifications.export(1, query={"camtrapdp": value})
        else:
            client.classification_results.get_project_results(1, camtrapdp=value)


def test_project_none_is_a_missing_project():
    client = TrapperClient(base_url=BASE, access_token="t", trapper_version="v1")
    with pytest.raises(ValueError, match="project"):
        client.classification_results._require_project({"project": None, "deployment": 1}, {})


def test_a_superscript_is_not_a_pk():
    with pytest.raises(TypeError):
        as_pk("²", object)


# ── CSV ───────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("response", [
    httpx.Response(200, content="﻿a,b\n".encode(), headers={"content-type": "text/csv; charset=utf-8"}),
    httpx.Response(200, content=gzip.compress("﻿a,b\n".encode())),
])
def test_the_bom_is_not_part_of_the_first_column(response):
    assert _codecs.extract_csv_text(response).startswith("a,b")


def test_columns_are_written_in_the_order_of_the_rows(tmp_path):
    _codecs.write_csv([{"pk": 1, "name": "n"}, {"pk": 2, "name": "m", "alpha": 3}], tmp_path / "a.csv")
    assert (tmp_path / "a.csv").read_text().splitlines()[0] == "pk,name,alpha"


def test_two_letters_are_not_bzip2():
    assert not _codecs.is_bzip2(httpx.Response(200, content=b"BZ,name\n"))


# ── HTML ──────────────────────────────────────────────────────────────────────

def test_a_report_with_a_closing_brace_and_semicolon_in_a_message_is_read():
    page = '<script>const report = {"errors": [{"message": "bad };  here"}]};</script>'
    assert _html_errors.extract_frictionless_errors(page) == ["bad };  here"]


def test_the_order_of_the_attributes_does_not_matter():
    assert _html_errors.csrf_token_from_html('<input value="tk" type="hidden" name="csrfmiddlewaretoken">') == "tk"
    assert selected_option('<select name="s"><option value="0">n</option><option selected value="1">a</option></select>', "s") == "1"
    assert selected_option('<select name="s"><option value="selected">n</option></select>', "s") is None


def test_a_forced_login_sent_back_to_the_form_is_a_failure():
    def handler(request):
        if request.method == "GET":
            return httpx.Response(200, text="", headers={"set-cookie": "csrftoken=t"})
        return httpx.Response(302, headers={"location": "/account/login/"})

    client = _client(handler, access_token=None, user_name="u", user_password="p")
    client._web_client.cookies.set("sessionid", "old")
    with pytest.raises(err.APIError, match="login failed"):
        client.session_login(force=True)


def test_the_detection_error_names_the_route_that_failed():
    client = _client(lambda r: httpx.Response(500 if "api/v2/" in r.url.path else 404), trapper_version="auto")
    with pytest.raises(err.APIError, match="api/v2/collections/upload-auth/ returned HTTP 500"):
        client.detect_server_version()


def test_a_server_error_of_the_probe_is_not_the_unsupported_version():
    answers = [503, 200]

    def handler(request):
        if "probe" in request.url.path:
            return httpx.Response(answers.pop(0))
        return httpx.Response(200, json={"version": "2.0.0a4"})

    client = _client(handler, trapper_version="auto")
    with pytest.raises(err.APIError, match="503") as caught:
        client.api_flavor
    assert not isinstance(caught.value, err.UnsupportedVersionError)
    assert client.api_flavor == "ninja"  # nothing was cached: the next try detects it


def test_the_scheme_of_an_absolute_url_may_be_in_capitals():
    seen = []
    client = _client(lambda r: seen.append((r.url.path, "authorization" in r.headers)) or httpx.Response(200, json={}))
    client.make_request("HTTPS://trapper.test/x", "GET")
    assert seen == [("/x", True)]
