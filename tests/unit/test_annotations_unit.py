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


def test_feedback_on_a_set_reports_what_trapper_skipped():
    client, sent = _client({"skipped": [{"id": 23, "reason": "no_objects"}], "warnings": []}, 201)

    with pytest.warns(err.SkippedAnnotationsWarning, match=r"23 \(no_objects\)"):
        result = client.classification_results.give_feedback_many(1, [23, 24], FOX)

    assert [(s.id, s.reason) for s in result.skipped] == [(23, "no_objects")]
    assert sent == [("POST", "/api/v2/classification-projects/1/feedback/",
                     {"classifications": [23, 24], "dynamic": [FOX]})]


def test_group_annotations_of_a_set():
    client, sent = _client({"created": 4, "skipped": [{"id": 9, "reason": "no_groups"}], "warnings": []})

    with pytest.warns(err.SkippedAnnotationsWarning, match=r"9 \(no_groups\)"):
        result = client.classification_results.set_group_annotations_many(1, [8, 9], [FOX, FOX])

    assert (result.created, [(s.id, s.reason) for s in result.skipped]) == (4, [(9, "no_groups")])
    assert sent == [("PUT", "/api/v2/classification-projects/1/group-annotations/",
                     {"classifications": [8, 9], "dynamic": [FOX, FOX]})]


def test_a_set_has_at_most_10000_resources():
    client, sent = _client()

    with pytest.raises(ValueError, match="10,000"):
        client.classification_results.annotate_many(1, range(10_001), FOX)
    assert sent == []


def test_group_annotations_of_a_set_need_resources():
    client, sent = _client()

    with pytest.raises(ValueError):
        client.classification_results.set_group_annotations_many(1, [], [FOX])
    assert sent == []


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
    lambda c: c.classification_results.set_group_annotations_many(1, [23], []),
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


# ── check_species: refuse a species the classificator does not list, before saving ─────────────────────────────

def _checking_client(listed=(8650, 1130), project=4, classification=None):
    """A client whose project and classificator are known without a request; ``reads`` counts those lookups."""
    from types import SimpleNamespace
    client, sent = _client(classification or USER_CLASSIFICATION, 201)
    reads = []
    real = client.get_one

    def get_one(path, *a, **kw):
        if path.startswith("api/v2/classifications/") and path.endswith("/") and path.count("/") == 4:
            reads.append(path)
            return {"id": 23, "project": project}
        return real(path, *a, **kw)

    client.get_one = get_one
    client.__dict__["classification_projects"] = SimpleNamespace(
        find=lambda pk: reads.append(f"project {pk}") or SimpleNamespace(classificator=9))
    client.__dict__["classificators"] = SimpleNamespace(
        find=lambda pk: reads.append(f"classificator {pk}") or SimpleNamespace(species=[Species(pk=p) for p in listed]))
    return client, sent, reads


UNLISTED = {"observation_type": "animal", "species": 999}


def test_a_listed_species_is_sent_and_an_unlisted_one_is_refused_before_saving():
    client, sent, _ = _checking_client()

    client.classification_results.annotate(23, [FOX | {"species": 8650}], check_species=True)
    assert len(sent) == 1

    with pytest.raises(ValueError, match=r"\[999\] are not on the classificator of project 4"):
        client.classification_results.annotate(23, [UNLISTED], check_species=True)
    assert len(sent) == 1  # nothing more was written


def test_it_is_off_by_default():
    client, sent, reads = _checking_client()

    client.classification_results.annotate(23, [UNLISTED])

    assert len(sent) == 1 and reads == []


def test_an_empty_classificator_offers_every_species():
    client, sent, _ = _checking_client(listed=())

    client.classification_results.annotate(23, [UNLISTED], check_species=True)

    assert len(sent) == 1


def test_the_project_and_its_species_are_read_once():
    client, _, reads = _checking_client()

    for _ in range(3):
        client.classification_results.annotate(23, [FOX | {"species": 8650}], check_species=True)

    assert reads == ["api/v2/classifications/23/", "project 4", "classificator 9"]


def test_the_species_are_read_again_after_a_while(monkeypatch):
    from trapper_client.components import _annotations
    client, _, reads = _checking_client()
    client.classification_results.annotate(23, [FOX | {"species": 8650}], check_species=True)
    monkeypatch.setattr(_annotations, "SPECIES_TTL", -1.0)

    client.classification_results.annotate(23, [FOX | {"species": 8650}], check_species=True)

    assert reads.count("classificator 9") == 2


def test_an_unreadable_classificator_leaves_the_check_to_trapper(caplog):
    client, sent, _ = _checking_client()

    def broken(pk):
        raise RuntimeError("no access")
    client.__dict__["classificators"].find = broken

    client.classification_results.annotate(23, [UNLISTED], check_species=True)

    assert len(sent) == 1 and "could not be read" in caplog.text


def test_the_bulk_methods_check_with_the_project_they_are_given():
    client, sent, reads = _checking_client()

    with pytest.raises(ValueError, match="project 4"):
        client.classification_results.annotate_many(4, [1, 2], UNLISTED, check_species=True)
    with pytest.raises(ValueError, match="project 4"):
        client.classification_results.give_feedback_many(4, [1, 2], UNLISTED, check_species=True)

    assert sent == [] and not any(r.startswith("api/v2/classifications") for r in reads)


def test_feedback_and_group_annotations_check_too():
    client, sent, _ = _checking_client()

    with pytest.raises(ValueError, match="not on the classificator"):
        client.classification_results.give_feedback(23, [UNLISTED], check_species=True)
    with pytest.raises(ValueError, match="not on the classificator"):
        client.classification_results.set_group_annotations(23, [UNLISTED], check_species=True)

    assert sent == []


def test_an_annotation_without_observations_has_nothing_to_check():
    client, sent, reads = _checking_client()

    client.classification_results.annotate(23, is_setup=True, check_species=True)

    assert len(sent) == 1 and reads == []


def test_an_ai_annotation_checks_too():
    client, sent, _ = _checking_client()

    with pytest.raises(ValueError, match="not on the classificator"):
        client.ai_classifications.annotate(23, 1, [UNLISTED | {"confidence": 0.9}], check_species=True)

    assert sent == []
