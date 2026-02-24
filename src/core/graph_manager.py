"""
GraphManager: Singleton pattern for managing CarbonGraph instances.

This module decouples the Knowledge Graph from the AgentState, enabling:
- JSON-serializable state (no nx.Graph objects in state)
- Thread-safe graph access across agent nodes
- Multi-tenant isolation via composite storage keys

Multi-tenancy Design
--------------------
Each ``CarbonGraph`` is stored under a *composite key*:

    ``{tenant_id}_{client_id}_{graph_id}``

This guarantees that even if two tenants happen to produce the same ``graph_id``
UUID they will never share a graph entry.  All public methods that perform
tenant-aware operations accept ``tenant_id`` and ``client_id`` explicitly —
there is no implicit global "current tenant" state.
"""
import logging
import threading
from typing import Dict, Optional, Any, List
from uuid import uuid4

from src.core.graph import CarbonGraph

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Composite key helper
# ---------------------------------------------------------------------------

def make_composite_key(tenant_id: str, client_id: str, graph_id: str) -> str:
    """
    Build the deterministic storage key used by ``GraphManager``.

    The format is::

        {tenant_id}_{client_id}_{graph_id}

    Using underscores as separators is safe because UUIDs never contain them
    and tenant/client IDs are validated to be alphanumeric slugs.

    Args:
        tenant_id: White-label partner identifier (e.g. ``"acme_corp"``).
        client_id: SME / end-client identifier (e.g. ``"bouttemy_sas"``).
        graph_id: Logical graph UUID (e.g. ``"3f2a8c1d-..."``).

    Returns:
        Composite key string, e.g.
        ``"acme_corp_bouttemy_sas_3f2a8c1d-4b5e-..."``.
    """
    return f"{tenant_id}_{client_id}_{graph_id}"


# ---------------------------------------------------------------------------
# GraphManager singleton
# ---------------------------------------------------------------------------

class GraphManager:
    """
    Thread-safe singleton managing ``CarbonGraph`` lifecycles.

    Graphs are stored under composite keys (``make_composite_key``) to enforce
    strict multi-tenant isolation.  Callers that know the full composite key
    can use the low-level ``create_graph`` / ``get_graph`` / ``has_graph`` /
    ``delete_graph`` methods directly.  Callers with tenant context should use
    the convenience methods suffixed with ``_for_tenant``.

    Usage::

        gm = GraphManager.get_instance()
        graph_id = gm.create_graph(tenant_id="acme", client_id="bouttemy")
        graph = gm.get_graph_for_tenant("acme", "bouttemy", graph_id)
        graph.add_node(...)
    """

    _instance: Optional["GraphManager"] = None
    _lock: threading.Lock = threading.Lock()

    def __new__(cls) -> "GraphManager":
        if cls._instance is None:
            with cls._lock:
                # Double-checked locking
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._graphs: Dict[str, CarbonGraph] = {}
                    cls._instance._graph_lock = threading.Lock()
                    logger.info("GraphManager singleton initialised")
        return cls._instance

    @classmethod
    def get_instance(cls) -> "GraphManager":
        """Return the singleton ``GraphManager`` instance."""
        return cls()

    # ------------------------------------------------------------------
    # Core CRUD (composite-key aware)
    # ------------------------------------------------------------------

    def create_graph(
        self,
        graph_id: Optional[str] = None,
        tenant_id: str = "default",
        client_id: str = "default",
    ) -> str:
        """
        Create a new ``CarbonGraph`` and return its logical ``graph_id``.

        The graph is stored under the composite key
        ``make_composite_key(tenant_id, client_id, graph_id)`` so it is
        invisible to other tenants.

        Args:
            graph_id: Optional logical graph UUID.  If ``None``, a new UUID4
                is generated.
            tenant_id: White-label partner identifier.
            client_id: SME / end-client identifier.

        Returns:
            The logical ``graph_id`` string (not the composite storage key).
        """
        if graph_id is None:
            graph_id = str(uuid4())

        composite = make_composite_key(tenant_id, client_id, graph_id)

        with self._graph_lock:
            if composite in self._graphs:
                logger.warning(
                    "Graph already exists for key=%s — returning existing",
                    composite,
                )
            else:
                self._graphs[composite] = CarbonGraph()
                logger.info(
                    "Created CarbonGraph — tenant=%s client=%s graph_id=%s",
                    tenant_id, client_id, graph_id,
                )

        return graph_id

    def get_graph(self, graph_id: str) -> "CarbonGraph":
        """
        Retrieve a graph by its *composite key* (low-level method).

        Prefer :meth:`get_graph_for_tenant` when tenant context is available.

        Args:
            graph_id: The **composite key** string (result of
                :func:`make_composite_key`).

        Returns:
            The ``CarbonGraph`` instance.

        Raises:
            KeyError: If the composite key does not exist.
        """
        with self._graph_lock:
            if graph_id not in self._graphs:
                raise KeyError(
                    f"Graph '{graph_id}' not found. "
                    "Create it first with create_graph()."
                )
            return self._graphs[graph_id]

    def has_graph(self, graph_id: str) -> bool:
        """
        Check if a composite key exists in the store (low-level method).

        Args:
            graph_id: Composite key **or** logical graph ID.

        Returns:
            ``True`` if found.
        """
        with self._graph_lock:
            return graph_id in self._graphs

    def delete_graph(self, graph_id: str) -> bool:
        """
        Delete a graph by its composite key.

        Args:
            graph_id: Composite key (result of :func:`make_composite_key`).

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        with self._graph_lock:
            if graph_id in self._graphs:
                del self._graphs[graph_id]
                logger.info("Deleted graph: %s", graph_id)
                return True
            return False

    def serialize_graph(self, graph_id: str) -> Dict[str, Any]:
        """
        Serialise a graph to a JSON-compatible dictionary.

        Args:
            graph_id: Composite key (result of :func:`make_composite_key`).

        Returns:
            Dict with ``nodes``, ``edges``, and ``metadata`` keys.
        """
        graph = self.get_graph(graph_id)
        return graph.serialize()

    def list_graphs(self) -> List[str]:
        """Return all active composite keys (across all tenants)."""
        with self._graph_lock:
            return list(self._graphs.keys())

    def clear_all(self) -> int:
        """
        Clear **all** graphs from the store.  Useful for testing and system
        resets.

        Returns:
            Number of graphs cleared.
        """
        with self._graph_lock:
            count = len(self._graphs)
            self._graphs.clear()
            logger.info("Cleared %d graphs from GraphManager", count)
            return count

    # ------------------------------------------------------------------
    # Tenant-scoped convenience methods
    # ------------------------------------------------------------------

    def get_graph_for_tenant(
        self,
        tenant_id: str,
        client_id: str,
        graph_id: str,
    ) -> "CarbonGraph":
        """
        Retrieve a ``CarbonGraph`` using explicit tenant context.

        Constructs the composite key internally, ensuring that callers can
        never accidentally cross tenant boundaries by supplying the wrong raw
        key.

        Args:
            tenant_id: White-label partner identifier.
            client_id: SME / end-client identifier.
            graph_id: Logical graph UUID returned by :meth:`create_graph`.

        Returns:
            The ``CarbonGraph`` instance.

        Raises:
            KeyError: If no graph exists for this tenant/client/graph_id
                combination.
        """
        composite = make_composite_key(tenant_id, client_id, graph_id)
        return self.get_graph(composite)

    def has_graph_for_tenant(
        self,
        tenant_id: str,
        client_id: str,
        graph_id: str,
    ) -> bool:
        """
        Check existence using explicit tenant context.

        Args:
            tenant_id: White-label partner identifier.
            client_id: SME / end-client identifier.
            graph_id: Logical graph UUID.

        Returns:
            ``True`` if the graph exists for this tenant.
        """
        composite = make_composite_key(tenant_id, client_id, graph_id)
        return self.has_graph(composite)

    def delete_graph_for_tenant(
        self,
        tenant_id: str,
        client_id: str,
        graph_id: str,
    ) -> bool:
        """
        Delete a graph using explicit tenant context.

        Args:
            tenant_id: White-label partner identifier.
            client_id: SME / end-client identifier.
            graph_id: Logical graph UUID.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        composite = make_composite_key(tenant_id, client_id, graph_id)
        return self.delete_graph(composite)

    def serialize_graph_for_tenant(
        self,
        tenant_id: str,
        client_id: str,
        graph_id: str,
    ) -> Dict[str, Any]:
        """
        Serialise a graph using explicit tenant context.

        Args:
            tenant_id: White-label partner identifier.
            client_id: SME / end-client identifier.
            graph_id: Logical graph UUID.

        Returns:
            JSON-serialisable dict with ``nodes``, ``edges``, ``metadata``.
        """
        composite = make_composite_key(tenant_id, client_id, graph_id)
        return self.serialize_graph(composite)

    def list_graphs_for_tenant(
        self,
        tenant_id: str,
        client_id: str,
    ) -> List[str]:
        """
        List logical graph IDs belonging to a specific tenant/client pair.

        Filters the internal key store by the ``{tenant_id}_{client_id}_``
        prefix and strips it to return bare ``graph_id`` values.

        Args:
            tenant_id: White-label partner identifier.
            client_id: SME / end-client identifier.

        Returns:
            List of logical graph UUID strings for this tenant/client pair.
        """
        prefix = f"{tenant_id}_{client_id}_"
        with self._graph_lock:
            return [
                key[len(prefix):]
                for key in self._graphs
                if key.startswith(prefix)
            ]


# ---------------------------------------------------------------------------
# Module-level convenience accessor
# ---------------------------------------------------------------------------

def get_graph_manager() -> GraphManager:
    """Return the global ``GraphManager`` singleton instance."""
    return GraphManager.get_instance()
