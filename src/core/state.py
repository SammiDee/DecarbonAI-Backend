"""
AgentState: Clean, serializable state definition for LangGraph workflows.

This module defines the shared state passed between all agents in the pipeline.
The state contains ONLY JSON-serializable types — no nx.Graph objects.

Graph access is handled via GraphManager using the ``graph_id`` reference.

Multi-tenancy:
    ``tenant_id`` (Partner / white-label ID) and ``client_id`` (SME / end-client
    ID) are first-class fields.  Together with ``graph_id`` they form the
    composite key used by GraphManager to ensure strict data segregation between
    tenants.

Note:
    List fields use ``Annotated[List, operator.add]`` to support parallel
    execution, allowing multiple branches to append to the same list without
    race conditions.
"""
import operator
from typing import List, TypedDict, Any, Optional, Annotated

from src.domain.models import (
    LedgerTransaction,
    PhysicalDocument,
    AgriculturalSurface,
    SalesFlow,
)


class AgentState(TypedDict):
    """
    The global state object passed between LangGraph agents.

    Design Principles:
        - All fields must be JSON-serializable for checkpoint persistence.
        - Graph reference via ``graph_id`` instead of embedding ``nx.Graph``.
        - ``tenant_id`` + ``client_id`` enforce multi-tenant data isolation.
        - ``List`` fields use ``Annotated[List, operator.add]`` for parallel
          merge support (Map/Reduce ingestion branches).

    Attributes:
        tenant_id: White-label partner identifier (e.g. ``"acme_corp"``).
            Used as the first segment of the GraphManager composite key.
        client_id: SME / end-client identifier scoped within the tenant
            (e.g. ``"bouttemy_sas"``).  Used as the second segment of the
            composite key.
        gcs_file_uris: Ordered list of GCS URIs or local paths pointing to
            proof documents to be ingested.
        ledger_transactions: Accounting ledger entries extracted by the
            Ingestion agent.  Merged across parallel branches via
            ``operator.add``.
        physical_documents: Physical proof documents (energy bills, invoices)
            extracted via Document AI / LLM vision.  Merged in parallel.
        surfaces: Agricultural surface declarations.  Merged in parallel.
        sales: Sales flow records.  Merged in parallel.
        processing_errors: Human-readable error messages emitted by any agent
            step.  Merged in parallel so no error is silently dropped.
        graph_id: Logical reference to a ``CarbonGraph`` managed by
            ``GraphManager``.  Combined with ``tenant_id`` and ``client_id``
            to form the storage key.
        active_node_ids: Node IDs added or modified in the current agent step,
            accumulated across parallel branches.
        current_process_id: ID of the ``ProcessNode`` currently in scope
            (used for contextual graph wiring in the Modeler agent).
        viz_ready_data: Serialised ``AuditorOutput`` (dict or Pydantic model)
            consumed directly by the Frontend's visualization layer.
        gap_reports: List of ``GapReport`` dicts produced by the Gap Detector
            agent, accumulated across agent steps.
    """
    # --- Multi-tenant Identifiers (REQUIRED) ---
    tenant_id: str               # Partner / white-label ID
    client_id: str               # SME / end-client ID within the tenant

    # --- Input Sources ---
    gcs_file_uris: List[str]    # GCS URIs or local paths to proof documents

    # --- Structured Data by Type (Annotated for parallel merge) ---
    ledger_transactions: Annotated[List[LedgerTransaction], operator.add]
    physical_documents: Annotated[List[PhysicalDocument], operator.add]
    surfaces: Annotated[List[AgriculturalSurface], operator.add]
    sales: Annotated[List[SalesFlow], operator.add]

    # --- Error Handling (Annotated for parallel merge) ---
    processing_errors: Annotated[List[str], operator.add]

    # --- Graph References (Serializable) ---
    # The actual CarbonGraph is managed by GraphManager singleton.
    # Storage key = make_composite_key(tenant_id, client_id, graph_id).
    graph_id: str                               # Logical graph UUID
    active_node_ids: Annotated[List[str], operator.add]  # Nodes touched this step
    current_process_id: Optional[str]           # Active ProcessNode context

    # --- Agent Outputs ---
    viz_ready_data: Any                         # AuditorOutput dict for UI
    gap_reports: List[Any]                       # List[GapReport] dicts (Overwritten by Gap Detector, not appended)
    funding_opportunities: Annotated[List[Any], operator.add]  # List[FundingOpportunity] dicts
    user_validations: Annotated[List[Any], operator.add] # Gap validations from user
    sme_narrative: Optional[str]                # generated narrative for the SME dashboard
    force_recalculate: Optional[bool]           # flag to force funding and other agent recalculation

    # --- Sector Blueprint (Priority 4: ArchiMate Modular Templating) ---
    # Stored as a plain dict (JSON-serializable) so LangGraph checkpoint
    # backends can persist it without custom serialisers.
    # Use SectorBlueprint.model_validate(state["sector_blueprint"]) to get
    # the typed Pydantic object inside any agent that needs it.
    sector_blueprint: Optional[Any]             # SectorBlueprint dict (or None)


def create_initial_state(
    file_uris: List[str],
    graph_id: str,
    tenant_id: str,
    client_id: str,
    sector_blueprint: Optional[Any] = None,
) -> AgentState:
    """
    Factory function to create a properly initialised ``AgentState``.

    Args:
        file_uris: List of GCS URIs or local paths to process.
        graph_id: Logical reference to the ``CarbonGraph`` in
            ``GraphManager``.  Combined with ``tenant_id`` and ``client_id``
            to form the storage key.
        tenant_id: White-label partner identifier.  Must match the value used
            when creating the graph via ``GraphManager.create_graph()``.
        client_id: SME / end-client identifier scoped within the tenant.
        sector_blueprint: Optional dict representation of a ``SectorBlueprint``
            loaded from ``data/blueprints/<sector>.json``.  When provided, the
            ``ModelerAgent`` uses this blueprint instead of its internal
            hardcoded rules.  Defaults to ``None`` for backward compatibility.

    Returns:
        A fully initialised ``AgentState`` with all required fields set and
        list fields initialised to empty lists.
    """
    return AgentState(
        tenant_id=tenant_id,
        client_id=client_id,
        gcs_file_uris=file_uris,
        ledger_transactions=[],
        physical_documents=[],
        surfaces=[],
        sales=[],
        processing_errors=[],
        graph_id=graph_id,
        active_node_ids=[],
        current_process_id=None,
        viz_ready_data=None,
        gap_reports=[],
        funding_opportunities=[],
        user_validations=[],
        sme_narrative=None,
        force_recalculate=False,
        sector_blueprint=sector_blueprint,
    )
