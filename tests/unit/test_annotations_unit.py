"""The annotation routes of the new API: what the SDK sends, and what it refuses before asking. No server needed."""
from __future__ import annotations

import json

import httpx
import pytest

from trapper_client import TrapperClient, err
from trapper_client.schemas import Observation, Species

RESOURCE = {"id": 3, "resource_type": "I", "deployment": 1, "deployment_id": "D1", "name": "a.jpg", "url": "u",
            "thumbnail_url": "t", "mime_type": "image/jpeg", "date_recorded": "2024-03-01T10:00:00+01:00"}
USER_CLASSIFICATION = {
    "id": 57, "owner": 5, "owner_name": "luis", "final_classification": 23,
    "resource": RESOURCE,
    "dynamic_attrs": [], "static_attrs": {},
}
FOX = {"observation_type": "animal", "species": 8650, "count": 2}


def _client(answer=None, status=200, version="v2"):
    """A real client on a mocked transport; ``sent`` collects (method, path, body)."""
    sent = []

    def handler(request):
        body = json.loads(request.content) if request.content else None
        sent.append((request.method, request.url.path, body))
        return httpx.Response(status, json=answer) if answer is not None else httpx.Response(status)

    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version=version)
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, sent


def test_annotate_sends_the_rows_and_the_static_values():
    client, sent = _client(USER_CLASSIFICATION, 201)

    result = client.classification_results.annotate(23, [FOX], is_setup=False, static_attributes={"weather": "rain"})

    assert result.pk == 57
    assert sent == [("POST", "/api/v2/classifications/23/annotation/",
                     {"dynamic": [FOX], "static": {"weather": "rain", "is_setup": False}})]


def test_an_observation_takes_the_species_object_and_custom_attributes():
    row = Observation(observation_type="animal", species=Species(pk=8650), attributes={"collar": "yes"}).to_row()

    assert row == {"observation_type": "animal", "species": 8650, "attrs": {"collar": "yes"}}
    assert Observation(observation_type="blank", derived_from=7).to_row() == {"observation_type": "blank", "derived_from": 7}


@pytest.mark.parametrize("observation", [
    {"observation_type": "animal", "cuont": 2},                      # Trapper would ignore it
    {"observation_type": "dog"},
    {"observation_type": "animal", "confidence": 0.5},               # only a model's
    {"observation_type": "animal", "attributes": {"count": 3}},
])
def test_a_wrong_observation_is_refused_before_any_request(observation):
    client, sent = _client(USER_CLASSIFICATION)

    with pytest.raises(ValueError):
        client.classification_results.annotate(23, [observation])
    assert sent == []


def test_nothing_to_save_and_approve_ai_with_rows_are_refused():
    client, sent = _client(USER_CLASSIFICATION)

    with pytest.raises(ValueError, match="Nothing to save"):
        client.classification_results.annotate(23)
    with pytest.raises(ValueError, match="approve_ai"):
        client.classification_results.annotate(23, [FOX], approve_ai=True)
    assert sent == []


def test_a_set_reports_what_trapper_skipped():
    client, sent = _client({"skipped": [{"id": 22, "reason": "approved"}]}, 201)

    with pytest.warns(err.SkippedAnnotationsWarning, match=r"22 \(approved\)") as warned:
        result = client.classification_results.annotate_many(1, [15, 22], FOX)

    assert [(s.id, s.reason) for s in result.skipped] == [(22, "approved")]
    assert warned[0].filename == __file__
    assert sent == [("POST", "/api/v2/classification-projects/1/annotations/",
                     {"classifications": [15, 22], "dynamic": [FOX]})]


def test_delete_a_set_sends_a_body():
    client, sent = _client({"deleted": [15], "skipped": []})

    assert client.classification_results.delete_annotations(1, [15]).deleted == [15]
    assert sent == [("DELETE", "/api/v2/classification-projects/1/annotations/", {"classifications": [15]})]


def test_approve_delete_feedback_and_group_annotations():
    client, sent = _client()
    client.classification_results.approve(23, 5)
    client.classification_results.give_feedback_many(1, [23], FOX)
    client.classification_results.delete_user_annotation(23, 5)
    assert [(m, p) for m, p, _ in sent] == [
        ("POST", "/api/v2/classifications/23/approve/"),
        ("POST", "/api/v2/classification-projects/1/feedback/"),
        ("DELETE", "/api/v2/classifications/23/users/5/annotation/"),
    ]
    assert sent[0][2] == {"user": 5}

    client, sent = _client({"created": 0})
    assert client.classification_results.set_group_annotations(23, []) == 0
    assert sent == [("PUT", "/api/v2/classifications/23/group-annotations/", {"dynamic": []})]


def test_the_annotation_of_a_model():
    answer = {"id": 56, "final_classification": 23, "is_approved_result": False, "dynamic_attrs": [],
              "static_attrs": {}, "resource": RESOURCE}
    client, sent = _client(answer, 201)

    result = client.ai_classifications.annotate(23, 1, [{**FOX, "confidence": 0.8}], overwrite=True)

    assert result.pk == 56
    assert sent == [("POST", "/api/v2/classifications/23/ai-annotations/",
                     {"ai_provider": 1, "dynamic": [{**FOX, "confidence": 0.8}], "overwrite": True})]


def test_a_refusal_raises():
    client, _ = _client({"status": 403, "code": "permission_denied", "detail": "No."}, 403)

    with pytest.raises(err.ForbiddenError):
        client.classification_results.approve(23, 5)


@pytest.mark.parametrize("call", [
    lambda c: c.classification_results.annotate(23, [FOX]),
    lambda c: c.classification_results.annotate_many(1, [23], FOX),
    lambda c: c.classification_results.delete_annotations(1, [23]),
    lambda c: c.classification_results.delete_user_annotation(23, 5),
    lambda c: c.classification_results.approve(23, 5),
    lambda c: c.classification_results.give_feedback(23, [FOX]),
    lambda c: c.classification_results.give_feedback_many(1, [23], FOX),
    lambda c: c.classification_results.set_group_annotations(23, []),
    lambda c: c.ai_classifications.annotate(23, 1, [FOX]),
])
def test_v1_has_no_route_for_them(call):
    client, sent = _client(version="v1")

    with pytest.raises(err.UnsupportedVersionError):
        call(client)
    assert sent == []


def test_favourites_are_set_not_toggled():
    client, sent = _client(status=201)

    assert client.classification_results.mark_favorite(23) is None
    client.classification_results.mark_favorite(23, False)

    assert sent == [("POST", "/api/v2/classifications/23/mark-as-favorite/", {"is_favorite": True}),
                    ("POST", "/api/v2/classifications/23/mark-as-favorite/", {"is_favorite": False})]


@pytest.mark.parametrize("value", [1, 0, "yes", None])
def test_a_favourite_must_be_a_bool(value):
    client, sent = _client(status=201)
    with pytest.raises(ValueError, match="True or False"):
        client.classification_results.mark_favorite(23, value)
    assert sent == []


def test_a_new_species_request_sends_both_texts():
    client, sent = _client(status=201)

    client.classification_results.request_new_species(23, "Lynx lynx", "seen at dusk")

    assert sent == [("POST", "/api/v2/classifications/23/request-new-species/",
                     {"species": "Lynx lynx", "comment": "seen at dusk"})]


@pytest.mark.parametrize("species, comment, message", [
    ("x" * 51, "ok", "species is 51"),
    ("ok", "x" * 501, "comment is 501"),
    (None, "ok", "species must be text"),
    ("ok", 3, "comment must be text"),
])
def test_a_wrong_new_species_request_is_refused_before_any_request(species, comment, message):
    client, sent = _client(status=201)
    with pytest.raises(ValueError, match=message):
        client.classification_results.request_new_species(23, species, comment)
    assert sent == []


def test_the_limit_of_requests_has_its_own_error():
    client, _ = _client({"status": 429, "code": "throttled", "title": "Too many requests", "detail": "slow down"}, 429)
    with pytest.raises(err.TooManyRequestsError) as caught:
        client.classification_results.request_new_species(23, "Lynx lynx", "")
    assert isinstance(caught.value, err.APIError)


@pytest.mark.parametrize("call", [
    lambda c: c.classification_results.mark_favorite(23),
    lambda c: c.classification_results.request_new_species(23, "a", "b"),
])
def test_favourites_and_species_requests_need_the_new_api(call):
    client, sent = _client(status=201, version="v1")
    with pytest.raises(err.UnsupportedVersionError):
        call(client)
    assert sent == []
