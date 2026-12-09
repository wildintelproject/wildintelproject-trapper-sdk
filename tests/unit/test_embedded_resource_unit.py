"""The three embedded resources share one definition and read the same rows (#253)."""
from datetime import datetime

import pytest

from trapper_client.schemas.ai_classifications import ResourceAI
from trapper_client.schemas.base import EmbeddedResource
from trapper_client.schemas.classifications import ClassificationResource
from trapper_client.schemas.user_classifications import ResourceUser


@pytest.mark.parametrize("model", [ClassificationResource, ResourceAI, ResourceUser])
def test_same_reading(model):
    assert issubclass(model, EmbeddedResource) and list(model.model_fields) == list(EmbeddedResource.model_fields)
    row = model.model_validate({"pk": 1, "mime_type": "image/jpeg", "date_recorded": "2024-05-01T10:00:00+00:00"})
    assert row.mime == "image/jpeg" and isinstance(row.date_recorded, datetime)
