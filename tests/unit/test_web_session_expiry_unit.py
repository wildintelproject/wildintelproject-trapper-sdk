"""An expired web session is renewed once; a real refusal is not retried (#251)."""
import io

import httpx
import pytest

from trapper_client import TrapperClient, err

FORM = '<form><input name="password"></form>'


class Server:
    """Web views that refuse who has no live session, as Trapper does."""

    def __init__(self, refusal, allowed=True):
        self.refusal, self.allowed, self.live, self.logins, self.posted = refusal, allowed, None, 0, []

    def __call__(self, request):
        logged = f"sessionid={self.live}" in request.headers.get("cookie", "")
        path = request.url.path
        if path == "/account/login/":
            if request.method == "POST":
                self.logins += 1
                self.live = f"s{self.logins}"
                return httpx.Response(302, headers={"location": "/home/",
                                                    "set-cookie": f"sessionid={self.live}; Path=/"})
            return httpx.Response(200, text="home" if logged else FORM,
                                  headers={"set-cookie": "csrftoken=t; Path=/"})
        if not (logged and self.allowed):
            if self.refusal == 302:
                return httpx.Response(302, headers={"location": "/account/login/?next=" + path})
            return httpx.Response(self.refusal)
        if request.method == "POST":
            self.posted.append(request.read())
            return httpx.Response(302, headers={"location": "/done/"})
        return httpx.Response(200, content=b"bytes")


def _client(server):
    client = TrapperClient(base_url="http://x", user_name="u", user_password="p", trapper_version="v1")
    client._web_client = httpx.Client(transport=httpx.MockTransport(server))
    client.session_login()
    return client


@pytest.mark.parametrize("refusal", [302, 403, 404])
def test_a_download_goes_on_after_the_session_expires(tmp_path, refusal):
    server = Server(refusal)
    client = _client(server)
    server.live = "gone"

    path = client.resources.download(1, tmp_path / "a.jpg")

    assert path.read_bytes() == b"bytes" and server.logins == 2


@pytest.mark.parametrize("refusal", [302, 403])
def test_a_form_is_sent_again_with_its_whole_file(refusal):
    server = Server(refusal)
    client = _client(server)
    server.live = "gone"

    response = client.session_post_multipart("form/", files={"f": ("a.csv", io.BytesIO(b"a,b\\n1,2"), "text/csv")})

    assert response.headers["location"] == "/done/" and server.logins == 2
    assert len(server.posted) == 1 and b"a,b" in server.posted[0]


def test_a_missing_file_is_not_retried_with_a_new_session(tmp_path):
    server = Server(404, allowed=False)
    client = _client(server)

    with pytest.raises(err.NotFoundError):
        client.resources.download(1, tmp_path / "a.jpg")
    assert server.logins == 1


def test_a_lack_of_permission_keeps_its_answer():
    server = Server(302, allowed=False)
    client = _client(server)

    response = client.session_post_multipart("form/")

    assert response.status_code == 302 and server.logins == 1
