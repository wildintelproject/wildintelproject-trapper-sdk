"""verify_ssl takes the path of a CA certificate (issue #357): a real HTTPS server with a self-signed certificate."""
from __future__ import annotations

import asyncio
import http.server
import shutil
import ssl
import subprocess
import threading
from pathlib import Path

import pytest

from trapper_client import err
from trapper_client.api_client_base import APIClientBase, VerifyingAsyncClient, ssl_verify


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"version": "v1.7.4"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    if shutil.which("openssl") is None:
        pytest.skip("needs the openssl command to make a certificate")
    d = tmp_path_factory.mktemp("tls")
    cert, key = d / "ca.pem", d / "key.pem"
    try:
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=localhost",
             "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1", "-keyout", str(key), "-out", str(cert)],
            check=True, capture_output=True, timeout=60,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        pytest.skip("this openssl cannot make a certificate with a subjectAltName")
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield {"url": f"https://127.0.0.1:{httpd.server_address[1]}", "ca": cert}
    httpd.shutdown()
    httpd.server_close()


def _client(server, **kw):
    return APIClientBase(access_token="t", base_url=server["url"], trapper_version="v1", **kw)


def test_a_ca_certificate_makes_a_self_signed_server_trusted(server):
    assert _client(server, verify_ssl=server["ca"]).server_release == "v1.7.4"
    assert _client(server, verify_ssl=str(server["ca"])).server_release == "v1.7.4"


def test_verify_ssl_false_still_skips_the_check(server):
    assert _client(server, verify_ssl=False).server_release == "v1.7.4"


def test_an_untrusted_certificate_says_what_to_do(server):
    with pytest.raises(err.CertificateVerificationError, match=r'verify_ssl="/path/ca\.pem".*verify_ssl=False'):
        _client(server).get("api/x/")


def test_the_web_client_says_it_too(server):
    client = _client(server)
    with pytest.raises(err.CertificateVerificationError):
        client._web_client.get(server["url"] + "/account/login/")


def test_the_ca_reaches_the_web_client(server):
    client = _client(server, verify_ssl=server["ca"])
    assert client._web_client.get(server["url"] + "/x").status_code == 200


def test_a_path_that_does_not_exist_is_a_value_error_when_the_client_is_built(tmp_path):
    with pytest.raises(ValueError, match="is not an existing file"):
        APIClientBase(access_token="t", base_url="https://x.test", verify_ssl=tmp_path / "nope.pem")


def test_a_file_that_is_not_a_certificate_is_a_value_error(tmp_path):
    bad = tmp_path / "ca.pem"
    bad.write_text("not a certificate")
    with pytest.raises(ValueError, match="not a CA certificate"):
        APIClientBase(access_token="t", base_url="https://x.test", verify_ssl=bad)


def test_ssl_verify_leaves_the_booleans_alone():
    assert ssl_verify(True) is True and ssl_verify(False) is False


def test_the_ca_makes_the_async_client_of_the_uploaders_trust_the_server(server):
    async def get(verify):
        async with VerifyingAsyncClient(verify=verify) as http:
            return (await http.get(server["url"] + "/x")).status_code
    assert asyncio.run(get(ssl_verify(server["ca"]))) == 200
    with pytest.raises(err.CertificateVerificationError, match="verify_ssl="):
        asyncio.run(get(True))


def test_a_streamed_download_says_it_too(server):
    client = _client(server)
    with pytest.raises(err.CertificateVerificationError):
        with client._client.stream("GET", server["url"] + "/x"):
            pass


def test_the_error_is_not_an_api_error_so_raise_on_error_false_does_not_hide_it(server):
    assert issubclass(err.CertificateVerificationError, OSError) and not issubclass(err.CertificateVerificationError, err.APIError)
    with pytest.raises(err.CertificateVerificationError):
        _client(server).get_all("api/x/", raise_on_error=False)


def test_none_is_true_and_a_context_is_used_as_it_is():
    context = ssl.create_default_context()
    assert ssl_verify(None) is True and ssl_verify(context) is context


@pytest.mark.parametrize("value", [0, 1, 2.5, b"ca.pem", ["ca.pem"]])
def test_any_other_type_is_a_value_error(value):
    with pytest.raises(ValueError, match="verify_ssl must be"):
        ssl_verify(value)


def test_a_directory_is_not_a_ca_certificate(tmp_path):
    with pytest.raises(ValueError, match=str(tmp_path).replace("\\", "\\\\")):
        ssl_verify(tmp_path)


def test_the_home_of_the_user_is_expanded(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(ValueError, match=str(tmp_path)):
        ssl_verify("~/ca.pem")


def test_the_two_clients_do_not_share_the_context(server):
    client = _client(server, verify_ssl=server["ca"])
    assert client._client._transport._pool._ssl_context is not client._web_client._transport._pool._ssl_context
