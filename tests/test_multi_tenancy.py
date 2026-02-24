"""
Test suite: Multi-tenancy isolation for DecarbonAI.

Covers:
1. Composite key generation and collision avoidance.
2. GraphManager tenant isolation — tenant_A cannot access tenant_B's graphs.
3. GCSMCPProvider — blob listing, streaming reads, and existence checks
   (mocked via ``unittest.mock``; no real GCP credentials required).

Run:
    uv run pytest tests/test_multi_tenancy.py -v
"""
import sys
from pathlib import Path

# Add project root to sys.path so `src` is importable
sys.path.append(str(Path(__file__).resolve().parent.parent))

import io
import uuid
from typing import List
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# 1. Composite Key Tests
# ---------------------------------------------------------------------------

class TestCompositeKey:
    """Verify the composite key helper produces expected, collision-safe keys."""

    def test_format(self):
        """Key must be '{tenant}_{client}_{graph_id}'."""
        from src.core.graph_manager import make_composite_key

        key = make_composite_key("acme", "bouttemy", "abc-123")
        assert key == "acme_bouttemy_abc-123"

    def test_uniqueness_across_tenants(self):
        """Same graph_id for different tenants must produce different keys."""
        from src.core.graph_manager import make_composite_key

        graph_id = str(uuid.uuid4())
        key_a = make_composite_key("tenant_a", "client_x", graph_id)
        key_b = make_composite_key("tenant_b", "client_x", graph_id)

        assert key_a != key_b

    def test_uniqueness_across_clients(self):
        """Same graph_id, same tenant but different client → different key."""
        from src.core.graph_manager import make_composite_key

        graph_id = str(uuid.uuid4())
        key_1 = make_composite_key("acme", "client_1", graph_id)
        key_2 = make_composite_key("acme", "client_2", graph_id)

        assert key_1 != key_2

    def test_deterministic(self):
        """Same inputs must always produce the same key."""
        from src.core.graph_manager import make_composite_key

        key_1 = make_composite_key("x", "y", "z")
        key_2 = make_composite_key("x", "y", "z")
        assert key_1 == key_2


# ---------------------------------------------------------------------------
# 2. GraphManager Tenant Isolation Tests
# ---------------------------------------------------------------------------

class TestGraphManagerTenantIsolation:
    """
    Ensure that GraphManager composite keys prevent cross-tenant graph access.
    """

    @pytest.fixture(autouse=True)
    def clean_graph_manager(self):
        """Reset GraphManager singleton state before each test."""
        from src.core.graph_manager import GraphManager
        gm = GraphManager.get_instance()
        gm.clear_all()
        yield
        gm.clear_all()

    def test_tenant_a_graph_not_visible_to_tenant_b(self):
        """
        A graph created by tenant_A must be inaccessible to tenant_B using the
        same logical graph_id.
        """
        from src.core.graph_manager import GraphManager

        gm = GraphManager.get_instance()

        # tenant_A creates a graph
        graph_id = gm.create_graph(tenant_id="tenant_a", client_id="client_x")

        # tenant_B should NOT be able to see it
        assert not gm.has_graph_for_tenant("tenant_b", "client_x", graph_id)

    def test_tenant_a_graph_visible_to_tenant_a(self):
        """A tenant's own graph must be accessible via its composite key."""
        from src.core.graph_manager import GraphManager

        gm = GraphManager.get_instance()
        graph_id = gm.create_graph(tenant_id="acme", client_id="bouttemy")

        assert gm.has_graph_for_tenant("acme", "bouttemy", graph_id)

    def test_tenant_isolation_get_graph_raises_for_wrong_tenant(self):
        """
        get_graph_for_tenant must raise KeyError when the wrong tenant is used.
        """
        from src.core.graph_manager import GraphManager

        gm = GraphManager.get_instance()
        graph_id = gm.create_graph(tenant_id="correct_tenant", client_id="client")

        with pytest.raises(KeyError):
            gm.get_graph_for_tenant("wrong_tenant", "client", graph_id)

    def test_list_graphs_for_tenant_scoped(self):
        """list_graphs_for_tenant must return only graphs for that tenant."""
        from src.core.graph_manager import GraphManager

        gm = GraphManager.get_instance()

        # Create graphs for two tenants
        id_a1 = gm.create_graph(tenant_id="tenant_a", client_id="c1")
        id_a2 = gm.create_graph(tenant_id="tenant_a", client_id="c1")
        id_b1 = gm.create_graph(tenant_id="tenant_b", client_id="c1")

        graphs_a = gm.list_graphs_for_tenant("tenant_a", "c1")
        graphs_b = gm.list_graphs_for_tenant("tenant_b", "c1")

        assert id_a1 in graphs_a
        assert id_a2 in graphs_a
        assert id_b1 not in graphs_a

        assert id_b1 in graphs_b
        assert id_a1 not in graphs_b

    def test_delete_for_tenant_only_removes_own_graphs(self):
        """Deleting a tenant's graph must not affect other tenants."""
        from src.core.graph_manager import GraphManager

        gm = GraphManager.get_instance()

        id_a = gm.create_graph(tenant_id="tenant_a", client_id="c")
        id_b = gm.create_graph(tenant_id="tenant_b", client_id="c")

        # Delete tenant_a's graph
        deleted = gm.delete_graph_for_tenant("tenant_a", "c", id_a)
        assert deleted is True

        # tenant_b's graph is unaffected
        assert gm.has_graph_for_tenant("tenant_b", "c", id_b)

    def test_two_tenants_can_have_same_graph_id(self):
        """Two tenants may share a logical graph_id without collision."""
        from src.core.graph_manager import GraphManager

        gm = GraphManager.get_instance()
        shared_graph_id = "shared-graph-uuid"

        gm.create_graph(
            graph_id=shared_graph_id, tenant_id="alpha", client_id="client"
        )
        gm.create_graph(
            graph_id=shared_graph_id, tenant_id="beta", client_id="client"
        )

        graph_alpha = gm.get_graph_for_tenant("alpha", "client", shared_graph_id)
        graph_beta = gm.get_graph_for_tenant("beta", "client", shared_graph_id)

        # Both graphs exist and are distinct objects
        assert graph_alpha is not None
        assert graph_beta is not None
        assert graph_alpha is not graph_beta


# ---------------------------------------------------------------------------
# 3. GCSMCPProvider Tests (mocked Google Cloud Storage)
# ---------------------------------------------------------------------------

class TestGCSMCPProvider:
    """
    Unit tests for GCSMCPProvider using mocked google-cloud-storage clients.

    No real GCP credentials are required.
    """

    BUCKET = "test-decarbonai-bucket"

    def _make_mock_blob(
        self,
        name: str,
        size: int = 1024,
        exists: bool = True,
        content: bytes = b"mock content",
    ) -> MagicMock:
        """Helper: create a mock GCS Blob object."""
        blob = MagicMock()
        blob.name = name
        blob.size = size
        blob.exists.return_value = exists

        def download_to_file(fileobj):
            fileobj.write(content)

        blob.download_to_file.side_effect = download_to_file
        return blob

    @patch("google.cloud.storage.Client")
    def test_list_resources_returns_mcp_resources(self, mock_client_cls):
        """list_resources should return MCPResource objects for each blob."""
        from src.core.mcp import GCSMCPProvider

        # Arrange
        mock_client = mock_client_cls.return_value
        mock_blobs = [
            self._make_mock_blob("invoices/invoice_001.pdf", size=5000),
            self._make_mock_blob("invoices/ledger.csv", size=2048),
            self._make_mock_blob("invoices/", size=0),  # pseudo-directory — skip
        ]
        mock_client.list_blobs.return_value = mock_blobs

        provider = GCSMCPProvider(bucket_name=self.BUCKET)

        # Act
        resources = provider.list_resources("invoices/")

        # Assert
        assert len(resources) == 2  # directory pseudo-entry excluded
        uris = [r.uri for r in resources]
        assert f"gs://{self.BUCKET}/invoices/invoice_001.pdf" in uris
        assert f"gs://{self.BUCKET}/invoices/ledger.csv" in uris

    @patch("google.cloud.storage.Client")
    def test_list_resources_empty_prefix(self, mock_client_cls):
        """list_resources with '/' prefix should list all blobs."""
        from src.core.mcp import GCSMCPProvider

        mock_client = mock_client_cls.return_value
        mock_client.list_blobs.return_value = [
            self._make_mock_blob("file_a.csv"),
        ]

        provider = GCSMCPProvider(bucket_name=self.BUCKET)
        resources = provider.list_resources("/")

        # Verify called with empty prefix
        mock_client.list_blobs.assert_called_once_with(self.BUCKET, prefix="")
        assert len(resources) == 1

    @patch("google.cloud.storage.Client")
    def test_read_resource_returns_bytesio(self, mock_client_cls):
        """read_resource should return an io.BytesIO buffer seeked to 0."""
        from src.core.mcp import GCSMCPProvider

        expected_content = b"PDF binary content \x00\x01\x02"
        mock_client = mock_client_cls.return_value
        mock_bucket = mock_client.bucket.return_value
        blob = self._make_mock_blob(
            "tenant_a/invoice.pdf", content=expected_content
        )
        mock_bucket.blob.return_value = blob

        provider = GCSMCPProvider(bucket_name=self.BUCKET)
        uri = f"gs://{self.BUCKET}/tenant_a/invoice.pdf"
        stream = provider.read_resource(uri)

        assert isinstance(stream, io.BytesIO)
        assert stream.read() == expected_content
        assert stream.tell() == len(expected_content)  # seeked to 0 then read

    @patch("google.cloud.storage.Client")
    def test_read_resource_raises_file_not_found(self, mock_client_cls):
        """read_resource should raise FileNotFoundError for missing blobs."""
        from src.core.mcp import GCSMCPProvider

        mock_client = mock_client_cls.return_value
        mock_bucket = mock_client.bucket.return_value
        blob = self._make_mock_blob("missing.pdf", exists=False)
        mock_bucket.blob.return_value = blob

        provider = GCSMCPProvider(bucket_name=self.BUCKET)

        with pytest.raises(FileNotFoundError, match="GCS blob not found"):
            provider.read_resource(f"gs://{self.BUCKET}/missing.pdf")

    @patch("google.cloud.storage.Client")
    def test_exists_returns_true_for_present_blob(self, mock_client_cls):
        """exists() should return True when the blob is found in GCS."""
        from src.core.mcp import GCSMCPProvider

        mock_client = mock_client_cls.return_value
        mock_bucket = mock_client.bucket.return_value
        blob = self._make_mock_blob("present.csv", exists=True)
        mock_bucket.blob.return_value = blob

        provider = GCSMCPProvider(bucket_name=self.BUCKET)
        assert provider.exists(f"gs://{self.BUCKET}/present.csv") is True

    @patch("google.cloud.storage.Client")
    def test_exists_returns_false_for_missing_blob(self, mock_client_cls):
        """exists() should return False for a blob that does not exist."""
        from src.core.mcp import GCSMCPProvider

        mock_client = mock_client_cls.return_value
        mock_bucket = mock_client.bucket.return_value
        blob = self._make_mock_blob("absent.csv", exists=False)
        mock_bucket.blob.return_value = blob

        provider = GCSMCPProvider(bucket_name=self.BUCKET)
        assert provider.exists(f"gs://{self.BUCKET}/absent.csv") is False

    @patch("google.cloud.storage.Client")
    def test_blob_name_parsed_from_gs_uri(self, mock_client_cls):
        """_blob_name_from_uri should correctly strip the gs:// prefix."""
        from src.core.mcp import GCSMCPProvider

        mock_client_cls.return_value  # suppress client init

        provider = GCSMCPProvider(bucket_name=self.BUCKET)
        blob_name = provider._blob_name_from_uri(
            f"gs://{self.BUCKET}/acme/bouttemy/invoice.pdf"
        )
        assert blob_name == "acme/bouttemy/invoice.pdf"

    @patch("google.cloud.storage.Client")
    def test_blob_name_wrong_bucket_raises(self, mock_client_cls):
        """_blob_name_from_uri should raise ValueError for mismatched bucket."""
        from src.core.mcp import GCSMCPProvider

        mock_client_cls.return_value

        provider = GCSMCPProvider(bucket_name=self.BUCKET)
        with pytest.raises(ValueError, match="does not match provider bucket"):
            provider._blob_name_from_uri("gs://other-bucket/somefile.pdf")

    @patch("google.cloud.storage.Client")
    def test_default_location_is_eu(self, mock_client_cls):
        """GCSMCPProvider should default to the EU region (europe-west1)."""
        from src.core.mcp import GCSMCPProvider

        mock_client_cls.return_value
        provider = GCSMCPProvider(bucket_name=self.BUCKET)

        assert provider.location == "europe-west1"

    @patch("google.cloud.storage.Client")
    def test_custom_location_accepted(self, mock_client_cls):
        """GCSMCPProvider should respect a custom location parameter."""
        from src.core.mcp import GCSMCPProvider

        mock_client_cls.return_value
        provider = GCSMCPProvider(bucket_name=self.BUCKET, location="europe-west9")

        assert provider.location == "europe-west9"


# ---------------------------------------------------------------------------
# 4. AgentState Tenant Fields Tests
# ---------------------------------------------------------------------------

class TestAgentStateTenantFields:
    """Verify that create_initial_state populates tenant fields correctly."""

    def test_tenant_fields_present(self):
        """create_initial_state must set tenant_id and client_id."""
        from src.core.state import create_initial_state

        state = create_initial_state(
            file_uris=["data/test.csv"],
            graph_id="graph-uuid",
            tenant_id="acme",
            client_id="bouttemy",
        )

        assert state["tenant_id"] == "acme"
        assert state["client_id"] == "bouttemy"
        assert state["graph_id"] == "graph-uuid"

    def test_list_fields_initialised_empty(self):
        """All list fields must start empty to prevent cross-run contamination."""
        from src.core.state import create_initial_state

        state = create_initial_state(
            file_uris=[],
            graph_id="g",
            tenant_id="t",
            client_id="c",
        )

        for field in (
            "ledger_transactions",
            "physical_documents",
            "surfaces",
            "sales",
            "processing_errors",
            "active_node_ids",
            "gap_reports",
        ):
            assert state[field] == [], f"Field '{field}' not empty"
