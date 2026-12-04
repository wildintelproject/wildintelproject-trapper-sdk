"""Regressions of the pk of ``users.find()`` and of the answer of ``remove_collection()``.

Both were found while reviewing the 0.1.0 tree: the new API built the URL of a user from the object it was given
instead of its pk, and a refused unlink was reported as "Trapper did not unlink it". Mocked: no server needed.
"""
from __future__ import annotations

import httpx
import pytest

from trapper_client import err
from trapper_client.components.classification_projects import ClassificationProjectsComponent
from trapper_client.components.users import UsersComponent
from trapper_client.schemas import User

BASE = "https://trapper.test"
USER_ROW = {"pk": 7, "username": "ana", "first_name": "Ana", "last_name": "R"}


def _client(flavor: str, version: str, handler=None):
    """A real client on a mocked transport, so the URL it builds is what a server would read."""
    from trapper_client.api_client_base import APIClientBase

    handler = handler or (lambda request: httpx.Response(200, json=USER_ROW))
    client = APIClientBase(
        base_url=BASE, access_token="SECRET", trapper_version=version,
        user_name="ana@trapper.test", user_password="secret",
    )
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    client._web_client = httpx.Client(transport=httpx.MockTransport(handler))
    # an open web session: ``session_login()`` then does nothing, so the tests see the request they care about
    client._web_client.cookies.set("sessionid", "abc123")
    client._web_client.cookies.set("csrftoken", "tok")
    client._web_csrf_token = "tok"
    if flavor == "legacy":
        client._detected_version = version
        client._detected_flavor = "legacy"
    return client


def _user(pk: int = 7) -> User:
    return User.model_construct(pk=pk, username="ana")


# ── users.find(): the pk goes in the URL, whatever it came as ────────────────

class TestUsersFindTakesTheObject:

    @pytest.mark.parametrize("given", [7, "7", " 7 "], ids=["int", "text", "padded"])
    def test_the_pk_goes_in_the_new_api_url(self, given):
        seen: list[str] = []
        client = _client("ninja", "v2", lambda request: (seen.append(str(request.url)),
                                                         httpx.Response(200, json=USER_ROW))[1])
        UsersComponent(client).find(given)
        assert seen == [f"{BASE}/api/v2/users/7/profile/"]

    def test_the_user_object_goes_in_the_new_api_url(self):
        """The bug: the model was put in the URL as it reprs (``users/pk=7 username='ana'/profile/``)."""
        seen: list[str] = []
        client = _client("ninja", "v2", lambda request: (seen.append(str(request.url)),
                                                         httpx.Response(200, json=USER_ROW))[1])
        found = UsersComponent(client).find(_user(7))
        assert seen == [f"{BASE}/api/v2/users/7/profile/"]
        assert found.pk == 7

    def test_the_user_object_still_works_on_v1(self):
        seen: list[str] = []
        client = _client("legacy", "v1", lambda request: (seen.append(str(request.url)),
                                                          httpx.Response(200, json=USER_ROW))[1])
        UsersComponent(client).find(_user(7))
        assert seen == [f"{BASE}/accounts/api/users/7"]

    def test_another_object_is_refused_before_any_request(self):
        client = _client("ninja", "v2")
        with pytest.raises(TypeError, match="pk takes a primary key"):
            UsersComponent(client).find(object())


# ── remove_collection(): the answer of the server is read ────────────────────

class TestRemoveCollectionReadsTheAnswer:

    def _component(self, status: int, body: str, answers: list):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(status, text=body, request=request)

        client = _client("legacy", "v1", handler)
        component = ClassificationProjectsComponent(client)
        answers_iter = iter(answers)
        component.find_collection_in_project = lambda **kwargs: next(answers_iter)
        return component

    def test_a_refusal_is_reported_with_its_status(self):
        """The bug: a 403 from the web action was thrown away and only showed as "still linked"."""
        component = self._component(403, "<title>Forbidden</title>", [11])
        with pytest.raises(err.ForbiddenError, match="refused to unlink collection 5 from project 2"):
            component.remove_collection(project_pk=2, collection_pk=5)

    def test_a_server_error_is_reported_with_its_status(self):
        component = self._component(500, "<title>Server Error</title>", [11])
        with pytest.raises(err.ServerError, match="HTTP 500"):
            component.remove_collection(project_pk=2, collection_pk=5)

    def test_an_accepted_unlink_returns_true(self):
        component = self._component(200, "ok", [11, None])
        assert component.remove_collection(project_pk=2, collection_pk=5) is True

    def test_an_accepted_but_ineffective_unlink_says_so(self):
        component = self._component(200, "ok", [11, 11])
        with pytest.raises(err.APIError, match="did not unlink collection 5"):
            component.remove_collection(project_pk=2, collection_pk=5)

    def test_a_collection_that_was_never_linked_is_false(self):
        component = self._component(200, "ok", [None])
        assert component.remove_collection(project_pk=2, collection_pk=5) is False
