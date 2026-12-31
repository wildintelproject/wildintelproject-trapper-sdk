"""What changed in the new API of Trapper 2.0.0a6."""
import warnings
from unittest.mock import MagicMock

import pytest

from trapper_client import err
from trapper_client.components.ai_classifications import AIClassificationsComponent
from trapper_client.components.classification_package import ClassificationPackageComponent
from trapper_client.components.resources import ResourcesComponent
from trapper_client.components.user_classifications import UserClassificationsComponent
from trapper_client.schemas import Location, Species


def _client(flavor="ninja", version="v2"):
    client = MagicMock()
    client.api_flavor = flavor
    client.server_version = version
    return client


@pytest.fixture
def client():
    return _client()


@pytest.mark.parametrize("component", [AIClassificationsComponent, UserClassificationsComponent])
def test_user_is_sent_as_owners_on_the_new_api_only(component):
    assert component(_client())._merge_query(None, {"user": 3}) == {"owners": 3}
    assert component(_client("legacy"))._merge_query(None, {"user": 3}) == {"user": 3}


@pytest.mark.parametrize("component", [AIClassificationsComponent, UserClassificationsComponent])
def test_the_removed_confidence_filter_is_warned_about(client, component):
    with pytest.warns(err.UnknownFilterWarning, match="species_confidence_min"):
        component(client)._merge_query(None, {"confidence": 0.5})


@pytest.mark.parametrize("name", ["species", "observation_type", "search"])
def test_resource_filters_on_classification_results_are_gone(client, name):
    with pytest.warns(err.UnknownFilterWarning, match=name):
        ResourcesComponent(client)._merge_query(None, {name: "x"})
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        ResourcesComponent(_client("legacy", "v1"))._merge_query(None, {name: "x"})


def test_new_resource_filters(client):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        query = ResourcesComponent(client)._merge_query(None, {"owners": "1,2", "has_original_backup": True})
    assert query == {"owners": ["1", "2"], "has_original_backup": True}


def test_update_a_resource(client):
    client.patch.return_value.json.return_value = {"id": 29, "name": "a", "has_original_backup": False}
    resource = ResourcesComponent(client).update(29, tags=["lynx"], description=None)
    assert client.patch.call_args.args[0] == "api/v2/resources/29/"
    assert client.patch.call_args.kwargs["body"] == {"tags": ["lynx"], "description": None}
    assert (resource.pk, resource.has_original_backup) == (29, False)


def test_update_needs_fields_and_the_new_api(client):
    with pytest.raises(ValueError):
        ResourcesComponent(client).update(1)
    with pytest.raises(err.UnsupportedVersionError):
        ResourcesComponent(_client("legacy", "v1")).update(1, name="x")
    client.patch.assert_not_called()


def test_location_coordinates_are_built_from_the_numbers():
    location = Location(pk=1, longitude=-6.440001, latitude=37.05)
    assert location.coordinates == "-6.44, 37.05"
    assert (location.longitude, location.latitude) == (-6.440001, 37.05)
    assert Location(pk=1, longitude=None, latitude=None).coordinates is None
    assert Location(pk=1, coordinates="1, 2").coordinates == "1, 2"


def test_species_label_is_built_when_the_server_sends_none():
    row = {"pk": 1, "taxon_id": "x", "english_name": "Iberian Lynx", "latin_name": "Lynx pardinus"}
    assert Species.model_validate(row).display_name == "Iberian Lynx (Lynx pardinus)"
    assert Species.model_validate({"pk": 1, "__str__": "kept", "taxon_id": "x"}).display_name == "kept"
    assert Species(pk=1).display_name is None
    assert Species.model_validate({"pk": 1, "taxon_id": None, "latin_name": "Lynx"}).display_name == "Lynx"


@pytest.mark.parametrize("owners, sent", [(3, [3]), ([3, 4], [3, 4]), ("3,4", ["3", "4"])])
def test_packages_of_some_owners(client, owners, sent):
    query = ClassificationPackageComponent(client).list_packages(7, owners=owners)
    assert query.query["owners"] == sent
