"""Regressions of the pending work of issue #152. No server needed."""
from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from trapper_client.components.deployments import DeploymentsComponent
from trapper_client.components.research_project_collections import ResearchProjectsCollectionsComponent
from trapper_client.schemas import Sequence, UserClassification
from trapper_client.schemas.ai_classifications import ResourceAI
from trapper_client.schemas.classifications import ClassificationResource
from trapper_client.schemas.user_classifications import ResourceUser


@pytest.mark.parametrize("model", [ResourceUser, ResourceAI, ClassificationResource])
def test_a_resource_without_the_nullable_values_validates(model):
    row = model.model_validate({"pk": 1, "name": None, "deployment": None, "date_recorded": None})

    assert (row.name, row.deployment, row.date_recorded, row.url) == (None, None, None, None)


def test_dates_are_datetimes():
    sequence = Sequence.model_validate({"pk": 1, "sequence_uuid": "u", "created_at": "2024-03-01T10:00:00+0100"})
    row = UserClassification.model_validate({
        "pk": 1, "owner": 1, "created_at": "2024-03-01T10:00:00+01:00", "updated_at": "",
        "resource": {"pk": 2, "date_recorded": "2024-03-01T10:00:00+01:00"},
    })

    assert isinstance(sequence.created_at, datetime) and isinstance(row.created_at, datetime)
    assert isinstance(row.resource.date_recorded, datetime) and row.updated_at is None


@pytest.mark.parametrize("pending, searches", [(3, 3), (40, 1)])
def test_a_poll_of_many_deployments_is_one_export(pending, searches):
    component = DeploymentsComponent(MagicMock())
    rows = [SimpleNamespace(deployment_id=f"d{i}", habitat="x") for i in range(pending)]
    component.export = MagicMock(
        side_effect=lambda file=None, search=None: [r for r in rows if search in (None, r.deployment_id)])

    assert component.wait_for_update({f"d{i}": {"habitat": "x"} for i in range(pending)}) is True
    assert component.export.call_count == searches


def _links(flavor):
    return ResearchProjectsCollectionsComponent(MagicMock(api_flavor=flavor, server_version="v1"))


def test_filters_of_the_project_collections():
    query = _links("legacy")._merge_query(None, {"pk": [1, 2], "status": "private", "owners": [3]})

    assert query == {"pk": "1,2", "status": "Private", "owners": [3]}


def test_v1_takes_one_owner_of_the_project_collections():
    with pytest.raises(ValueError, match="one owner"):
        _links("legacy")._merge_query(None, {"owners": "1,2"})

    assert _links("ninja")._merge_query(None, {"owners": "1,2"})["owners"] == ["1", "2"]
