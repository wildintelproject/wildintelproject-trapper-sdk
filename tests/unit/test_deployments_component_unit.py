"""
Unit tests for LocationsComponent.
"""
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest

from tests.base_component_tests import ComponentUnitTestBase, paginated_response
from trapper_client import err
from trapper_client.api_query import APIQuery
from trapper_client.components.deployments import DeploymentsComponent
from trapper_client.components.resources import ResourcesComponent
from trapper_client.schemas import  Deployment, DeploymentExport

class TestDeploymentsComponent(ComponentUnitTestBase):
    component_class = DeploymentsComponent
    schema = Deployment
    export_schema = DeploymentExport
    find_pk = 1
    valid_item = {"pk": 1, "name": "Deployment A"}
    valid_export_item = {
        "_id": 1,
        "deployment_id": "dona_001",
        "latitude": 37.1,
        "longitude": -6.9,
    }


COLLECTION_ID = 5


# ── where_by_collection / where_by_collection_with_counts / export_by_collection ──────────
#
# Regresión: where_by_collection enviaba el parámetro ``colls`` a /geomap/api/deployments,
# un filtro que la API de Trapper no tiene (DeploymentFilter no declara ninguno por
# colección) — Django lo ignoraba sin error y devolvía TODOS los deployments del
# servidor, pidieras la colección que pidieras. Ahora cada deployment candidato se
# comprueba contra la API de recursos, que sí filtra por colección y deployment.

def _counts_by_deployment(counts):
    """client.get replacement answering the single-item resource requests
    with each deployment's own resource count in the collection."""
    def fake_get(endpoint, query=None):
        assert endpoint == ResourcesComponent.endpoint
        assert query["collections"] == COLLECTION_ID
        assert query["page_size"] == 1
        return {"pagination": {"count": counts.get(query["deployments"], 0)}, "results": []}
    return fake_get


class TestByCollection:

    @pytest.fixture
    def client(self):
        client = MagicMock()
        client.server_version = "v1"
        return client

    @pytest.fixture
    def component(self, client):
        component = DeploymentsComponent(client)
        component.where = MagicMock(return_value=iter([
            Deployment(pk=1, deployment_id="R0005-TATR_0001"),
            Deployment(pk=2, deployment_id="R0005-TATR_0002"),  # named like it, but no images there
            Deployment(pk=3, deployment_id="R0004-TATR_0003"),
        ]))
        return component

    def test_keeps_only_deployments_with_resources_in_the_collection(self, component, client):
        client.get.side_effect = _counts_by_deployment({1: 120, 3: 5})

        result = component.where_by_collection(COLLECTION_ID, research_project=30)

        assert [d.pk for d in result] == [1, 3]
        assert all(isinstance(d, Deployment) for d in result)

    def test_never_sends_the_unsupported_colls_param(self, component, client):
        client.get.side_effect = _counts_by_deployment({1: 1})

        component.where_by_collection(COLLECTION_ID, research_project=30)

        candidates_query = component.where.call_args
        assert "colls" not in (candidates_query.kwargs.get("query") or {})
        assert "colls" not in candidates_query.kwargs

    def test_candidates_come_from_where_with_the_given_filters(self, component, client):
        client.get.side_effect = _counts_by_deployment({})

        component.where_by_collection(COLLECTION_ID, query={"tags": 4}, page_size=25, research_project=30)

        component.where.assert_called_once_with(query={"tags": 4}, page_size=25, research_project=30)

    def test_with_counts_returns_each_deployments_resource_count(self, component, client):
        client.get.side_effect = _counts_by_deployment({1: 120, 3: 5})

        result = component.where_by_collection_with_counts(COLLECTION_ID, research_project=30, max_workers=1)

        assert [(d.pk, n) for d, n in result] == [(1, 120), (3, 5)]

    def test_no_match_is_an_empty_list(self, component, client):
        client.get.side_effect = _counts_by_deployment({})
        assert component.where_by_collection(COLLECTION_ID) == []


class TestExportByCollection:

    @pytest.fixture
    def client(self):
        client = MagicMock()
        client.server_version = "v1"
        return client

    @pytest.fixture
    def component(self, client):
        component = DeploymentsComponent(client)
        component.where = MagicMock(return_value=iter([Deployment(pk=1), Deployment(pk=2)]))
        client.get.side_effect = _counts_by_deployment({1: 10})
        client.get_all.return_value = paginated_response([
            {"_id": 1, "deploymentID": "dona_001", "latitude": 37.1, "longitude": -6.9},
            {"_id": 2, "deploymentID": "dona_002", "latitude": 37.2, "longitude": -6.8},
        ])
        return component

    def test_uses_export_endpoint_without_colls(self, component, client):
        component.export_by_collection(COLLECTION_ID, file=None, research_project=30)
        assert client.get_all.call_args[0][0] == DeploymentsComponent.export_endpoint
        assert "colls" not in client.get_all.call_args[1]["query"]
        assert client.get_all.call_args[1]["query"]["research_project"] == 30

    def test_keeps_only_the_collections_deployments(self, component):
        result = component.export_by_collection(COLLECTION_ID, file=None)
        assert [row.pk for row in result] == [1]
        assert isinstance(result[0], DeploymentExport)

    def test_writes_the_filtered_rows_to_a_file(self, component, client, tmp_path):
        client._select_file.return_value = tmp_path / "deps.csv"
        component.export_by_collection(COLLECTION_ID, file=tmp_path / "deps.csv")
        written = client._write_csv.call_args[0][0]
        assert [row["pk"] if "pk" in row else row["_id"] for row in written] == [1]


# ── import_deployments ────────────────────────────────────────────────────────

class TestImportDeployments:

    @pytest.fixture
    def client(self):
        client = MagicMock()
        client.server_version = "v1"
        return client

    @pytest.fixture
    def component(self, client):
        return DeploymentsComponent(client)

    @pytest.fixture
    def csv_file(self, tmp_path):
        path = tmp_path / "deployments.csv"
        path.write_text("deployment_id,locationID\ndep1,loc1\n", encoding="utf-8")
        return path

    def _mock_response(self, client, status_code=302, text=""):
        response = MagicMock()
        response.status_code = status_code
        response.text = text
        client.session_post_multipart.return_value = response
        return response

    def test_uses_import_endpoint(self, component, client, csv_file):
        """import_deployments() postea al endpoint geomap/deployment/import/."""
        self._mock_response(client)

        component.import_deployments(file=csv_file, timezone="Europe/Madrid", research_project=7)

        assert client.session_post_multipart.call_args[0][0] == component.import_endpoint

    def test_sends_csv_file(self, component, client, csv_file):
        """import_deployments() envía el CSV bajo la clave 'csv_file'."""
        self._mock_response(client)

        component.import_deployments(file=csv_file, timezone="Europe/Madrid", research_project=7)

        files = client.session_post_multipart.call_args.kwargs["files"]
        assert "csv_file" in files
        assert files["csv_file"][0] == csv_file.name

    def test_sends_required_timezone(self, component, client, csv_file):
        """import_deployments() siempre envía timezone (campo obligatorio en el form)."""
        self._mock_response(client)

        component.import_deployments(file=csv_file, timezone="Europe/Madrid", research_project=7)

        data = client.session_post_multipart.call_args.kwargs["data"]
        assert data["timezone"] == "Europe/Madrid"

    def test_research_project_is_required(self, component, csv_file):
        """import_deployments() exige research_project (el form del servidor lo requiere en la
        práctica, pese a declararlo required=False — ver clean_research_project())."""
        with pytest.raises(TypeError):
            component.import_deployments(file=csv_file, timezone="Europe/Madrid")

    def test_sends_research_project_and_classification_project(self, component, client, csv_file):
        """import_deployments() envía research_project (siempre) y classification_project si se indica."""
        self._mock_response(client)

        component.import_deployments(
            file=csv_file, timezone="Europe/Madrid",
            research_project=7, classification_project=3,
        )

        data = client.session_post_multipart.call_args.kwargs["data"]
        assert data["research_project"] == 7
        assert data["classification_project"] == 3

    def test_omits_classification_project_when_not_provided(self, component, client, csv_file):
        """import_deployments() no envía classification_project si no se indica (aquí sí es opcional)."""
        self._mock_response(client)

        component.import_deployments(file=csv_file, timezone="Europe/Madrid", research_project=7)

        data = client.session_post_multipart.call_args.kwargs["data"]
        assert data["research_project"] == 7
        assert "classification_project" not in data

    def test_sends_update_and_create_locations_flags(self, component, client, csv_file):
        """import_deployments() envía update/create_locations/ignore_dst como se indiquen."""
        self._mock_response(client)

        component.import_deployments(
            file=csv_file, timezone="Europe/Madrid", research_project=7,
            update=True, create_locations=True, ignore_dst=True,
        )

        data = client.session_post_multipart.call_args.kwargs["data"]
        assert data["update"] is True
        assert data["create_locations"] is True
        assert data["ignore_DST"] is True

    def test_defaults_for_flags_are_false(self, component, client, csv_file):
        """import_deployments() por defecto no activa update/create_locations/ignore_dst."""
        self._mock_response(client)

        component.import_deployments(file=csv_file, timezone="Europe/Madrid", research_project=7)

        data = client.session_post_multipart.call_args.kwargs["data"]
        assert data["update"] is False
        assert data["create_locations"] is False
        assert data["ignore_DST"] is False

    def test_returns_true_on_redirect(self, component, client, csv_file):
        """import_deployments() devuelve True cuando el servidor responde con un redirect."""
        self._mock_response(client, status_code=302)

        result = component.import_deployments(file=csv_file, timezone="Europe/Madrid", research_project=7)

        assert result is True

    def test_raises_when_not_redirect(self, component, client, csv_file):
        """import_deployments() lanza APIError si la respuesta no es un redirect."""
        self._mock_response(client, status_code=200, text="<html>errors</html>")

        with pytest.raises(err.APIError):
            component.import_deployments(file=csv_file, timezone="Europe/Madrid", research_project=7)

    def test_error_message_extracted_from_html(self, component, client, csv_file):
        """import_deployments() usa _extract_html_error_text() para el mensaje de la excepción."""
        client._extract_html_error_text.return_value = "Select a research project."
        self._mock_response(client, status_code=200, text="<html>...</html>")

        with pytest.raises(err.APIError, match="Select a research project."):
            component.import_deployments(file=csv_file, timezone="Europe/Madrid", research_project=7)

        client._extract_html_error_text.assert_called_once_with("<html>...</html>")

    def test_returns_false_when_raise_on_error_false(self, component, client, csv_file):
        """import_deployments() devuelve False si raise_on_error=False y falla."""
        self._mock_response(client, status_code=200, text="<html>errors</html>")

        result = component.import_deployments(
            file=csv_file, timezone="Europe/Madrid", research_project=7, raise_on_error=False,
        )

        assert result is False

    def test_file_is_closed_after_call(self, component, client, csv_file):
        """import_deployments() cierra el fichero abierto tras la llamada."""
        self._mock_response(client)

        component.import_deployments(file=csv_file, timezone="Europe/Madrid", research_project=7)

        files = client.session_post_multipart.call_args.kwargs["files"]
        handle = files["csv_file"][1]
        assert handle.closed is True


# ── import_deployments(split=True) ───────────────────────────────────────────

class TestImportDeploymentsSplit:

    @pytest.fixture
    def client(self):
        client = MagicMock()
        client.server_version = "v1"
        return client

    @pytest.fixture
    def component(self, client):
        return DeploymentsComponent(client)

    @pytest.fixture
    def big_csv_file(self, tmp_path):
        path = tmp_path / "deployments.csv"
        rows = ["deploymentID,locationID,deploymentStart,deploymentEnd"] + [
            f"dep{i},loc{i},2026-01-01T00:00:00,2026-02-01T00:00:00" for i in range(50)
        ]
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return path

    @pytest.fixture(autouse=True)
    def mock_sleep(self):
        """Evita dormir de verdad en cualquier test de esta clase."""
        with patch("trapper_client.components.deployments.time.sleep") as mock:
            yield mock

    def _mock_response(self, client, status_code=302, text=""):
        response = MagicMock()
        response.status_code = status_code
        response.text = text
        return response

    def test_splits_into_multiple_requests(self, component, client, big_csv_file):
        """import_deployments(split=True) hace una petición por cada chunk generado."""
        client.session_post_multipart.return_value = self._mock_response(client)

        component.import_deployments(
            file=big_csv_file, timezone="Europe/Madrid", research_project=7,
            split=True, chunk_size=50,
        )

        assert client.session_post_multipart.call_count > 1

    def test_every_request_sends_same_form_data(self, component, client, big_csv_file):
        """import_deployments(split=True) envía los mismos campos de formulario en cada chunk."""
        client.session_post_multipart.return_value = self._mock_response(client)

        component.import_deployments(
            file=big_csv_file, timezone="Europe/Madrid", research_project=7,
            split=True, chunk_size=50,
        )

        for call in client.session_post_multipart.call_args_list:
            assert call.kwargs["data"]["research_project"] == 7
            assert call.kwargs["data"]["timezone"] == "Europe/Madrid"

    def test_sleeps_between_chunks_not_after_last(self, component, client, big_csv_file, mock_sleep):
        """import_deployments(split=True) duerme delay segundos entre chunks, no tras el último."""
        client.session_post_multipart.return_value = self._mock_response(client)

        component.import_deployments(
            file=big_csv_file, timezone="Europe/Madrid", research_project=7,
            split=True, chunk_size=50, delay=3,
        )

        n_chunks = client.session_post_multipart.call_count
        assert n_chunks > 1
        assert mock_sleep.call_count == n_chunks - 1
        for call in mock_sleep.call_args_list:
            assert call.args == (3,)

    def test_default_delay_is_one_second(self, component, client, big_csv_file, mock_sleep):
        """import_deployments(split=True) usa delay=1 por defecto."""
        client.session_post_multipart.return_value = self._mock_response(client)

        component.import_deployments(
            file=big_csv_file, timezone="Europe/Madrid", research_project=7,
            split=True, chunk_size=50,
        )

        assert mock_sleep.call_count > 0
        assert all(call.args == (1,) for call in mock_sleep.call_args_list)

    def test_cleans_up_temp_chunk_files(self, component, client, big_csv_file):
        """import_deployments(split=True) borra los ficheros temporales de los chunks al terminar."""
        seen_paths = []

        def _capture(endpoint, data, files):
            seen_paths.append(Path(files["csv_file"][1].name))
            return self._mock_response(client)

        client.session_post_multipart.side_effect = _capture

        component.import_deployments(
            file=big_csv_file, timezone="Europe/Madrid", research_project=7,
            split=True, chunk_size=50,
        )

        assert seen_paths
        assert all(not p.exists() for p in seen_paths)

    def test_stops_on_first_failure_when_raise_on_error_true(self, component, client, big_csv_file):
        """import_deployments(split=True) para en el primer chunk que falla si raise_on_error=True."""
        calls = {"n": 0}

        def _side_effect(endpoint, data, files):
            calls["n"] += 1
            status = 200 if calls["n"] == 2 else 302
            return self._mock_response(client, status_code=status, text="<html>bad</html>")

        client.session_post_multipart.side_effect = _side_effect

        with pytest.raises(err.APIError):
            component.import_deployments(
                file=big_csv_file, timezone="Europe/Madrid", research_project=7,
                split=True, chunk_size=50,
            )

        assert client.session_post_multipart.call_count == 2

    def test_continues_on_failure_when_raise_on_error_false(self, component, client, big_csv_file):
        """import_deployments(split=True, raise_on_error=False) sigue con el resto de chunks."""
        from trapper_client.csv_chunking import split_csv_by_size
        expected_chunks = len(split_csv_by_size(big_csv_file, max_bytes=50))

        calls = {"n": 0}

        def _side_effect(endpoint, data, files):
            calls["n"] += 1
            status = 200 if calls["n"] == 2 else 302
            return self._mock_response(client, status_code=status, text="<html>bad</html>")

        client.session_post_multipart.side_effect = _side_effect

        result = component.import_deployments(
            file=big_csv_file, timezone="Europe/Madrid", research_project=7,
            split=True, chunk_size=50, raise_on_error=False,
        )

        assert result is False
        assert client.session_post_multipart.call_count == expected_chunks

    def test_returns_true_when_all_chunks_succeed(self, component, client, big_csv_file):
        """import_deployments(split=True) devuelve True si todos los chunks tienen éxito."""
        client.session_post_multipart.return_value = self._mock_response(client, status_code=302)

        result = component.import_deployments(
            file=big_csv_file, timezone="Europe/Madrid", research_project=7,
            split=True, chunk_size=50,
        )

        assert result is True


# ── import_deployments(retry_attempts=...) ────────────────────────────────────

class TestImportDeploymentsRetry:
    """Reintentos de la importación (``retry_attempts``).

    Por defecto solo se reintenta un fallo previo al envío (``httpx.ConnectError``, ``ConnectTimeout``,
    ``PoolTimeout``): tras un timeout de lectura el servidor puede haber procesado ya el chunk. Con
    ``retry_ambiguous=True`` se reintenta cualquier ``httpx.TransportError``. Nunca ante respuestas HTTP de
    error (son fallos de validación que un reintento no puede arreglar).
    """

    @pytest.fixture
    def client(self):
        client = MagicMock()
        client.server_version = "v1"
        return client

    @pytest.fixture
    def component(self, client):
        return DeploymentsComponent(client)

    @pytest.fixture
    def csv_file(self, tmp_path):
        path = tmp_path / "deployments.csv"
        path.write_text("deploymentID,locationID\ndep1,loc1\n", encoding="utf-8")
        return path

    def _mock_response(self, status_code=302, text=""):
        response = MagicMock()
        response.status_code = status_code
        response.text = text
        return response

    def test_retries_on_transport_error_and_succeeds(self, component, client, csv_file):
        """Ante un timeout transitorio, reintenta y tiene éxito sin propagar el error."""
        calls = {"n": 0}

        def _side_effect(endpoint, data, files):
            calls["n"] += 1
            if calls["n"] == 1:
                raise httpx.ReadTimeout("timed out", request=None)
            return self._mock_response()

        client.session_post_multipart.side_effect = _side_effect

        result = component.import_deployments(
            file=csv_file, timezone="Europe/Madrid", research_project=7,
            retry_ambiguous=True, retry_min_wait=0.01, retry_max_wait=0.02,
        )

        assert result is True
        assert client.session_post_multipart.call_count == 2

    def test_gives_up_after_exhausting_attempts(self, component, client, csv_file):
        """Si todos los intentos fallan por timeout, propaga el error de transporte."""
        client.session_post_multipart.side_effect = httpx.ReadTimeout("timed out", request=None)

        with pytest.raises(httpx.ReadTimeout):
            component.import_deployments(
                file=csv_file, timezone="Europe/Madrid", research_project=7,
                retry_attempts=3, retry_ambiguous=True, retry_min_wait=0.01, retry_max_wait=0.02,
            )

        assert client.session_post_multipart.call_count == 3

    def test_retry_attempts_one_disables_retrying(self, component, client, csv_file):
        """retry_attempts=1 hace una única llamada, sin reintentar."""
        client.session_post_multipart.side_effect = httpx.ReadTimeout("timed out", request=None)

        with pytest.raises(httpx.ReadTimeout):
            component.import_deployments(
                file=csv_file, timezone="Europe/Madrid", research_project=7,
                retry_attempts=1, retry_min_wait=0.01, retry_max_wait=0.02,
            )

        assert client.session_post_multipart.call_count == 1

    def test_does_not_retry_non_transport_errors(self, component, client, csv_file):
        """Un error que no sea de transporte (p. ej. un bug interno) no se reintenta."""
        client.session_post_multipart.side_effect = ValueError("not a transport error")

        with pytest.raises(ValueError):
            component.import_deployments(
                file=csv_file, timezone="Europe/Madrid", research_project=7,
                retry_min_wait=0.01, retry_max_wait=0.02,
            )

        assert client.session_post_multipart.call_count == 1

    def test_rewinds_file_before_each_retry_attempt(self, component, client, csv_file):
        """Cada reintento relee el fichero desde el principio, no desde donde
        se quedó la lectura parcial que provocó el timeout anterior."""
        calls = {"n": 0}
        positions = []

        def _side_effect(endpoint, data, files):
            calls["n"] += 1
            fh = files["csv_file"][1]
            positions.append(fh.tell())
            if calls["n"] == 1:
                fh.read(5)
                raise httpx.ReadTimeout("timed out", request=None)
            return self._mock_response()

        client.session_post_multipart.side_effect = _side_effect

        component.import_deployments(
            file=csv_file, timezone="Europe/Madrid", research_project=7,
            retry_ambiguous=True, retry_min_wait=0.01, retry_max_wait=0.02,
        )

        assert positions == [0, 0]