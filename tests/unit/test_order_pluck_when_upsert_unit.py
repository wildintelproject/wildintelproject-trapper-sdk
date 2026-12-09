"""``order_by()``, ``latest()``, ``oldest()``, ``pluck()``, ``when()`` and the ``..._or_create()`` methods."""
import warnings
from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.api_query import LazyRows
from trapper_client.components._geomap_writes import slugify
from trapper_client.components.deployments import DeploymentsComponent
from trapper_client.components.locations import LocationsComponent


def _client(flavor="ninja", rows=()):
    client = MagicMock()
    client.api_flavor = flavor
    client.server_version = "v1" if flavor == "legacy" else "v2"
    client.get.return_value = {"results": list(rows), "pagination": {"page": 1, "pages": 1, "count": len(rows)}}
    return client


def test_order_by_uses_the_names_of_the_new_api():
    query = DeploymentsComponent(_client()).where(research_project=1)
    ordered = query.order_by("date_created", desc=True)
    assert (ordered.query["sort_by"], ordered.query["reverse"]) == ("created_at", True)
    assert ordered.query["research_project"] == 1
    assert query.query["sort_by"] == "id"


def test_a_second_order_replaces_the_first_and_where_keeps_it():
    query = DeploymentsComponent(_client()).where().latest("start_date").oldest("end_date")
    assert query.query == {"sort_by": "end_date"}
    assert query.where(location=3).query == {"sort_by": "end_date", "location": 3}


def test_ordering_on_v1_is_sent_without_a_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        query = LocationsComponent(_client("legacy")).latest(research_project=1)
    assert query.query == {"research_project": 1, "sort_by": "pk", "reverse": True}


@pytest.mark.parametrize("given, sent", [("date_created", "created_at"), ("-date_created", "-created_at"),
                                         ("pk", "id"), ("start_date", "start_date")])
def test_sort_by_given_by_hand_is_translated_too(given, sent):
    assert DeploymentsComponent(_client()).where(sort_by=given).query["sort_by"] == sent
    assert DeploymentsComponent(_client("legacy")).where(sort_by=given).query["sort_by"] == given


def test_latest_without_a_field_goes_by_pk():
    assert LocationsComponent(_client()).latest().query == {"sort_by": "id", "reverse": True}
    assert LocationsComponent(_client("legacy")).oldest().query == {"sort_by": "pk"}


def test_a_query_over_a_file_cannot_be_ordered():
    with pytest.raises(TypeError, match="sorted"):
        LazyRows(lambda: [1]).latest()


def test_pluck():
    component = LocationsComponent(_client(rows=[{"pk": 1}, {"pk": 2}]))
    assert component.where(validate=False).pluck("pk") == [1, 2]
    with pytest.raises(AttributeError):
        component.where(validate=False).pluck("nothing")
    assert LazyRows(lambda: [{"a": 1}]).pluck("a") == [1]


def test_when():
    query = LocationsComponent(_client()).where()
    assert query.when(False, lambda q: q.where(search="a")) is query
    assert query.when(True, lambda q: q.where(search="a")).query["search"] == "a"
    assert query.when(False, lambda q: q, lambda q: q.where(search="b")).query["search"] == "b"
    with pytest.raises(TypeError):
        query.when(True, lambda q: None)


@pytest.mark.parametrize("given, stored", [("Don 07", "don-07"), (" Ñú Máx_1.A  b ", "nu-max_1a-b")])
def test_identifiers_are_compared_as_trapper_stores_them(given, stored):
    assert slugify(given) == stored


def _upsert_component(*rows):
    component = LocationsComponent(_client(rows=rows))
    component.create = MagicMock(return_value="created")
    component._update = MagicMock(return_value="updated")
    return component


def _found(component):
    """Make the search of the component give one row with a pk."""
    rows = MagicMock()
    rows.sole.return_value = MagicMock(pk=4)
    component.where = MagicMock(return_value=rows)
    return component


def test_first_or_create_gives_the_existing_one_untouched():
    component = _found(_upsert_component())
    item, created = component.first_or_create("Don 07", 1, name="x")
    assert (item.pk, created) == (4, False)
    component.create.assert_not_called()
    component._update.assert_not_called()
    assert component.where.call_args.kwargs["location_id"] == "don-07"


def test_update_or_create_writes_the_fields_to_the_existing_one():
    component = _found(_upsert_component())
    assert component.update_or_create("Don 07", 1, name="x") == ("updated", False)
    component._update.assert_called_once_with(4, {"name": "x"}, True)


def test_creates_when_there_is_none():
    component = _upsert_component()
    assert component.update_or_create("don-07", 1, longitude=1, latitude=2, name="x") == ("created", True)
    component.create.assert_called_once_with("don-07", 1, 2, 1, validate=True, name="x")


def test_what_is_needed_to_create_is_asked_for():
    with pytest.raises(ValueError, match="longitude and latitude"):
        _upsert_component().first_or_create("don-07", 1)


def test_a_creation_refused_for_another_reason_is_raised():
    component = _upsert_component()
    component.create.side_effect = err.BadRequestError("bad coordinates")
    with pytest.raises(err.BadRequestError):
        component.first_or_create("don-07", 1, longitude=999, latitude=0)


@pytest.mark.parametrize("method", ["first_or_create", "update_or_create"])
def test_v1_cannot_create(method):
    with pytest.raises(err.UnsupportedVersionError):
        getattr(LocationsComponent(_client("legacy")), method)("a", 1)
    with pytest.raises(err.UnsupportedVersionError):
        getattr(DeploymentsComponent(_client("legacy")), method)("a", 1, 2)


def test_a_deployment_is_told_apart_by_its_location_too():
    with pytest.raises(ValueError, match="location"):
        DeploymentsComponent(_client()).first_or_create("a", 1, None)
