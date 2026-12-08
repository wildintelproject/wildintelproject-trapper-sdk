"""``first()``, ``exists()`` and ``sole()``, built on ``where()``."""
from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.components.locations import LocationsComponent


def _component(*rows):
    component = LocationsComponent(MagicMock())
    component.where = MagicMock(return_value=iter(rows))
    return component


def test_gives_the_first_item_asking_for_one_row():
    component = _component("a", "b")
    assert component.first(research_project=1) == "a"
    assert component.where.call_args.kwargs["page_size"] == 1
    assert component.where.call_args.kwargs["research_project"] == 1


def test_a_client_side_condition_reads_normal_pages():
    component = _component("a")
    component.first(filter_fn=bool)
    assert component.where.call_args.kwargs["page_size"] == 50


def test_nothing_found_raises_by_default():
    with pytest.raises(err.NotFoundError, match="don-99"):
        _component().first(search="don-99")


def test_nothing_found_gives_none_when_asked():
    assert _component().first(raise_if_missing=False) is None


def test_the_flag_does_not_hide_other_errors():
    component = _component()
    component.where.side_effect = err.ForbiddenError("no")
    with pytest.raises(err.ForbiddenError):
        component.first(raise_if_missing=False)


def test_exists_says_whether_there_is_an_item():
    assert _component("a").exists(research_project=1) is True
    assert _component().exists() is False


def test_exists_validates_only_what_a_condition_reads():
    component = _component("a")
    component.exists()
    assert component.where.call_args.kwargs["validate"] is False
    component = _component("a")
    component.exists(filter_fn=bool)
    assert component.where.call_args.kwargs["validate"] is True


def test_exists_does_not_answer_false_to_an_error():
    component = _component()
    component.where.side_effect = err.ForbiddenError("no")
    with pytest.raises(err.ForbiddenError):
        component.exists()


def test_sole_gives_the_only_item_asking_for_two_rows():
    component = _component("a")
    assert component.sole(research_project=1) == "a"
    assert component.where.call_args.kwargs["page_size"] == 2


def test_sole_requires_that_there_is_one():
    with pytest.raises(err.NotFoundError):
        _component().sole()


def test_sole_requires_that_there_is_only_one():
    with pytest.raises(err.MultipleResultsError, match="don"):
        _component("a", "b").sole(search="don")


def test_sole_stops_reading_at_the_second_item():
    rows = iter(["a", "b", "c"])
    component = _component()
    component.where.return_value = rows
    with pytest.raises(err.MultipleResultsError):
        component.sole()
    assert next(rows) == "c"
