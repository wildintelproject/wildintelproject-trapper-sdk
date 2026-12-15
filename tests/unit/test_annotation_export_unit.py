"""Export the classifications of a project as JSONL or CSV. No server needed."""
import csv
import json
from unittest.mock import MagicMock

import httpx
import pytest

from trapper_client import TrapperClient, err
from trapper_client.annotation_export import AnnotationExport, export_annotations
from trapper_client.schemas import AIClassification, Classification

RESOURCE = {"pk": 5, "name": "cam01_0004", "resource_type": "I", "mime": "image/jpeg", "deployment": 3,
            "deployment_id": "cam01-2024a", "date_recorded": "2024-03-19T13:30:31+01:00",
            "url": "/storage/resource/media/5/pfile/", "url_original": "/storage/resource/media/5/file/"}


def _classification(pk, observations, resource_pk=None):
    return Classification.model_validate({
        "pk": pk, "resource": {**RESOURCE, "pk": resource_pk or pk}, "collection": 1, "updated_at": "2026-12-08T22:57:39Z",
        "approved": True, "approved_by_name": "ana", "approved_at": "2026-12-09T10:00:00Z", "project": 1,
        "is_setup": False, "classified": True, "classified_ai": True, "bboxes": True,
        "dynamic_attrs": observations})


def _obs(pk, species="Lynx pardinus", count="2", observation_type="animal", **extra):
    return {"pk": pk, "observation_type": observation_type, "species": species, "count": count, "sex": "male",
            "age": "adult", "behaviour": "undefined", "individual_id": None, "bbox": [0.1, 0.2, 0.3, 0.4],
            "observation_level": "group", "first_frame_index": 0, "distance": None, **extra}


def _ai(pk, final, provider=1, run="run-a", confidence=0.93):
    return AIClassification.model_validate({
        "pk": pk, "final_classification": final, "resource": {"pk": final}, "ai_provider": provider,
        "ai_provider_name": f"model {provider}", "ai_run": run, "project": 1, "approved": False,
        "dynamic_attrs": [{"pk": 70 + pk, "observation_type": "animal", "species": "Lynx pardinus", "count": "1",
                           "bbox": [0.1, 0.1, 0.3, 0.3], "confidence": confidence,
                           "observation_level": "individual", "first_frame_index": 3, "distance": 12.5,
                           "attrs": {"collar": "yes"}, "attr_confidence": {"collar": 0.8},
                           "predictions": [{"observation": 70 + pk, "attribute_type": "species", "value": "Lynx pardinus", "label": "",
                                            "confidence": confidence, "tier": "direct", "is_winner": True,
                                            "stage_order": 0, "ai_provider": 7, "ai_provider_name": "stage model",
                                            "ai_run": "run-stage", "created_at": "2026-12-08T22:58:00Z",
                                            "species": {"pk": 1, "latin_name": "Lynx pardinus"},
                                            "candidates": [{"label": "", "value": "Lynx lynx",
                                                            "species": {"pk": 2, "latin_name": "Lynx lynx"},
                                                            "confidence": 0.05}]},
                                           {"observation": 70 + pk, "attribute_type": "count", "numeric_value": 2.0,
                                            "confidence": 0.7}]}]})


def _client(results, ais=(), flavor="ninja"):
    client = MagicMock()
    client.api_flavor = flavor
    client.classification_results.where.return_value = iter(results)
    client.ai_classifications.where.side_effect = lambda **kw: iter(ais)
    return client


def _read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_jsonl_has_one_record_per_classification_with_its_observations_nested(tmp_path):
    client = _client([_classification(1, [_obs(10), _obs(11, "Sus scrofa", count="1")]), _classification(2, [])])

    done = export_annotations(client, tmp_path / "a.jsonl", project=1)

    first, second = _read(tmp_path / "a.jsonl")
    assert first["classification"] == 1 and first["resource"] == 1 and first["approved_by"] == "ana"
    assert first["updated_at"].startswith("2026-12-08") and first["approved_at"].startswith("2026-12-09")
    assert [o["species"] for o in first["observations"]] == ["Lynx pardinus", "Sus scrofa"]
    assert first["observations"][0]["count"] == 2 and first["observations"][0]["bbox"] == [0.1, 0.2, 0.3, 0.4]
    assert second["observations"] == [] and "predictions" not in first
    assert done == AnnotationExport(tmp_path / "a.jsonl", "jsonl", 2, 2)
    client.classification_results.where.assert_called_once_with(project=1)


def test_csv_has_one_row_per_observation_and_a_blank_is_one_row(tmp_path):
    client = _client([_classification(1, [_obs(10), _obs(11, "Sus scrofa")]), _classification(2, [])])

    done = export_annotations(client, tmp_path / "a.csv", project=1)

    with open(tmp_path / "a.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [(r["classification"], r["observation"], r["species"]) for r in rows] == [
        ("1", "10", "Lynx pardinus"), ("1", "11", "Sus scrofa"), ("2", "", "")]
    assert rows[0]["bbox"] == "[0.1, 0.2, 0.3, 0.4]" and rows[0]["approved"] == "True"
    assert "predictions" not in rows[0] and "resource_name" not in rows[0]
    assert done.classifications == 2 and done.rows == 3


def test_the_resource_is_added_on_request_in_both_formats(tmp_path):
    client = _client([_classification(1, [_obs(10)])])
    export_annotations(client, tmp_path / "a.jsonl", project=1, include_resource=True)
    assert _read(tmp_path / "a.jsonl")[0]["resource"] == {
        "pk": 1, "name": "cam01_0004", "resource_type": "I", "mime": "image/jpeg",
        "date_recorded": "2024-03-19T13:30:31+01:00", "deployment": 3, "deployment_id": "cam01-2024a",
        "url": "/storage/resource/media/5/pfile/"}

    client = _client([_classification(1, [_obs(10)])])
    export_annotations(client, tmp_path / "a.csv", project=1, include_resource=True)
    with open(tmp_path / "a.csv", encoding="utf-8", newline="") as f:
        row = next(csv.DictReader(f))
    assert (row["resource"], row["resource_name"], row["resource_deployment_id"]) == ("1", "cam01_0004", "cam01-2024a")


def test_the_predictions_of_each_resource_are_joined_with_one_read_of_the_ai_classifications(tmp_path):
    ais = [_ai(54, final=1), _ai(55, final=1, provider=2, run="run-b", confidence=0.4), _ai(56, final=9)]
    client = _client([_classification(1, [_obs(10)]), _classification(2, [_obs(11)])], ais)

    export_annotations(client, tmp_path / "a.jsonl", project=1, include_predictions=True)

    first, second = _read(tmp_path / "a.jsonl")
    assert [p["ai_classification"] for p in first["predictions"]] == [54, 55]
    assert first["predictions"][1]["ai_provider_name"] == "model 2" and first["predictions"][1]["ai_run"] == "run-b"
    guess = first["predictions"][0]["observations"][0]
    assert guess["confidence"] == 0.93 and guess["bbox"] == [0.1, 0.1, 0.3, 0.3]
    verdict = guess["predictions"][0]
    assert verdict["value"] == "Lynx pardinus" and verdict["is_winner"] is True and "candidates" not in guess
    assert verdict["species"] == "Lynx pardinus" and verdict["numeric_value"] is None
    # who made each prediction, which can differ from the AI classification's own (a later stage of the pipeline)
    assert (verdict["stage_order"], verdict["ai_provider"], verdict["ai_provider_name"], verdict["ai_run"]) == (
        0, 7, "stage model", "run-stage")
    assert verdict["created_at"].startswith("2026-12-08T22:58:00")
    assert verdict["candidates"] == [{"label": "", "value": "Lynx lynx", "species": "Lynx lynx", "confidence": 0.05}]
    counted = guess["predictions"][1]  # a numeric one: its value is in numeric_value, and it has no species
    assert counted["attribute_type"] == "count" and counted["numeric_value"] == 2.0 and counted["value"] is None
    assert counted["species"] is None and counted["candidates"] is None
    assert counted["ai_provider"] is None and counted["stage_order"] is None and counted["created_at"] is None
    assert second["predictions"] == []
    client.ai_classifications.where.assert_called_once_with(project=1, with_candidates=True)


def test_a_model_or_a_run_can_be_chosen_for_the_predictions(tmp_path):
    client = _client([_classification(1, [])], [_ai(54, final=1)])

    export_annotations(client, tmp_path / "a.jsonl", project=1, include_predictions=True, ai_provider=3, ai_run="r")

    client.ai_classifications.where.assert_called_once_with(project=1, with_candidates=True, ai_provider=3, ai_run="r")
    with pytest.raises(ValueError, match="include_predictions"):
        export_annotations(client, tmp_path / "b.jsonl", project=1, ai_run="r")


def test_in_csv_the_predictions_are_a_json_text(tmp_path):
    client = _client([_classification(1, [_obs(10)])], [_ai(54, final=1)])

    export_annotations(client, tmp_path / "a.csv", project=1, include_predictions=True)

    with open(tmp_path / "a.csv", encoding="utf-8", newline="") as f:
        row = next(csv.DictReader(f))
    assert json.loads(row["predictions"])[0]["ai_classification"] == 54


def test_filters_go_to_where_and_the_format_comes_from_the_suffix_or_the_argument(tmp_path):
    client = _client([])
    export_annotations(client, tmp_path / "a.csv", project=1, approved=True, deployment=4)
    client.classification_results.where.assert_called_once_with(project=1, approved=True, deployment=4)
    assert (tmp_path / "a.csv").read_text().startswith("classification,project,approved")  # the header, no rows

    done = export_annotations(_client([]), tmp_path / "data.txt", project=1, format="CSV")
    assert done.format == "csv"
    with pytest.raises(ValueError, match="format"):
        export_annotations(_client([]), tmp_path / "data.txt", project=1)
    with pytest.raises(ValueError, match="format"):
        export_annotations(_client([]), tmp_path / "a.jsonl", project=1, format="xml")


def test_a_failure_leaves_nothing_and_the_progress_ends_not_ok(tmp_path):
    def broken():
        yield _classification(1, [_obs(10)])
        raise httpx.ReadError("cut")

    client = _client([])
    client.classification_results.where.return_value = broken()
    events = []

    with pytest.raises(httpx.ReadError):
        export_annotations(client, tmp_path / "a.jsonl", project=1,
                           progress_callback=lambda e, d: events.append((e, dict(d))))

    assert list(tmp_path.iterdir()) == []
    assert [e for e, _ in events] == ["start", "advance", "finish"] and events[-1][1]["ok"] is False
    assert events[0][1]["task"] == "export" and events[0][1]["unit"] == "classifications"


def test_a_file_already_there_is_kept_when_the_export_fails(tmp_path):
    (tmp_path / "a.jsonl").write_text("old\n")
    client = _client([])
    client.classification_results.where.side_effect = httpx.ReadError("cut")

    with pytest.raises(httpx.ReadError):
        export_annotations(client, tmp_path / "a.jsonl", project=1)

    assert (tmp_path / "a.jsonl").read_text() == "old\n" and [p.name for p in tmp_path.iterdir()] == ["a.jsonl"]


def test_progress_is_told_once_per_classification(tmp_path):
    events = []
    export_annotations(_client([_classification(1, [_obs(10)]), _classification(2, [])]), tmp_path / "a.csv",
                       project=1, progress_callback=lambda e, d: events.append((e, d["done"])))
    assert events == [("start", 0), ("advance", 1), ("advance", 2), ("finish", 2)]


def test_trapper_v1_is_refused_before_anything_is_read(tmp_path):
    client = _client([], flavor="legacy")
    with pytest.raises(err.UnsupportedVersionError):
        export_annotations(client, tmp_path / "a.jsonl", project=1)
    client.classification_results.where.assert_not_called()


def test_the_component_method_reads_every_page_through_the_client(tmp_path):
    def handler(request):
        page = int(request.url.params.get("page", 1))
        body = {"pagination": {"page": page, "pages": 2, "page_size": 1, "total": 2},
                "results": [_classification(page, [_obs(10 + page)]).model_dump(mode="json", by_alias=False)]}
        return httpx.Response(200, json=body)

    client = TrapperClient(base_url="https://trapper.test", access_token="T", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))

    done = client.classification_results.export_annotations(1, tmp_path / "a.jsonl", approved=True)

    assert done.classifications == 2 and [r["classification"] for r in _read(tmp_path / "a.jsonl")] == [1, 2]


def test_the_ai_observations_keep_their_level_frame_distance_and_custom_attributes(tmp_path):
    client = _client([_classification(1, [_obs(10, attrs={"collar": "yes", "group_size": 3})])], [_ai(54, final=1)])

    export_annotations(client, tmp_path / "a.jsonl", project=1, include_predictions=True)

    record = _read(tmp_path / "a.jsonl")[0]
    assert record["observations"][0]["attrs"] == {"collar": "yes", "group_size": 3}
    guess = record["predictions"][0]["observations"][0]
    assert (guess["observation_level"], guess["first_frame_index"], guess["distance"]) == ("individual", 3, 12.5)
    assert guess["attrs"] == {"collar": "yes"} and guess["attr_confidence"] == {"collar": 0.8}


def test_in_csv_the_custom_attributes_are_a_json_text_and_empty_ones_are_blank(tmp_path):
    client = _client([_classification(1, [_obs(10, attrs={"collar": "yes"}), _obs(11)])])

    export_annotations(client, tmp_path / "a.csv", project=1)

    with open(tmp_path / "a.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert json.loads(rows[0]["attrs"]) == {"collar": "yes"} and rows[1]["attrs"] == ""
    assert rows[0]["attr_confidence"] == ""


def test_the_example_of_the_docstring_runs_and_the_class_is_in_the_package(tmp_path):
    import trapper_client

    client = TrapperClient(base_url="https://trapper.test", access_token="T", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(
        200, json={"pagination": {"page": 1, "pages": 1, "page_size": 1, "total": 0}, "results": []})))

    done = client.classification_results.export_annotations(
        1, tmp_path / "annotations.jsonl", approved=True, include_predictions=True, include_resource=True)

    assert isinstance(done, trapper_client.AnnotationExport) and done.classifications == 0


def test_a_custom_attribute_named_value_is_kept_and_the_observation_parses(tmp_path):
    from trapper_client.schemas import AIObservationAttr

    parsed = AIObservationAttr.model_validate(
        {"observation_type": "animal", "attrs": {"value": "yes"}, "attr_confidence": {"value": 0.8}})
    assert parsed.attrs == {"value": "yes"} and parsed.attr_confidence == {"value": 0.8}

    client = _client([_classification(1, [_obs(10, attrs={"value": "yes"}, attr_confidence={"value": 0.8})])])
    export_annotations(client, tmp_path / "a.jsonl", project=1)
    observation = _read(tmp_path / "a.jsonl")[0]["observations"][0]
    assert observation["attrs"] == {"value": "yes"} and observation["attr_confidence"] == {"value": 0.8}


def test_the_predictions_of_an_ai_classification_without_final_classification_are_found_by_the_resource(tmp_path):
    lost = _ai(54, final=1)
    lost.final_classification = None
    lost.resource = lost.resource.model_copy(update={"pk": 2})
    client = _client([_classification(1, [_obs(10)]), _classification(2, [_obs(11)])], [lost, _ai(55, final=1)])

    export_annotations(client, tmp_path / "a.jsonl", project=1, include_predictions=True)

    first, second = _read(tmp_path / "a.jsonl")
    assert [p["ai_classification"] for p in first["predictions"]] == [55]
    assert [p["ai_classification"] for p in second["predictions"]] == [54]


def test_a_csv_cell_that_a_spreadsheet_would_run_gets_a_quote_and_jsonl_is_left_alone(tmp_path):
    observations = [_obs(10, individual_id="=HYPERLINK(\"http://x\")"), _obs(11, individual_id="-3"),
                    _obs(12, individual_id="@sum"), _obs(13, individual_id="+1"), _obs(14, individual_id="fine")]
    export_annotations(_client([_classification(1, observations)]), tmp_path / "a.csv", project=1)

    with open(tmp_path / "a.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["individual_id"] for r in rows] == ["'=HYPERLINK(\"http://x\")", "'-3", "'@sum", "'+1", "fine"]
    assert rows[0]["bbox"] == "[0.1, 0.2, 0.3, 0.4]" and rows[0]["count"] == "2"  # a number or a JSON text is not text

    export_annotations(_client([_classification(1, observations)]), tmp_path / "b.csv", project=1,
                       spreadsheet_safe=False)
    with open(tmp_path / "b.csv", encoding="utf-8", newline="") as f:
        assert next(csv.DictReader(f))["individual_id"] == '=HYPERLINK("http://x")'

    export_annotations(_client([_classification(1, observations)]), tmp_path / "a.jsonl", project=1)
    assert _read(tmp_path / "a.jsonl")[0]["observations"][0]["individual_id"] == '=HYPERLINK("http://x")'


def test_two_exports_to_the_same_file_do_not_share_their_staging_file(tmp_path):
    target = tmp_path / "a.jsonl"
    seen = []

    def first_while_second_runs(event, data):
        if event == "advance" and not seen:
            seen.append(sorted(p.name for p in tmp_path.iterdir()))
            export_annotations(_client([_classification(2, [_obs(20)])]), target, project=1)  # runs inside the first

    export_annotations(_client([_classification(1, [_obs(10)])]), target, project=1,
                       progress_callback=first_while_second_runs)

    assert len(seen[0]) == 1 and seen[0][0].endswith(".part")
    assert [r["classification"] for r in _read(target)] == [1] and [p.name for p in tmp_path.iterdir()] == ["a.jsonl"]


def test_a_destination_with_the_longest_name_still_exports(tmp_path):
    name = "n" * (255 - len(".jsonl")) + ".jsonl"  # as long as a name can be
    export_annotations(_client([_classification(1, [_obs(10)])]), tmp_path / name, project=1)
    assert [p.name for p in tmp_path.iterdir()] == [name]


def test_a_staging_file_that_the_export_did_not_create_is_not_removed(tmp_path, monkeypatch):
    import uuid as uuid_module

    fixed = uuid_module.UUID(int=7)
    monkeypatch.setattr("trapper_client.annotation_export.uuid.uuid4", lambda: fixed)
    other = tmp_path / f".{fixed.hex}.part"
    other.write_text("the staging file of another export")
    events = []

    with pytest.raises(FileExistsError):
        export_annotations(_client([_classification(1, [_obs(10)])]), tmp_path / "a.jsonl", project=1,
                           progress_callback=lambda e, d: events.append(e))

    assert other.read_text() == "the staging file of another export"
    assert events == ["start", "finish"]  # the failure is still told


def test_replacing_a_private_file_keeps_it_private(tmp_path):
    import os

    target = tmp_path / "a.jsonl"
    target.write_text("old\n")
    target.chmod(0o600)

    export_annotations(_client([_classification(1, [_obs(10)])]), target, project=1)

    assert os.stat(target).st_mode & 0o777 == 0o600 and _read(target)[0]["classification"] == 1


def test_the_staging_file_is_created_with_the_mode_of_the_destination_not_widened_later(tmp_path, monkeypatch):
    import os

    modes = []
    real_open = os.open

    def spy(path, flags, mode=0o777, *args, **kwargs):
        if str(path).endswith(".part"):
            modes.append(mode)
        return real_open(path, flags, mode, *args, **kwargs)

    monkeypatch.setattr("trapper_client.annotation_export.os.open", spy)
    private = tmp_path / "private.jsonl"
    private.write_text("old\n")
    private.chmod(0o600)

    export_annotations(_client([_classification(1, [_obs(10)])]), private, project=1)
    export_annotations(_client([_classification(1, [_obs(10)])]), tmp_path / "new.jsonl", project=1)

    assert modes == [0o600, 0o666]        # an existing private file's mode from the first byte; a new file's usual one


def test_a_destination_that_goes_away_during_the_export_does_not_widen_the_mode_of_the_file(tmp_path, monkeypatch):
    import os
    from pathlib import Path

    target = tmp_path / "private.jsonl"
    target.write_text("old\n")
    target.chmod(0o600)

    def vanishing(items):
        for item in items:
            yield item
            target.unlink(missing_ok=True)          # the owner removes it while the export runs

    client = _client([_classification(1, [_obs(10)]), _classification(2, [_obs(11)])])
    original = client.classification_results.where
    client.classification_results.where = lambda **kw: vanishing(original(**kw))
    monkeypatch.setattr(Path, "exists", lambda self: True)      # an existence check that was true a moment before

    export_annotations(client, target, project=1)

    assert os.stat(target).st_mode & 0o777 == 0o600       # the mode of the staging file, which came from the private one


def test_a_destination_that_is_a_link_is_written_through_and_stays_a_link(tmp_path):
    import os

    real_dir = tmp_path / "private"
    real_dir.mkdir()
    real = real_dir / "annotations.jsonl"
    real.write_text("old\n")
    real.chmod(0o600)
    link = tmp_path / "latest.jsonl"
    link.symlink_to(real)

    result = export_annotations(_client([_classification(1, [_obs(10)])]), link, project=1)

    assert link.is_symlink() and os.readlink(link) == str(real)        # the link is still a link
    assert result.path == link and _read(real)[0]["classification"] == 1
    assert os.stat(real).st_mode & 0o777 == 0o600
    assert sorted(p.name for p in tmp_path.iterdir()) == ["latest.jsonl", "private"]      # nothing was left beside the link
    assert sorted(p.name for p in real_dir.iterdir()) == ["annotations.jsonl"]


def test_a_link_to_a_file_that_is_not_there_creates_it_where_it_points(tmp_path):
    real = tmp_path / "out" / "annotations.csv"
    real.parent.mkdir()
    link = tmp_path / "latest.csv"
    link.symlink_to(real)

    export_annotations(_client([_classification(1, [_obs(10)])]), link, project=1)

    assert link.is_symlink() and real.is_file() and real.read_text().startswith("classification")
