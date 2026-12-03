"""Lazy queries over the files of the new API (``LazyRows``), and the profile of one user (``users.find``).

No server needed: ``httpx.MockTransport`` stands for one.
"""
from __future__ import annotations

import httpx

from trapper_client.api_query import APIQuery, LazyRows
from trapper_client.schemas import User
from trapper_client.trapper_client import TrapperClient

OBSERVATIONS_CSV = (
    "observationID,deploymentID,mediaID,eventID,eventStart,eventEnd,observationLevel,observationType,"
    "scientificName,count,lifeStage,sex,behavior,classificationMethod\n"
    "1,d1,1,e1,2024-03-01T10:00:00+01:00,2024-03-01T10:00:00+01:00,media,animal,Lynx pardinus,1,adult,male,,human\n"
    "2,d1,2,e2,2024-03-02T10:00:00+01:00,2024-03-02T10:00:00+01:00,media,animal,Meles meles,2,adult,female,,human\n"
)
MEDIA_CSV = (
    "mediaID,deploymentID,captureMethod,timestamp,filePath,filePublic,fileName,fileMediatype,exifData,favorite,mediaComments\n"
    "1,d1,activityDetection,2024-03-01T10:00:00+01:00,http://trapper.test/f/1,true,a.jpg,image/jpeg,,false,\n"
    "2,d1,activityDetection,2024-03-02T10:00:00+01:00,http://trapper.test/f/2,false,b.jpg,image/jpeg,,false,\n"
)


def _client(handler):
    client = TrapperClient(base_url="http://trapper.test", access_token="t", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client


class TestLazyRows:

    def test_nothing_is_read_until_it_is_iterated(self):
        calls = []
        query = LazyRows(lambda: calls.append(1) or [1, 2, 3])
        assert calls == [] and isinstance(query, APIQuery)
        assert list(query) == [1, 2, 3]
        assert calls == [1]

    def test_filter_fn_is_applied(self):
        assert list(LazyRows(lambda: [1, 2, 3, 4], filter_fn=lambda n: n % 2 == 0)) == [2, 4]

    def test_it_works_in_a_with_block_and_stays_exhausted(self):
        with LazyRows(lambda: [1, 2]) as query:
            assert next(query) == 1
        try:
            next(query)
        except StopIteration:
            pass
        else:
            raise AssertionError("the query was not closed")

    def test_close_stops_it_before_the_end(self):
        query = LazyRows(lambda: [1, 2, 3])
        assert next(query) == 1
        query.close()
        assert list(query) == []


class TestTablesAreLazyQueriesOnTheNewApi:

    @staticmethod
    def _server(calls):
        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request.url.path)
            if request.url.path == "/api/cs/version/":
                return httpx.Response(200, json={"version": "2.0.0a4"})
            if request.url.path == "/api/v2/probe/auth/":
                return httpx.Response(200)
            if request.url.path == "/api/v2/classifications/export/observations/":
                return httpx.Response(200, content=OBSERVATIONS_CSV, headers={"content-type": "text/csv"})
            if request.url.path == "/api/v2/classifications/export/media/":
                return httpx.Response(200, content=MEDIA_CSV, headers={"content-type": "text/csv"})
            return httpx.Response(404, json={"status": 404, "title": "Not Found", "detail": "x", "code": "not_found", "errors": []})
        return handler

    def test_where_project_results(self):
        calls: list = []
        client = _client(self._server(calls))
        query = client.classification_results.where_project_results(1)
        assert isinstance(query, APIQuery)
        assert "/api/v2/classifications/export/observations/" not in calls  # nothing is requested yet
        with query:
            rows = list(query)
        assert [row.scientificName for row in rows] == ["Lynx pardinus", "Meles meles"]

    def test_where_project_media(self):
        client = _client(self._server([]))
        query = client.classification_media.where_project_media(1)
        assert isinstance(query, APIQuery)
        assert [row.mediaID for row in query] == [1, 2]

    def test_where_collection_media_sends_the_collection(self):
        seen: list = []

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/cs/version/":
                return httpx.Response(200, json={"version": "2.0.0a4"})
            if request.url.path == "/api/v2/probe/auth/":
                return httpx.Response(200)
            seen.append(dict(request.url.params))
            return httpx.Response(200, content=MEDIA_CSV, headers={"content-type": "text/csv"})

        query = _client(handler).classification_media.where_collection_media(1, 5)
        assert isinstance(query, APIQuery)
        assert len(list(query)) == 2
        assert seen[0]["collection"] == "5" and seen[0]["project"] == "1"


class TestUsersFindOnTheNewApi:

    def test_find_reads_the_profile_of_the_user(self):
        paths: list = []

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/cs/version/":
                return httpx.Response(200, json={"version": "2.0.0a4"})
            if request.url.path == "/api/v2/probe/auth/":
                return httpx.Response(200)
            paths.append(request.url.path)
            return httpx.Response(200, json={
                "id": 4, "name": "Ana", "first_name": "Ana", "last_name": "", "avatar": "", "username": "ana",
                "institution": "UPM", "about_me": "", "classification_projects": ["Mamíferos"],
            })

        user = _client(handler).users.find(4)
        assert paths == ["/api/v2/users/4/profile/"]
        assert isinstance(user, User)
        assert (user.pk, user.username, user.email, user.institution, user.classification_projects) == (
            4, "ana", None, "UPM", ["Mamíferos"])


class TestClientClosesItsConnections:

    def test_close_closes_both_http_clients(self):
        client = TrapperClient(base_url="http://trapper.test", access_token="t", trapper_version="v2")
        client.close()
        assert client._client.is_closed and client._web_client.is_closed

    def test_it_is_a_context_manager(self):
        with TrapperClient(base_url="http://trapper.test", access_token="t", trapper_version="v1") as client:
            assert not client._client.is_closed
        assert client._client.is_closed and client._web_client.is_closed
