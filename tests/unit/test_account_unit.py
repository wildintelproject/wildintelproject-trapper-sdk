"""The account of the user (issue #352): profile, consents, default citizen-science project. httpx.MockTransport is the server."""
from __future__ import annotations

import json

import httpx
import pytest

from trapper_client import err
from trapper_client.components import AccountComponent
from trapper_client.schemas import Consent, UserProfile
from trapper_client.trapper_client import TrapperClient

PROFILE = {
    "id": 1, "username": "sdktest", "first_name": "Sdktest", "last_name": "", "phone_number": "", "avatar": "",
    "about_me": "", "institution": "", "email": "sdktest@example.org", "gdpr": False, "gdpr_accepted_at": None,
    "tos": False, "tos_accepted_at": None, "default_cs_project": None, "is_cs_only": False,
}


def _client(handler, flavor="v2"):
    client = TrapperClient(base_url="http://trapper.test", access_token="t", trapper_version=flavor)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


def _server(seen=None, profile=None):
    state = dict(PROFILE, **(profile or {}))

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        path = request.url.path
        if path == "/api/v2/accounts/profile/" and request.method == "GET":
            return httpx.Response(200, json=state)
        if path == "/api/v2/accounts/profile/" and request.method == "PATCH":
            if request.headers["content-type"].startswith("application/json"):
                state.update(json.loads(request.content))
            return httpx.Response(200, json=state)
        if path == "/api/v2/accounts/default-cs-project/":
            return httpx.Response(200, json=json.loads(request.content))
        if path in ("/api/v2/cs/tos/", "/api/v2/cs/gdpr/"):
            return httpx.Response(200, json={"content": "<p>x</p>", "version": "3",
                                             "updated_at": "2026-11-01T10:00:00Z"})
        return httpx.Response(404)
    return handler


def test_the_component_is_on_the_client():
    assert isinstance(TrapperClient(base_url="http://x", access_token="t").account, AccountComponent)


def test_the_profile_has_its_pk_whichever_call_gave_it():
    account = _client(_server()).account
    assert account.get().pk == account.update(about_me="x").pk == account.accept_terms().pk == 1


def test_get_reads_the_profile_with_the_consents():
    profile = _client(_server(profile={"gdpr": True, "tos": True})).account.get()
    assert isinstance(profile, UserProfile) and profile.username == "sdktest" and profile.consented
    assert _client(_server()).account.get().consented is False
    assert _client(_server()).account.get(validate=False)["id"] == 1


def test_update_sends_only_what_is_given():
    seen: list = []
    profile = _client(_server(seen)).account.update(institution="Doñana", about_me="hi")
    assert json.loads(seen[0].content) == {"institution": "Doñana", "about_me": "hi"}
    assert profile.institution == "Doñana"


def test_an_empty_string_is_sent_to_clear_a_field():
    seen: list = []
    _client(_server(seen)).account.update(phone_number="")
    assert json.loads(seen[0].content) == {"phone_number": ""}


def test_avatar_none_removes_it_as_a_json_null():
    seen: list = []
    _client(_server(seen)).account.update(avatar=None)
    assert json.loads(seen[0].content) == {"avatar": None}


def test_a_new_avatar_goes_as_a_form(tmp_path):
    seen: list = []
    image = tmp_path / "me.png"
    image.write_bytes(b"\x89PNG fake")
    _client(_server(seen)).account.update(avatar=image, institution="Doñana")
    request = seen[0]
    assert request.method == "PATCH" and request.headers["content-type"].startswith("multipart/form-data")
    assert request.headers["authorization"] == "Token t"
    body = request.content
    assert b'name="avatar"; filename="me.png"' in body and b"image/png" in body and b"Do\xc3\xb1ana" in body


def test_a_wrong_call_is_a_value_error_before_the_client_detects_the_version(tmp_path):
    """A client that detects the version asks the server first: the checks of the call itself come before."""
    seen: list = []
    account = _client(_server(seen), flavor="auto").account
    with pytest.raises(ValueError, match="nothing to change"):
        account.update()
    with pytest.raises(ValueError, match="is not the path of a file"):
        account.update(avatar=tmp_path / "nope.png")
    with pytest.raises(ValueError, match="is not the path of a file"):
        account.update(avatar=7)
    with pytest.raises(ValueError, match="gdpr, tos or both"):
        account.accept_terms(gdpr=False, tos=False)
    with pytest.raises(ValueError, match="slug of a project or None"):
        account.set_default_cs_project("  ")
    with pytest.raises(ValueError, match="language must be a code"):
        account.terms("es\r\nX: 1")
    assert seen == []


def test_a_client_that_is_v1_for_sure_refuses_before_checking_the_arguments():
    seen: list = []
    with pytest.raises(err.UnsupportedVersionError):
        _client(_server(seen), flavor="v1").account.update()
    assert seen == []


def test_a_valid_call_on_a_client_that_detects_asks_the_version_first_and_v1_ends_in_a_refusal():
    seen: list = []

    def server(version):
        def handler(request):
            seen.append(request.url.path)
            if request.url.path.endswith("cs/version/"):
                return httpx.Response(200, json={"version": version})
            if request.url.path == "/api/v2/probe/auth/":
                return httpx.Response(200)
            return httpx.Response(200, json=PROFILE)
        return handler

    assert _client(server("2.0.0a4"), flavor="auto").account.get().username == "sdktest"
    assert seen[0].endswith("cs/version/") and seen[-1] == "/api/v2/accounts/profile/"
    seen.clear()
    with pytest.raises(err.UnsupportedVersionError, match="account.get"):
        _client(server("v1.7.4"), flavor="auto").account.get()
    assert "/api/v2/accounts/profile/" not in seen


def test_the_slug_that_trapper_answers_is_the_one_returned():
    def handler(request):
        return httpx.Response(200, json={"default_cs_project": "other"})
    assert _client(handler).account.set_default_cs_project("mamiferos") == "other"


def test_the_answer_of_the_default_project_without_the_field_is_the_slug_that_was_sent():
    def handler(request):
        return httpx.Response(200, json={})
    assert _client(handler).account.set_default_cs_project("mamiferos") == "mamiferos"


def test_nothing_to_change_and_a_missing_avatar_are_refused_before_any_request(tmp_path):
    seen: list = []
    account = _client(_server(seen)).account
    with pytest.raises(ValueError, match="nothing to change"):
        account.update()
    with pytest.raises(ValueError, match="is not the path of a file"):
        account.update(avatar=tmp_path / "nope.png")
    assert seen == []


def test_accept_terms_sends_true_for_both_or_one():
    seen: list = []
    account = _client(_server(seen)).account
    assert account.accept_terms().consented
    account.accept_terms(tos=False)
    account.accept_terms(gdpr=False)
    assert [json.loads(r.content) for r in seen] == [{"gdpr": True, "tos": True}, {"gdpr": True}, {"tos": True}]
    with pytest.raises(ValueError, match="gdpr, tos or both"):
        account.accept_terms(gdpr=False, tos=False)


def test_the_default_project_is_a_slug_an_object_with_a_slug_or_none():
    seen: list = []
    account = _client(_server(seen)).account

    class Project:
        slug = "mamiferos"

    assert account.set_default_cs_project("mamiferos") == "mamiferos"
    assert account.set_default_cs_project(Project()) == "mamiferos"
    assert account.set_default_cs_project(None) is None
    assert [json.loads(r.content) for r in seen] == [{"default_cs_project": s} for s in ("mamiferos", "mamiferos", None)]
    class NoSlug:
        slug = None

    for bad in ("", "  ", 7, NoSlug()):
        with pytest.raises(ValueError, match="slug of a project or None"):
            account.set_default_cs_project(bad)


def test_a_refused_project_says_which_field():
    def handler(request):
        return httpx.Response(400, json={"status": 400, "title": "Bad Request", "detail": "One or more values are not valid.", "errors": [
            {"field": "default_cs_project", "location": "body", "message": "The selected project is invalid."}]},
            headers={"content-type": "application/problem+json"})
    with pytest.raises(err.BadRequestError) as caught:
        _client(handler).account.set_default_cs_project("nope")
    assert caught.value.errors_for("default_cs_project")


def test_the_consent_documents_take_a_language_and_need_no_json_body():
    seen: list = []
    account = _client(_server(seen)).account
    terms = account.terms("es")
    assert isinstance(terms, Consent) and terms.version == "3" and terms.updated_at.year == 2026
    assert seen[0].headers["accept-language"] == "es"
    account.gdpr_notice()
    assert seen[1].url.path == "/api/v2/cs/gdpr/" and "accept-language" not in seen[1].headers
    assert account.terms(validate=False)["content"] == "<p>x</p>"


@pytest.mark.parametrize("language", ["es\r\nX-Evil: 1", "español", "es es", "", "1"])
def test_a_language_that_is_not_a_code_is_refused_before_any_request(language):
    seen: list = []
    with pytest.raises(ValueError, match="language must be a code"):
        _client(_server(seen)).account.terms(language) if language else _client(_server(seen)).account.terms("")
    assert seen == []


def test_a_language_with_no_document_is_empty():
    def handler(request):
        return httpx.Response(200, json={"content": "", "version": ""})
    consent = _client(handler).account.terms("xx")
    assert consent.content == "" and consent.version == "" and consent.updated_at is None


@pytest.mark.parametrize("call", [
    lambda a: a.get(), lambda a: a.update(about_me="x"), lambda a: a.accept_terms(),
    lambda a: a.set_default_cs_project("x"), lambda a: a.terms(), lambda a: a.gdpr_notice(),
])
def test_v1_has_no_such_routes_and_nothing_is_sent(call):
    seen: list = []
    with pytest.raises(err.UnsupportedVersionError, match="account"):
        call(_client(_server(seen), flavor="v1").account)
    assert seen == []
