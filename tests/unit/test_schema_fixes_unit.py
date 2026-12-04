"""How a few answers of Trapper are read into the schemas, and ``TrapperClient.where()``."""
from __future__ import annotations

from datetime import datetime

import pytest

from trapper_client import schemas
from trapper_client.trapper_client import TrapperClient

Attr = schemas.user_classifications.UserObservationAttr
DATE = "2026-01-02T10:00:00+0100"


def test_a_wrapped_count_is_the_text_of_the_number():
    assert Attr.model_validate({"observation_type": "animal", "count": {"value": 3}}).count == "3"


@pytest.mark.parametrize("species", ["None", "", None])
def test_the_confidence_of_a_missing_species_is_not_the_one_of_the_row(species):
    row = {"species": {"value": species, "confidence": 0.0}, "observation_type": {"value": "animal", "confidence": 95.0}}
    assert Attr.model_validate(row).classification_confidence == "0.95"


def test_the_confidence_of_the_species_goes_first():
    row = {"species": {"value": "Lynx", "confidence": 80.0}, "observation_type": {"value": "animal", "confidence": 95.0}}
    assert Attr.model_validate(row).classification_confidence == "0.80"


@pytest.mark.parametrize("confidence", ["", "high"])
def test_a_confidence_that_cannot_be_read_does_not_break_the_row(confidence):
    row = {"observation_type": {"value": "animal", "confidence": confidence}}
    assert Attr.model_validate(row).classification_confidence is None


def test_the_dates_are_read_as_datetimes():
    project = schemas.ResearchProject.model_validate({"pk": 1, "name": "n", "date_created": DATE, "status_date": DATE})
    resource = schemas.Resource.model_validate({"pk": 1, "date_uploaded": DATE})
    for value in (project.date_created, project.status_date, resource.date_uploaded):
        assert isinstance(value, datetime) and value.utcoffset().total_seconds() == 3600


@pytest.mark.parametrize("model, base, field", [
    (schemas.ResearchProject, {"pk": 1, "name": "n"}, "keywords"),
    (schemas.ResearchProject, {"pk": 1, "name": "n"}, "project_roles"),
    (schemas.Resource, {"pk": 1}, "tags"),
    (schemas.Location, {"pk": 1}, "managers"),
])
def test_a_null_list_is_an_empty_one(model, base, field):
    assert getattr(model.model_validate({**base, field: None}), field) == []


def test_a_null_list_under_the_name_of_the_new_api_is_empty_too():
    assert schemas.Resource.model_validate({"pk": 1, "tag_names": None}).tags == []


def test_a_null_list_of_a_model_that_is_not_a_trapper_schema():
    assert schemas.User.model_validate({"pk": 1, "username": "u", "classification_projects": None}).classification_projects == []
    assert schemas.Sequence.model_validate({"pk": 1, "sequence_uuid": "u", "created_at": DATE, "resources": None}).resources == []


def test_where_of_the_client_takes_unique_by():
    client = TrapperClient(base_url="https://trapper.test", access_token="t", trapper_version="v1")
    assert client.where("geomap/api/deployments", unique_by="pk").unique_by == "pk"
