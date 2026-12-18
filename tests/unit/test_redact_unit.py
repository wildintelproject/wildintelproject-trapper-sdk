"""Tokens never reach the logs or the error messages."""
import logging

import time

import pytest

import httpx

from trapper_client import TrapperClient
from trapper_client._redact import MASK, redact_json, redact_query, redact_text

SECRET = "s3cr3t-token"


def test_redact_text_masks_the_token_of_a_url():
    url = f"https://t.test/accounts/data-package/3/?rt={SECRET}&page=2"
    assert redact_text(url) == f"https://t.test/accounts/data-package/3/?rt={MASK}&page=2"
    assert redact_text(f"{{'trapper_url': 'http://x/m.jpg?x=1&token={SECRET}'}}") == (
        f"{{'trapper_url': 'http://x/m.jpg?x=1&token={MASK}'}}")
    assert redact_text("monkey=1&keywords=a") == "monkey=1&keywords=a"


def test_redact_query_masks_only_the_secrets():
    assert redact_query({"rt": SECRET, "page": 1, "Token": SECRET}) == {"rt": MASK, "page": 1, "Token": MASK}
    assert redact_query(None) is None


def _client():
    def handler(request):
        return httpx.Response(200, json={"results": []})
    client = TrapperClient(base_url="https://trapper.test", access_token="ACCESS", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def test_debug_log_of_a_request_hides_the_token(caplog):
    client = _client()
    with caplog.at_level(logging.DEBUG):
        client.make_request("api/v2/x/?rt=" + SECRET, method="GET", query={"rt": SECRET, "page": 1})
        client.post_multipart("api/v2/x/", data={}, files={"f": ("a.txt", b"x")}, query={"token": SECRET})
    assert caplog.text and SECRET not in caplog.text


def test_signed_urls_of_object_stores_are_masked():
    url = ("https://bucket.s3.amazonaws.com/p.zip?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=AKIA%2F2026"
           f"&X-Amz-Date=20261215T000000Z&X-Amz-Security-Token={SECRET}&X-Amz-Signature={SECRET}")
    out = redact_text(url)
    assert SECRET not in out and "AKIA" not in out and "X-Amz-Algorithm=AWS4-HMAC-SHA256" in out
    assert redact_query({"X-Amz-Signature": SECRET})["X-Amz-Signature"] == MASK


def test_redact_text_masks_the_pairs_of_a_dict_or_json_written_as_text():
    assert SECRET not in redact_text(f"{{'rt': '{SECRET}', 'page': 1}}")
    assert SECRET not in redact_text(f'{{"rt": ["not a valid token {SECRET}"], "x": 1}}')
    assert redact_text("{'rt': 'a', 'page': 1}") == f"{{'rt': '{MASK}', 'page': 1}}"
    assert redact_text("{'keywords': 'a'}") == "{'keywords': 'a'}"


def test_redact_json_masks_keys_and_strings():
    from trapper_client._redact import redact_json
    body = {"detail": f"bad ?rt={SECRET}", "errors": [{"field": "rt", "message": "x"}, {"rt": [SECRET]}], "n": 1}
    out = redact_json(body)
    assert SECRET not in str(out) and out["n"] == 1 and out["errors"][0]["field"] == "rt"


def _error_client(body):
    def handler(request):
        return httpx.Response(400, json=body)
    client = TrapperClient(base_url="https://trapper.test", access_token="ACCESS", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def test_a_problem_that_echoes_a_token_does_not_carry_it(caplog):
    from trapper_client import err
    body = {"status": 400, "code": "validation_error", "title": "Bad Request", "type": "about:blank",
            "detail": f"Invalid ?rt={SECRET}", "errors": [{"field": "rt", "location": "query", "message": f"{SECRET} is wrong"}]}
    with caplog.at_level(logging.DEBUG), pytest.raises(err.BadRequestError) as caught:
        _error_client(body).make_request("api/v2/x/", method="GET")
    assert SECRET not in caplog.text and SECRET not in str(caught.value)
    assert SECRET not in str(caught.value.detail) and SECRET not in str(caught.value.errors)


def test_an_old_style_json_error_that_echoes_a_token_does_not_carry_it(caplog):
    from trapper_client import err
    with caplog.at_level(logging.DEBUG), pytest.raises(err.BadRequestError) as caught:
        _error_client({"rt": [f"Not a valid token {SECRET}"], "page": 1}).make_request("api/v2/x/", method="GET")
    assert SECRET not in caplog.text and SECRET not in str(caught.value) and SECRET not in repr(caught.value.args)


@pytest.mark.parametrize("text, expected", [
    ("password='abc 123'", "password=***"),
    ('token="abc&123" next', "token=*** next"),
    ("password='' x", "password=*** x"),
    ("Authorization: Token abc123def", "Authorization: Token ***"),
    ("authorization: bearer abc.def-ghi, then", "authorization: bearer ***, then"),
    ("Authorization: Basic dXNlcjpwYXNz", "Authorization: Basic ***"),
    ('Authorization: Bearer "abc def"', "Authorization: Bearer ***"),
    ("Authorization: ApiKey abc123", "Authorization: ApiKey ***"),
    ('Authorization: "Bearer abc123"', 'Authorization: "Bearer ***"'),
    (r'''password="ab\"cd" next''', "password=*** next"),
    (r"password='it\'s secret' next", "password=*** next"),
    ('password="ab""cd",x', "password=***,x"),
    ("password = 'abc'", "password = ***"),
    (r'''{"password": "ab\"cd", "user": "ana"}''', '''{"password": "***", "user": "ana"}'''),
])
def test_quoted_values_and_authorization_headers_are_masked(text, expected):
    assert redact_text(text) == expected


@pytest.mark.parametrize("text", [
    "monkey='banana'", "keywords=\"lynx\"", "the authorization of the token expired", "password='unclosed",
])
def test_harmless_text_is_left_as_it_is(text):
    assert redact_text(text) == text


def test_a_long_unclosed_quote_does_not_take_long():
    started = time.monotonic()

    redact_text("password='" + "a\\'" * 20_000 + "  token=\"" + '""' * 20_000)

    assert time.monotonic() - started < 2


@pytest.mark.parametrize("quote", ["'", '"'])
def test_a_quoted_value_over_several_lines_is_masked_whole(quote):
    value = f"{quote}first\nsecond{quote}"

    masked = redact_json({"error": f"{{{quote}password{quote}: {value}}} and password={value}"})["error"]

    assert "first" not in masked and "second" not in masked
