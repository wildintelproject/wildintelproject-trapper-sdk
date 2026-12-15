"""The local check of a CSV of locations or deployments. No server needed."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from trapper_client.components.deployments import DeploymentsComponent
from trapper_client.components.locations import LocationsComponent
from trapper_client.validation import slugify, validate_deployments_csv, validate_locations_csv


def _csv(tmp_path, text, name="t.csv"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _codes(report, severity=None):
    return [(i.row, i.code) for i in report.issues if severity in (None, i.severity)]


class TestLocations:
    def test_a_good_table_is_ok(self, tmp_path):
        report = validate_locations_csv(_csv(tmp_path, "locationID,longitude,latitude\na,-6.4,37.1\nb,2,41\n"))

        assert report.ok and bool(report) and not report.issues and report.rows == 2

    def test_a_missing_column_stops_the_rest(self, tmp_path):
        report = validate_locations_csv(_csv(tmp_path, "locationID,longitude\na,1\n"))

        assert _codes(report) == [(None, "missing_column")] and report.errors[0].column == "latitude"

    def test_coordinates_out_of_range_or_not_numbers(self, tmp_path):
        report = validate_locations_csv(_csv(
            tmp_path, "locationID,longitude,latitude\na,181,10\nb,10,-91\nc,x,10\nd,nan,10\ne,180,-90\n"))

        assert _codes(report, "error") == [(2, "out_of_range"), (3, "out_of_range"), (4, "not_a_number"), (5, "not_a_number")]

    def test_empty_values_and_a_repeated_identifier_in_its_stored_form(self, tmp_path):
        report = validate_locations_csv(_csv(
            tmp_path, "locationID,longitude,latitude\nDon 01,1,1\ndon-01,2,2\n,3,3\nz,,4\n"))

        assert _codes(report) == [(3, "duplicate"), (4, "empty"), (5, "empty")]
        assert "row 2" in report.errors[0].message

    def test_a_place_at_zero_zero_is_a_warning_only(self, tmp_path):
        report = validate_locations_csv(_csv(tmp_path, "locationID,longitude,latitude\na,0,0\n"))

        assert report.ok and _codes(report) == [(2, "null_island")]

    @pytest.mark.parametrize("value,bad", [("10", False), ("", False), ("0", True), ("1.5", True), ("x", True)])
    def test_the_uncertainty_is_a_whole_number_of_one_or_more(self, tmp_path, value, bad):
        report = validate_locations_csv(_csv(tmp_path, f"locationID,longitude,latitude,coordinateUncertainty\na,1,1,{value}\n"))

        assert (not report.ok) is bad

    def test_a_missing_file_and_a_binary_file_are_errors_not_exceptions(self, tmp_path):
        assert _codes(validate_locations_csv(tmp_path / "nope.csv")) == [(None, "no_file")]
        binary = tmp_path / "b.csv"
        binary.write_bytes(b"\xff\xfe\x00\x81")
        assert _codes(validate_locations_csv(binary)) == [(None, "unreadable")]

    def test_a_bom_and_spaces_in_the_header_are_fine(self, tmp_path):
        path = tmp_path / "b.csv"
        path.write_bytes("﻿locationID , longitude,latitude\na,1,1\n".encode("utf-8"))

        assert validate_locations_csv(path).ok

    def test_str_and_raise_if_invalid(self, tmp_path):
        report = validate_locations_csv(_csv(tmp_path, "locationID,longitude,latitude\na,500,1\n"))

        assert str(report).startswith("1 error and 0 warnings in 1 row") and "row 2" in str(report)
        with pytest.raises(ValueError, match="1 error.*nothing was sent"):
            report.raise_if_invalid()


DEP = "deploymentID,locationID,deploymentStart,deploymentEnd\n"


class TestDeployments:
    def test_a_good_table_is_ok(self, tmp_path):
        report = validate_deployments_csv(_csv(tmp_path, DEP + "a,L1,2026-01-01T00:00:00,2026-02-01T00:00:00\nb,L1,2026-02-01,\n"))

        assert report.ok and not report.issues

    def test_required_columns_follow_the_options(self, tmp_path):
        table = _csv(tmp_path, DEP + "a,L1,2026-01-01,\n")

        assert validate_deployments_csv(table).ok
        assert {i.column for i in validate_deployments_csv(table, create_locations=True).errors} == {"longitude", "latitude"}
        assert [i.column for i in validate_deployments_csv(table, update=True).errors] == ["_id"]

    def test_dates_that_cannot_be_read_and_an_end_before_the_start(self, tmp_path):
        report = validate_deployments_csv(_csv(
            tmp_path, DEP + "a,L1,nope,\nb,L2,2026-03-01,2026-01-01\nc,L3,2026-03-01,2026-03-01\nd,L4,2026-01-01,mañana\ne,L5,,\n"))

        assert _codes(report, "error") == [(2, "invalid_date"), (3, "end_before_start"), (4, "end_before_start"),
                                           (5, "invalid_date"), (6, "empty")]

    def test_overlaps_at_the_same_location_are_warnings(self, tmp_path):
        report = validate_deployments_csv(_csv(tmp_path, DEP + (
            "a,L1,2026-01-01,2026-02-01\nb,L1,2026-01-15,2026-03-01\nc,L2,2026-01-01,2026-02-01\n"
            "d,L2,2026-02-01,2026-03-01\ne,L3,2026-01-01,\nf,L3,2030-01-01,\n")))

        assert report.ok
        assert _codes(report) == [(3, "overlap"), (7, "overlap")]
        assert "no end" in report.warnings[1].message

    def test_a_long_deployment_overlaps_every_later_one_it_covers(self, tmp_path):
        report = validate_deployments_csv(_csv(tmp_path, DEP + (
            "a,L1,2026-01-01,2026-01-10\nb,L1,2026-01-02,2026-01-03\nc,L1,2026-01-04,2026-01-05\n"
            "d,L1,2026-01-11,2026-01-12\n")))

        assert _codes(report) == [(3, "overlap"), (4, "overlap")]
        assert [i.message.split("row ")[1].split(" ")[0] for i in report.warnings] == ["2", "2"]  # c with a, not with b

    def test_a_deployment_overlapping_several_names_them_all(self, tmp_path):
        report = validate_deployments_csv(_csv(tmp_path, DEP + (
            "a,L1,2026-01-01,2026-01-10\nb,L1,2026-01-02,2026-01-09\nc,L1,2026-01-04,2026-01-05\n")))

        assert _codes(report) == [(3, "overlap"), (4, "overlap")]
        assert "rows 2, 3" in report.warnings[1].message

    def test_a_deployment_without_end_overlaps_all_the_later_ones(self, tmp_path):
        report = validate_deployments_csv(_csv(tmp_path, DEP + (
            "a,L1,2026-01-01,\nb,L1,2026-01-02,2026-01-03\nc,L1,2026-01-04,2026-01-05\n")))

        assert _codes(report) == [(3, "overlap"), (4, "overlap")]
        assert all("no end" in w.message and "row 2 " in w.message for w in report.warnings)

    def test_overlaps_compare_locations_by_their_stored_form_and_ignore_the_row_order(self, tmp_path):
        report = validate_deployments_csv(_csv(tmp_path, DEP + (
            "b,Don 01,2026-01-15,2026-03-01\na,don-01,2026-01-01,2026-02-01\n")))

        assert _codes(report) == [(2, "overlap")]

    def test_a_repeated_deployment_id(self, tmp_path):
        report = validate_deployments_csv(_csv(tmp_path, DEP + "a-1,L1,2026-01-01,\nA 1,L2,2026-01-01,\n"))

        assert _codes(report) == [(3, "duplicate")]

    def test_locations_that_are_not_in_the_project(self, tmp_path):
        table = _csv(tmp_path, DEP + "a,L1,2026-01-01,\nb,Other,2026-01-01,\n")

        assert _codes(validate_deployments_csv(table, locations=["l1"])) == [(3, "unknown_location")]
        assert validate_deployments_csv(table, locations=["l1"], create_locations=True).errors[0].code == "missing_column"
        assert validate_deployments_csv(table).ok  # without the list it is not checked

    def test_update_needs_a_numeric_id(self, tmp_path):
        report = validate_deployments_csv(_csv(tmp_path, "_id,deploymentID,locationID,deploymentStart\n5,a,L1,2026-01-01\nx,b,L2,2026-01-01\n"), update=True)

        assert _codes(report) == [(3, "invalid_value")]

    def test_dates_with_and_without_a_zone_compare(self, tmp_path):
        report = validate_deployments_csv(_csv(tmp_path, DEP + "a,L1,2026-01-01T00:00:00+01:00,2026-01-02\nb,L1,2026-01-03,\n"))

        assert report.ok and not report.issues


def test_slugify_is_the_one_of_the_writes():
    from trapper_client.components._geomap_writes import slugify as writes

    assert writes is slugify and slugify("Doñana 01") == "donana-01"


class TestCheckTable:
    def test_a_bad_locations_table_is_refused_before_any_request(self, tmp_path):
        comp = LocationsComponent(MagicMock(api_flavor="legacy"))
        comp._import_locations_once = MagicMock(return_value=True)
        table = _csv(tmp_path, "locationID,longitude,latitude\na,500,1\n")

        with pytest.raises(ValueError, match="nothing was sent"):
            comp.import_locations(file=table, research_project=1, timezone="UTC", check_table=True)
        comp._import_locations_once.assert_not_called()
        assert comp.import_locations(file=table, research_project=1, timezone="UTC") is True  # off by default

    def test_a_bad_deployments_table_is_refused_but_an_overlap_is_not(self, tmp_path):
        comp = DeploymentsComponent(MagicMock(api_flavor="legacy"))
        comp._import_deployments_once = MagicMock(return_value=True)
        bad = _csv(tmp_path, DEP + "a,L1,2026-03-01,2026-01-01\n", "bad.csv")
        overlap = _csv(tmp_path, DEP + "a,L1,2026-01-01,2026-02-01\nb,L1,2026-01-15,\n", "ov.csv")

        with pytest.raises(ValueError, match="end_before_start|not after"):
            comp.import_deployments(file=bad, timezone="UTC", research_project=1, check_table=True)
        comp._import_deployments_once.assert_not_called()
        assert comp.import_deployments(file=overlap, timezone="UTC", research_project=1, check_table=True) is True
