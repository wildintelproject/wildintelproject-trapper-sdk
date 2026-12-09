"""``True`` is not a primary key (#227)."""
import pytest
from pydantic import ValidationError

from trapper_client.schemas import ClassificationProjectCreate, ClassificationProjectMember, User


@pytest.mark.parametrize("value", [True, False])
def test_booleans_are_refused(value):
    with pytest.raises(ValidationError, match="True or False"):
        ClassificationProjectCreate(name="n", research_project=value, classificator=1)
    with pytest.raises(ValidationError, match="True or False"):
        ClassificationProjectCreate(name="n", research_project=1, classificator=value)
    with pytest.raises(ValidationError, match="True or False"):
        ClassificationProjectMember(user=value, role="Admin")


def test_numbers_and_objects_still_work():
    made = ClassificationProjectCreate(name="n", research_project=3, classificator="2")
    assert (made.research_project, made.classificator) == (3, 2)
    assert ClassificationProjectMember(user=User.model_construct(pk=5), role="Admin").user == 5
