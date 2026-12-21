"""
End-to-end tests of the annotation routes of the new API (v2). They change classifications, so they only run with
``WILDINTEL_ALLOW_WRITE=1`` against a test server, with the token of an account that administers the project of
``WILDINTEL_CLASSIFICATION_PROJECT_PK``. They accept the terms of that account, which a citizen-science project asks.
"""
from __future__ import annotations

import os

import pytest

from trapper_client import TrapperClient, err


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


@pytest.fixture(scope="module")
def client() -> TrapperClient:
    if _env("WILDINTEL_ALLOW_WRITE") != "1":
        pytest.skip("Set WILDINTEL_ALLOW_WRITE=1 to run the tests that write to the server")
    if not (_env("WILDINTEL_BASE_URL") and _env("WILDINTEL_ACCESS_TOKEN")):
        pytest.skip("Missing WILDINTEL_BASE_URL / WILDINTEL_ACCESS_TOKEN")
    client = TrapperClient(base_url=_env("WILDINTEL_BASE_URL"), access_token=_env("WILDINTEL_ACCESS_TOKEN"))
    if client.api_flavor != "ninja":
        pytest.skip("The annotation routes are of the new API (v2)")
    client.make_request("api/v2/accounts/profile/", method="PATCH", body={"gdpr": True, "tos": True})
    return client


@pytest.fixture(scope="module")
def project() -> int:
    if not _env("WILDINTEL_CLASSIFICATION_PROJECT_PK"):
        pytest.skip("Set WILDINTEL_CLASSIFICATION_PROJECT_PK")
    return int(_env("WILDINTEL_CLASSIFICATION_PROJECT_PK"))


@pytest.fixture(scope="module")
def target(client, project):
    """A resource without an approved result, and one species of the project's classificator."""
    final = next((c for c in client.classification_results.where(query={"project": project}) if not c.approved), None)
    if final is None:
        pytest.skip("Every classification of the project is approved")
    classificator = client.classificators.find(client.classification_projects.find(project).classificator)
    return final.pk, classificator.species[0].pk


@pytest.mark.e2e
def test_annotate_approve_give_feedback_and_delete(client, project, target):
    final, species = target
    results = client.classification_results
    # a row without a box is a group-level annotation: a set of objects refuses a resource that has one
    observation = {"observation_type": "animal", "species": species, "count": 2}

    annotation = results.annotate(final, [observation])
    assert annotation.final_classification == final
    me = annotation.owner

    try:
        results.approve(final, me)
        assert results.find(final).approved

        feedback = results.give_feedback(final, [{**observation, "count": 3}])
        assert feedback.final_classification == final
        with pytest.raises(err.BadRequestError, match="group-level"):
            results.give_feedback_many(project, [final], observation)
    finally:
        results.delete_user_annotation(final, me)
    assert not results.find(final).approved


@pytest.mark.e2e
def test_a_set_and_its_skipped_resources(client, project, target):
    final, species = target
    results = client.classification_results
    observation = {"observation_type": "animal", "species": species, "count": 1}

    results.delete_annotations(project, [final])    # nothing of an earlier test
    try:
        # the resource has no objects: a set of objects has nothing to write on, and Trapper refuses it
        with pytest.raises(err.BadRequestError, match="has objects: annotate them in the Groups tab"):
            results.annotate_many(project, [final, 999999], observation)
        classificator = client.classificators.find(client.classification_projects.find(project).classificator)
        if getattr(classificator, "group_level_annotations", False):
            assert results.set_group_annotations(final, [observation]) == 1
            assert results.set_group_annotations(final, []) == 0
            with pytest.warns(err.SkippedAnnotationsWarning):
                done = results.set_group_annotations_many(project, [final, 999999], [observation])
            assert (done.created, [s.reason for s in done.skipped]) == (1, ["not_found"])
            assert results.set_group_annotations_many(project, [final], []).skipped == []
            with pytest.warns(err.SkippedAnnotationsWarning):    # it has none left to clear
                assert [s.reason for s in results.set_group_annotations_many(project, [final], []).skipped] == ["no_groups"]
        else:
            with pytest.raises(err.BadRequestError, match="not enabled"):
                results.set_group_annotations(final, [observation])
    finally:
        results.delete_annotations(project, [final])


@pytest.mark.e2e
def test_the_annotation_of_a_model(client, project, target):
    final, species = target
    previous = next(iter(client.ai_classifications.where(query={"project": project})), None)
    if previous is None:
        pytest.skip("The project has no AI classification to take the provider from")
    observation = {"observation_type": "animal", "species": species, "count": 1, "confidence": 0.8,
                   "attr_confidence": {"species": 0.7}}

    written = client.ai_classifications.annotate(final, previous.ai_provider, [observation], overwrite=True)
    assert written.final_classification == final
    with pytest.raises(err.ConflictError):
        client.ai_classifications.annotate(final, previous.ai_provider, [observation])


@pytest.mark.e2e
def test_the_server_refuses_a_species_that_does_not_exist(client, target):
    final, _ = target
    with pytest.raises(err.BadRequestError):
        client.classification_results.annotate(final, [{"observation_type": "animal", "species": 99999999}])


@pytest.mark.e2e
def test_favourites_are_set_and_removed(client, target):
    final, _ = target
    results = client.classification_results
    assert results.mark_favorite(final) is None
    assert results.mark_favorite(final) is None            # not a toggle: asking twice is the same
    assert results.mark_favorite(final, False) is None
    assert results.mark_favorite(final, False) is None     # removing what is not there is not an error


@pytest.mark.e2e
def test_a_new_species_request_and_the_server_refusals(client, target):
    final, _ = target
    results = client.classification_results
    try:
        assert results.request_new_species(final, "Lynx lynx", "asked by the e2e tests") is None
    except err.TooManyRequestsError:
        pytest.skip("Trapper limits new-species requests (10 an hour): this account used them already")
    with pytest.raises(err.NotFoundError):                 # the limit is consumed first, then the resource is looked up
        results.request_new_species(999999999, "Lynx lynx", "")


@pytest.mark.e2e
def test_an_attribute_the_classificator_lacks_is_refused(client, target):
    final, species = target
    row = {"observation_type": "animal", "species": species, "attributes": {"e2e_unknown": "x"}}
    with pytest.raises(err.BadRequestError, match="not supported"):
        client.classification_results.annotate(final, [row])


@pytest.mark.e2e
def test_a_species_off_the_classificator_is_saved_with_a_warning(client, project, target):
    final, _ = target
    results = client.classification_results
    classificator = client.classificators.find(client.classification_projects.find(project).classificator)
    listed = {s.pk for s in classificator.species}
    other = next(s.pk for s in client.species.where() if s.pk not in listed)
    with pytest.warns(err.AnnotationValueWarning, match="dynamic.0.species"):
        results.annotate(final, [{"observation_type": "animal", "species": other}])
    results.delete_annotations(project, [final])


@pytest.mark.e2e
def test_check_species_refuses_a_species_off_the_classificator_before_saving(client, project, target):
    final, _ = target
    results = client.classification_results
    classificator = client.classificators.find(client.classification_projects.find(project).classificator)
    listed = [s.pk for s in classificator.species]
    if not listed:
        pytest.skip("The classificator lists no species: it offers every one")
    other = next(s.pk for s in client.species.where() if s.pk not in listed)

    with pytest.raises(ValueError, match=rf"\[{other}\] are not on the classificator"):
        results.annotate(final, [{"observation_type": "animal", "species": other}], check_species=True)
    with pytest.raises(ValueError, match="not on the classificator"):
        results.annotate_many(project, [final], {"observation_type": "animal", "species": other}, check_species=True)

    saved = results.annotate(final, [{"observation_type": "animal", "species": listed[0]}], check_species=True)
    assert saved.pk
    results.delete_annotations(project, [final])


@pytest.mark.e2e
def test_provenance_runs_predictions_and_frames(client, project, tmp_path):
    ai = next((c for c in client.ai_classifications.where(project=project, with_candidates=True)
               if c.ai_run and c.dynamic_attrs), None)
    if ai is None:
        pytest.skip("The project has no AI classification with a run")
    results = client.classification_results

    run = client.ai_runs.find(ai.ai_run)
    assert run.pk == ai.ai_run and run.project == project
    assert ai.ai_run in [r.pk for r in client.ai_runs.where(project=project)]
    assert isinstance(client.ai_runs.snapshot(run), dict)

    predicted = results.predictions(ai)
    assert predicted.classification == ai.pk
    assert {o.pk for o in predicted.dynamic_attrs} == {o.pk for o in ai.dynamic_attrs}

    final = results.find(ai.final_classification)
    assert ai.pk in final.ai_classifications
    with pytest.raises(err.NotFoundError):       # only AI, user and feedback classifications have the route
        client.make_request(f"api/v2/classifications/{final.pk}/predictions/", method="GET")

    if ai.frames_url:
        assert results.download_frames(ai, tmp_path / "frames").stat().st_size > 0
    assert client.resources.download(ai.resource.pk, tmp_path / "original").stat().st_size > 0


@pytest.mark.e2e
def test_a_model_is_evaluated_against_the_approved_results(client, project):
    from trapper_client.evaluation import evaluate_ai

    ai = client.ai_classifications.where(project=project).first(raise_if_missing=False)
    if ai is None:
        pytest.skip("The project has no AI classification")
    report = evaluate_ai(client, project, ai_provider=ai.ai_provider)

    assert report.resources == client.classification_results.where(project=project, approved=True).count()
    assert len(report.not_predicted) <= report.resources
    assert "resources scored" in str(report)
