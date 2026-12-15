"""Tokens never reach the logs or the error messages."""
import logging

import httpx

from trapper_client import TrapperClient
from trapper_client._redact import MASK, redact_query, redact_text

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
