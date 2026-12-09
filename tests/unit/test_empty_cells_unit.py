"""One validator reads the empty cells of both observation rows (#232)."""
import pytest

from trapper_client.schemas import classifications as c


@pytest.mark.parametrize("schema", [c.ClassificationResultRecordCamtrapDP, c.ClassificationResultRecordTrapper])
def test_an_empty_cell_is_none(schema):
    checked = schema.__pydantic_decorators__.field_validators["_empty"].info.fields
    assert len(checked) > 10
    row = schema.model_construct()
    for name in checked:
        schema.__pydantic_validator__.validate_assignment(row, name, "  ")
        assert getattr(row, name) is None, name
