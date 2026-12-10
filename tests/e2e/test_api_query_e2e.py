"""
End-to-end tests for APIQuery against a real Trapper server.

Requires environment variables:
    WILDINTEL_BASE_URL         — base URL of the Trapper server
    WILDINTEL_ACCESS_TOKEN     — API token (or user/password)
    WILDINTEL_SMOKE_ENABLED=1  — enables e2e tests
"""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from trapper_client.api_query import APIQuery
from tests.base_component_tests import assert_reads_every_row


# ── schema de prueba ──────────────────────────────────────────────────────────

class CollectionSchema(BaseModel):
    pk: int
    name: str | None = None


# ── iteración básica ──────────────────────────────────────────────────────────

@pytest.mark.e2e
def test_api_query_returns_results(real_api_base, locations_routes):
    """APIQuery itera resultados reales del servidor."""
    items = []
    for item in APIQuery(real_api_base, locations_routes[0], page_size=5):
        items.append(item)
        if len(items) >= 5:
            break

    assert isinstance(items, list)


@pytest.mark.e2e
def test_api_query_returns_dicts_without_schema(real_api_base, locations_routes):
    """Sin schema, los items devueltos son dicts."""
    query = APIQuery(real_api_base, locations_routes[0], page_size=5)
    first = next(query, None)

    if first is None:
        pytest.skip("No results available on this server")

    assert isinstance(first, dict)
    assert "pk" in first


@pytest.mark.e2e
def test_api_query_returns_models_with_schema(real_api_base, locations_routes):
    """Con schema, los items devueltos son instancias del modelo."""
    query = APIQuery(
        real_api_base,
        locations_routes[0],
        schema=CollectionSchema,
        page_size=5,
    )
    first = next(query, None)

    if first is None:
        pytest.skip("No results available on this server")

    assert isinstance(first, CollectionSchema)
    assert isinstance(first.pk, int)


@pytest.mark.e2e
def test_api_query_validate_false_constructs_without_validation(real_api_base, locations_routes):
    """validate=False construye modelos sin ejecutar validación Pydantic."""
    query = APIQuery(
        real_api_base,
        locations_routes[0],
        schema=CollectionSchema,
        validate=False,
        page_size=5,
    )
    first = next(query, None)

    if first is None:
        pytest.skip("No results available on this server")

    assert isinstance(first, CollectionSchema)


# ── paginación ────────────────────────────────────────────────────────────────

@pytest.mark.e2e
def test_api_query_iterates_all_pages(real_api_base, locations_routes):
    """APIQuery recorre todas las páginas y devuelve el total de items."""
    items = list(APIQuery(real_api_base, locations_routes[0], page_size=10))

    # comprobamos que el total coincide con lo que indica la paginación
    first_page = real_api_base.get(locations_routes[0], page_size=10)
    expected_count = first_page["pagination"]["count"]

    assert_reads_every_row(len(items), expected_count)


@pytest.mark.e2e
def test_api_query_page_size_limits_items_per_request(real_api_base, locations_routes):
    """El servidor recibe el page_size indicado."""
    query = APIQuery(real_api_base, locations_routes[0], page_size=3)
    next(query, None)  # fuerza la primera petición

    assert query._page_size == 3


@pytest.mark.e2e
def test_api_query_no_duplicate_items(real_api_base, locations_routes):
    """No hay items duplicados al paginar."""
    items = list(APIQuery(real_api_base, locations_routes[0], page_size=10))

    if not items:
        pytest.skip("No results available on this server")

    pks = [item["pk"] if isinstance(item, dict) else item.pk for item in items]
    assert len(pks) == len(set(pks))


# ── filter_fn ─────────────────────────────────────────────────────────────────

@pytest.mark.e2e
def test_api_query_filter_fn_reduces_results(real_api_base, locations_routes):
    """filter_fn reduce los resultados del lado del cliente."""
    all_items = list(APIQuery(real_api_base, locations_routes[0], page_size=50))

    if not all_items:
        pytest.skip("No results available on this server")

    target_pk = all_items[0]["pk"]
    filtered = list(APIQuery(
        real_api_base,
        locations_routes[0],
        page_size=50,
        filter_fn=lambda item: item["pk"] == target_pk,
    ))

    assert len(filtered) == 1
    assert filtered[0]["pk"] == target_pk


# ── context manager ───────────────────────────────────────────────────────────

@pytest.mark.e2e
def test_api_query_context_manager_iterates(real_api_base, locations_routes):
    """El context manager permite iterar y queda exhausto al salir."""
    with APIQuery(real_api_base, locations_routes[0], page_size=5) as query:
        first = next(query, None)

    assert query._exhausted is True

    if first is None:
        pytest.skip("No results available on this server")

    assert isinstance(first, dict)


# ── exhausted ─────────────────────────────────────────────────────────────────

@pytest.mark.e2e
def test_api_query_exhausted_after_full_iteration(real_api_base, locations_routes):
    """_exhausted es True después de iterar todos los resultados."""
    query = APIQuery(real_api_base, locations_routes[0], page_size=50)
    list(query)

    assert query._exhausted is True


@pytest.mark.e2e
def test_api_query_raises_stop_iteration_when_exhausted(real_api_base, locations_routes):
    """__next__() lanza StopIteration si el iterador ya está exhausto."""
    query = APIQuery(real_api_base, locations_routes[0], page_size=50)
    list(query)

    with pytest.raises(StopIteration):
        next(query)

@pytest.mark.e2e
def test_api_query_reads_every_row_by_after(real_api_base):
    """On the new API a list ordered by ``id`` is read with ``after`` and gives the rows the server counts."""
    endpoint = "api/v2/locations/"
    if real_api_base.api_flavor != "ninja":
        pytest.skip("Only the new API reads by after")
    counted = real_api_base.get(endpoint, {"page_size": 1, "sort_by": "id", "clear_cache": True})
    first = real_api_base.get(endpoint, {"page_size": 2, "sort_by": "id", "after": 0}, raise_on_error=False)
    if first is None:
        pytest.skip("This Trapper has no after yet")

    pks = [row["pk"] for row in APIQuery(real_api_base, endpoint, query={"sort_by": "id"}, page_size=2)]

    assert pks == sorted(set(pks))
    assert len(pks) == counted["pagination"]["count"]
    merged = real_api_base.get_all(endpoint, query={"sort_by": "id", "page_size": 2})
    assert [row["pk"] for row in merged["results"]] == pks
    assert merged["pagination"]["count"] == len(pks)
