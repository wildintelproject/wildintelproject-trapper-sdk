"""
Unit tests for ClassificatorsComponent and Classificator schema.

All API calls are mocked — no real server needed.
"""
from __future__ import annotations



from tests.base_component_tests import ComponentUnitTestBase
from trapper_client.components.classificators import ClassificatorsComponent
from trapper_client.schemas import Classificator


# ── datos de prueba ───────────────────────────────────────────────────────────

VALID_RECORD = {
    "pk": 39,
    "name": "DeepFaune Classifier v1.3 (34 species) Doñana_wildintel@uhu.es_20260413_073059",
    "owner": "wildintel@uhu.es",
    "owner_profile": "/accounts/profile/wildintel@uhu.es/",
    "updated_date": "2026-04-13T09:30:59.058634+02:00",
    "predefined_attrs": {},
    "static_attrs_order": "is_setup",
    "custom_attrs": {},
    "dynamic_attrs_order": "observation_type,species,count",
    "description": "Auto-generated from AI Provider 'DeepFaune Classifier v1.3 (34 species) Doñana' species mapping on 2026-04-13 07:30:59",
    "update_data": "/media_classification/classificator/update/39/",
    "detail_data": "/media_classification/classificator/detail/39/",
    "delete_data": "/media_classification/classificator/delete/39/",
}

VALID_RECORD_MINIMAL = {
    "pk": 1,
    "name": "Manual Classifier",
    "owner": "admin@example.com",
    "owner_profile": "/accounts/profile/admin@example.com/",
    "updated_date": "2025-01-01T00:00:00+00:00",
    "update_data": "/media_classification/classificator/update/1/",
    "detail_data": "/media_classification/classificator/detail/1/",
    "delete_data": "/media_classification/classificator/delete/1/",
}


def test_endpoint_matches_server_route():
    """Regresión: el endpoint apuntaba a /api/classificators, sin el prefijo
    media_classification/ que registra la ruta real en el servidor Trapper
    (media_classification/urls.py), lo que provocaba un 404 siempre."""
    assert ClassificatorsComponent.endpoint == "/media_classification/api/classificators"


# ── tests heredados (get / get_all / where / find / export) ──────────────────

class TestClassificatorsComponent(ComponentUnitTestBase):
    component_class = ClassificatorsComponent
    schema = Classificator
    export_schema = Classificator
    find_pk = 39
    valid_item = VALID_RECORD
    valid_export_item = VALID_RECORD


# ── Classificator ───────────────────────────────────────────────────────

class TestClassificatorRecord:

    def test_parses_full_record(self):
        result = Classificator.model_validate(VALID_RECORD)

        assert result.pk == 39
        assert result.owner == "wildintel@uhu.es"
        assert result.static_attrs_order == "is_setup"
        assert result.dynamic_attrs_order == "observation_type,species,count"

    def test_parses_minimal_record(self):
        """El schema acepta registros sin los campos opcionales."""
        result = Classificator.model_validate(VALID_RECORD_MINIMAL)

        assert result.pk == 1
        assert result.static_attrs_order is None
        assert result.dynamic_attrs_order is None
        assert result.description is None

    def test_predefined_attrs_defaults_to_empty_dict(self):
        result = Classificator.model_validate(VALID_RECORD_MINIMAL)

        assert result.predefined_attrs == {}

    def test_custom_attrs_defaults_to_empty_dict(self):
        result = Classificator.model_validate(VALID_RECORD_MINIMAL)

        assert result.custom_attrs == {}

    def test_action_urls_are_strings(self):
        result = Classificator.model_validate(VALID_RECORD)

        assert result.update_data == "/media_classification/classificator/update/39/"
        assert result.detail_data == "/media_classification/classificator/detail/39/"
        assert result.delete_data == "/media_classification/classificator/delete/39/"

    def test_predefined_attrs_with_data(self):
        record = {**VALID_RECORD, "predefined_attrs": {"threshold": 0.5}}
        result = Classificator.model_validate(record)

        assert result.predefined_attrs == {"threshold": 0.5}

    def test_custom_attrs_with_data(self):
        record = {**VALID_RECORD, "custom_attrs": {"region": "doñana"}}
        result = Classificator.model_validate(record)

        assert result.custom_attrs == {"region": "doñana"}


class TestClassificatorNinjaShape:
    """The new API returns the species, the standard attributes and ``owner`` as a primary key."""

    ROW = {
        "pk": 1, "name": "Iberian mammals", "owner": 1, "owner_name": "sdktest", "sex": True, "age": False,
        "count": True, "is_setup": True, "observation_type": True, "created_date": "2026-12-02T21:31:17Z",
        "species": [{"pk": 15, "taxon_id": "T56G", "latin_name": "Cervus elaphus", "english_name": "Red Deer",
                     "taxon_rank": "species"}],
        "tracked_species": [], "custom_attributes": [], "group_level_annotations": False,
        "static_attrs_order": "is_setup", "updated_date": "2026-12-02T21:31:17Z",
    }

    def test_the_row_validates_with_its_species(self):
        row = Classificator.model_validate(self.ROW)
        assert row.owner == 1 and row.owner_name == "sdktest" and row.sex is True
        assert [(s.pk, s.latin_name, s.taxon_id) for s in row.species] == [(15, "Cervus elaphus", "T56G")]
        assert row.tracked_species == []

    def test_the_old_row_keeps_its_defaults(self):
        row = Classificator.model_validate({"pk": 1, "name": "N", "owner": "sdktest", "updated_date": "x"})
        assert row.owner == "sdktest" and row.species == [] and row.sex is None
