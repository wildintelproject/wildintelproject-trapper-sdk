"""Preview an import: what each row would do, from the table and what the research project has. No server needed."""
from __future__ import annotations

import httpx
import pytest

from trapper_client import ImportPreview, RowPlan, TrapperClient
from trapper_client.import_preview import preview_deployments_table, preview_locations_table


def _csv(tmp_path, text, name="t.csv"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


LOC = "locationID,longitude,latitude\n"
DEP = "deploymentID,locationID,deploymentStart,deploymentEnd\n"
MADRID = ("Europe/Madrid", False)


# ── locations ─────────────────────────────────────────────────────────────────

def test_a_location_that_exists_refuses_the_table_and_blocks_the_rest(tmp_path):
    table = _csv(tmp_path, LOC + "don-01,-6.4,37.0\nNew 02,-6.5,37.1\n")

    preview = preview_locations_table(table, existing=["Don 01", "other"])

    assert isinstance(preview, ImportPreview) and not preview and not preview.ok
    assert preview.plans == [RowPlan(2, "don-01", "refused"), RowPlan(3, "new-02", "blocked")]
    assert [i.code for i in preview.report.errors] == ["already_exists"] and preview.report.errors[0].row == 2
    # Trapper imports the table in one transaction: with one error nothing is created
    assert preview.to_create == [] and [p.key for p in preview.refused] == ["don-01"]
    assert [p.key for p in preview.blocked] == ["new-02"]
    assert "import nothing" in str(preview) and "1 row with errors, 1 others blocked" in str(preview)


def test_a_table_of_new_locations_is_ok(tmp_path):
    preview = preview_locations_table(_csv(tmp_path, LOC + "a,-6.4,37.0\nb,-6.5,37.1\n"), existing=["c"])

    assert preview.ok and bool(preview) and len(preview.to_create) == 2 and not preview.refused
    assert str(preview) == "2 locations: 2 to create"


def test_the_local_findings_make_a_row_refused_too(tmp_path):
    preview = preview_locations_table(_csv(tmp_path, LOC + "a,400,37.0\nb,-6.5,37.1\n"), existing=[])

    assert [p.action for p in preview.plans] == ["refused", "blocked"] and preview.report.errors[0].code == "out_of_range"


def test_a_table_without_its_columns_has_no_plans(tmp_path):
    preview = preview_locations_table(_csv(tmp_path, "name\nx\n"), existing=[])

    assert not preview.ok and preview.plans == [] and preview.report.errors[0].code == "missing_column"
    assert not preview_locations_table(tmp_path / "missing.csv", existing=[]).ok


def test_the_issues_come_in_the_order_of_the_rows(tmp_path):
    preview = preview_locations_table(_csv(tmp_path, LOC + "a,-6,37\na,-6,37\nb,-6,37\n"), existing=["b", "a"])

    rows = [i.row for i in preview.report.issues]
    assert rows == sorted(rows)


# ── deployments ───────────────────────────────────────────────────────────────

EXISTING_DEPS = {10: "don01-2024a", 11: "don01-2024b"}
EXISTING_LOCS = {"don-01": MADRID, "don-02": MADRID}


def _deployments(tmp_path, body, **kwargs):
    kwargs.setdefault("timezone", "Europe/Madrid")
    return preview_deployments_table(_csv(tmp_path, body), deployments=EXISTING_DEPS, locations=EXISTING_LOCS, **kwargs)


def test_a_deployment_that_exists_is_refused_without_update(tmp_path):
    preview = _deployments(tmp_path, DEP + "don01-2024a,don-01,2026-01-01T00:00:00,\nnew-1,don-01,2026-02-01T00:00:00,\n")

    assert [(p.key, p.action) for p in preview.plans] == [("don01-2024a", "refused"), ("new-1", "blocked")]
    assert preview.report.errors[0].code == "already_exists" and not preview.ok


def test_with_update_each_id_must_be_a_deployment_of_the_project(tmp_path):
    preview = _deployments(tmp_path, "_id,deploymentID,locationID,deploymentStart\n"
                           "10,don01-2024a,don-01,2026-01-01T00:00:00\n999,x,don-01,2026-01-01T00:00:00\n", update=True)

    assert [p.action for p in preview.plans] == ["blocked", "refused"]
    assert preview.report.errors[0].code == "unknown_id" and preview.report.errors[0].row == 3
    assert preview.to_update == [] and [p.row for p in preview.blocked] == [2]


def test_a_table_that_is_ok_says_update_for_each_row(tmp_path):
    preview = _deployments(tmp_path, "_id,deploymentID,locationID,deploymentStart\n"
                           "10,don01-2024a,don-01,2026-01-01T00:00:00\n11,don01-2024b,don-02,2026-01-01T00:00:00\n",
                           update=True)

    assert preview.ok and [p.action for p in preview.plans] == ["update", "update"] and "2 to update" in str(preview)


def test_a_location_the_project_does_not_have_is_refused_unless_it_is_created(tmp_path):
    body = DEP + "n1,nowhere,2026-01-01T00:00:00,\n"

    assert _deployments(tmp_path, body).report.errors[0].code == "unknown_location"
    created = _deployments(tmp_path, "deploymentID,locationID,deploymentStart,longitude,latitude\n"
                           "n1,nowhere,2026-01-01T00:00:00,-6.4,37.0\n", create_locations=True)
    assert created.ok and created.plans == [RowPlan(2, "n1", "create")]


def test_with_create_locations_a_location_that_exists_is_refused(tmp_path):
    preview = _deployments(tmp_path, "deploymentID,locationID,deploymentStart,longitude,latitude\n"
                           "n1,don-01,2026-01-01T00:00:00,-6.4,37.0\n", create_locations=True)

    assert not preview.ok and preview.report.errors[0].code == "location_exists"
    assert preview.plans[0].action == "refused"


def test_the_locations_must_have_the_time_zone_and_ignore_dst_of_the_import(tmp_path):
    body = DEP + "n1,don-01,2026-01-01T00:00:00,\n"

    assert _deployments(tmp_path, body).ok
    wrong_zone = _deployments(tmp_path, body, timezone="UTC")
    assert [i.code for i in wrong_zone.report.errors] == ["timezone_mismatch"] and wrong_zone.report.errors[0].row is None
    # the error is of the whole table: no row has one of its own, and none would be imported
    assert [p.action for p in wrong_zone.plans] == ["blocked"] and wrong_zone.to_create == []
    assert [i.code for i in _deployments(tmp_path, body, ignore_dst=True).report.errors] == ["ignore_dst_mismatch"]

    mixed = preview_deployments_table(_csv(tmp_path, DEP + "a,don-01,2026-01-01T00:00:00,\nb,don-02,2026-01-01T00:00:00,\n"),
                                      deployments={}, locations={"don-01": MADRID, "don-02": ("UTC", False)},
                                      timezone="Europe/Madrid")
    assert [i.code for i in mixed.report.errors] == ["timezone_mismatch"]


def test_a_server_that_does_not_tell_the_time_zone_is_not_checked(tmp_path):
    preview = preview_deployments_table(_csv(tmp_path, DEP + "a,don-01,2026-01-01T00:00:00,\n"), deployments={},
                                        locations={"don-01": (None, None)}, timezone="Asia/Tokyo")

    assert preview.ok


def test_the_overlaps_of_the_local_check_are_warnings_that_keep_the_preview_ok(tmp_path):
    preview = _deployments(tmp_path, DEP + "a,don-01,2026-01-01T00:00:00,2026-03-01T00:00:00\n"
                           "b,don-01,2026-02-01T00:00:00,\n")

    assert preview.ok and [i.code for i in preview.report.warnings] == ["overlap"] and len(preview.to_create) == 2


def test_the_preview_becomes_plain_data(tmp_path):
    data = preview_locations_table(_csv(tmp_path, LOC + "don-01,-6,37\n"), existing=["don-01"]).to_dict()

    assert data["kind"] == "locations" and data["ok"] is False
    assert data["plans"] == [{"row": 2, "key": "don-01", "action": "refused"}]
    assert data["issues"][0]["code"] == "already_exists"
    preview = preview_locations_table(_csv(tmp_path, LOC + "don-01,-6,37\n", "b.csv"), existing=["don-01"])
    with pytest.raises(ValueError, match="1 error"):
        preview.raise_if_refused()


# ── the components read the project's rows and send nothing ───────────────────

def _client(routes):
    sent = []

    def handler(request):
        sent.append((request.method, request.url.path, dict(request.url.params)))
        return routes.get(request.url.path) or httpx.Response(404, json={"status": 404, "code": "not_found"})

    client = TrapperClient(base_url="https://trapper.test", access_token="SECRET", trapper_version="v2")
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, sent


def _page(rows):
    return httpx.Response(200, json={"results": rows, "pagination": {"page": 1, "pages": 1, "page_size": 500, "count": len(rows)}})


LOCATION_ROWS = [{"id": 1, "location_id": "don-01", "timezone": "Europe/Madrid", "ignore_dst": False, "research_project": 7}]
DEPLOYMENT_ROWS = [{"id": 10, "deployment_id": "don01-2024a", "location_id": "don-01", "research_project": 7}]


def test_locations_preview_import_reads_the_project_and_sends_nothing_else(tmp_path):
    client, sent = _client({"/api/v2/locations/": _page(LOCATION_ROWS)})

    preview = client.locations.preview_import(_csv(tmp_path, LOC + "don-01,-6,37\nnew,-6,37\n"), research_project=7)

    assert [p.action for p in preview.plans] == ["refused", "blocked"]
    assert {m for m, _, _ in sent} == {"GET"} and sent[0][2]["research_project"] == "7"


def test_deployments_preview_import_reads_deployments_and_locations(tmp_path):
    client, sent = _client({"/api/v2/deployments/": _page(DEPLOYMENT_ROWS), "/api/v2/locations/": _page(LOCATION_ROWS)})

    preview = client.deployments.preview_import(
        _csv(tmp_path, DEP + "don01-2024a,don-01,2026-01-01T00:00:00,\nnew,don-01,2026-06-01T00:00:00,\n"),
        "Europe/Madrid", research_project=7)

    assert [p.action for p in preview.plans] == ["refused", "blocked"]
    assert {m for m, _, _ in sent} == {"GET"}
    assert {path for _, path, _ in sent} == {"/api/v2/deployments/", "/api/v2/locations/"}
    assert all(q["research_project"] == "7" for _, _, q in sent)


@pytest.mark.parametrize("project", ["acronym", None, 1.5])
def test_the_research_project_must_be_a_primary_key(tmp_path, project):
    client, sent = _client({})

    with pytest.raises(TypeError):
        client.locations.preview_import(_csv(tmp_path, LOC + "a,-6,37\n"), research_project=project)
    with pytest.raises(TypeError):
        client.deployments.preview_import(_csv(tmp_path, DEP + "a,b,2026-01-01\n"), "UTC", research_project=project)
    assert sent == []


# ── review fixes ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("pk", ["²", "①", "１０", "١٠", "1.5", "-3", ""])
def test_an_id_that_is_not_ascii_digits_is_an_error_not_a_crash(tmp_path, pk):
    preview = _deployments(tmp_path, f"_id,deploymentID,locationID,deploymentStart\n{pk},x,don-01,2026-01-01T00:00:00\n",
                           update=True)

    assert not preview.ok and [i.code for i in preview.report.errors] == ["invalid_value"]
    assert preview.plans[0].action == "refused"


def test_a_table_wide_error_does_not_say_that_rows_with_errors_block_the_others(tmp_path):
    preview = _deployments(tmp_path, DEP + "n1,don-01,2026-01-01T00:00:00,\n", timezone="UTC")

    text = str(preview)
    assert text.startswith("1 deployment: Trapper would refuse the table and import nothing")
    assert "the error is of the table as a whole" in text and "0 rows" not in text


def test_the_summary_counts_in_the_singular_and_names_only_what_is_there(tmp_path):
    one = preview_locations_table(_csv(tmp_path, LOC + "a,-6,37\n"), existing=[])
    assert str(one) == "1 location: 1 to create"
    update = _deployments(tmp_path, "_id,deploymentID,locationID,deploymentStart\n"
                          "10,don01-2024a,don-01,2026-01-01T00:00:00\n11,don01-2024b,don-02,2026-01-01T00:00:00\n",
                          update=True)
    assert str(update) == "2 deployments: 2 to update"
    refused = preview_locations_table(_csv(tmp_path, LOC + "don-01,-6,37\nb,-6,37\n", "r.csv"), existing=["don-01"])
    assert "(1 row with errors, 1 others blocked)" in str(refused)


def test_with_update_a_deployment_without_a_deployment_id_still_counts_by_its_pk(tmp_path):
    client, _ = _client({"/api/v2/deployments/": _page([{"id": 10, "deployment_id": None, "research_project": 7}]),
                         "/api/v2/locations/": _page(LOCATION_ROWS)})

    preview = client.deployments.preview_import(
        _csv(tmp_path, "_id,deploymentID,locationID,deploymentStart\n10,x,don-01,2026-01-01T00:00:00\n"),
        "Europe/Madrid", research_project=7, update=True)

    assert preview.ok and [p.action for p in preview.plans] == ["update"]
