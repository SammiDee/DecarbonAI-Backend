"""
LangGraph Workflow: Parallel ingestion with Map/Reduce pattern.

This module defines the agent workflow graph with:
- Parallel branching for PDF vs Tabular ingestion (Map step)
- Synchronisation node (Reduce step) before downstream agents
- PostgreSQL checkpointer for durable, multi-tenant state persistence
- Graceful in-memory fallback when ``DATABASE_URL`` is not set
- ``interrupt_before`` support for Gap Resolution user input

Persistence Model
-----------------
The ``compile_workflow()`` function reads the ``DATABASE_URL`` environment
variable at startup.  If present, a ``PostgresSaver`` is created and the
LangGraph checkpoint schema is initialised automatically via
``checkpointer.setup()``.  Each pipeline run uses the composite key
``{tenant_id}_{client_id}_{graph_id}`` as the ``thread_id`` in the
LangGraph config, ensuring full tenant isolation in the checkpoint store.

If ``DATABASE_URL`` is absent (local development), a ``MemorySaver`` is used
instead — behaviour is identical from the application's perspective but state
is not persisted across server restarts.
"""
import logging
import os
from typing import Dict, List, Any, Literal

from langgraph.graph import StateGraph, END, START
from langgraph.types import Send

from src.core.state import AgentState, create_initial_state
from src.core.graph_manager import GraphManager
from src.core.progress import get_progress_manager, AgentStage
from src.core.mcp import (
    MCPProvider,
    LocalFileMCPProvider,
    TABULAR_MIME_TYPES,
    DOCUMENT_MIME_TYPES,
    get_mime_type,
)
from src.core.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# File validation
# ---------------------------------------------------------------------------

def validate_file_exists(uri: str) -> bool:
    """
    Check that a file exists at the given URI.

    GCS URIs (``gs://``) are assumed to be valid; local path existence is
    confirmed via ``os.path.exists``.

    Args:
        uri: File path or GCS URI.

    Returns:
        ``True`` if the file is accessible.
    """
    if uri.startswith("gs://"):
        # GCS blob existence is verified by GCSMCPProvider at read time
        return True
    return os.path.exists(uri)


# ---------------------------------------------------------------------------
# Input classification
# ---------------------------------------------------------------------------

class SourceType:
    """Source type routing constants."""
    PDF = "pdf"
    TABULAR = "tabular"
    UNKNOWN = "unknown"


def classify_source(uri: str) -> str:
    """Classify a file URI by MIME type for parallel routing."""
    mime_type = get_mime_type(uri)

    if mime_type in DOCUMENT_MIME_TYPES:
        return SourceType.PDF
    elif mime_type in TABULAR_MIME_TYPES:
        return SourceType.TABULAR
    else:
        logger.warning("Unknown source type for: %s", uri)
        return SourceType.UNKNOWN


# ---------------------------------------------------------------------------
# Map step — parallel routing
# ---------------------------------------------------------------------------

def route_by_source_type(state: AgentState) -> List[Send]:
    """
    Map step: split input files by type for parallel ingestion branches.

    Each file is dispatched to either ``ingest_documents`` (PDF/image) or
    ``ingest_tabular`` (CSV/Excel) with its graph and tenant context attached.

    Args:
        state: Current ``AgentState`` containing ``gcs_file_uris``,
            ``graph_id``, ``tenant_id``, and ``client_id``.

    Returns:
        List of ``Send`` objects for LangGraph parallel dispatch.

    Raises:
        ValueError: If any files are missing or no processable files remain.
    """
    sends: List[Send] = []
    unsupported: List[str] = []
    missing: List[str] = []

    # Pass tenant context into each parallel branch
    branch_context = {
        "graph_id": state["graph_id"],
        "tenant_id": state["tenant_id"],
        "client_id": state["client_id"],
    }

    for uri in state.get("gcs_file_uris", []):
        if not validate_file_exists(uri):
            logger.error("File not found: %s", uri)
            missing.append(uri)
            continue

        source_type = classify_source(uri)

        if source_type == SourceType.PDF:
            sends.append(Send("ingest_documents", {"file_uri": uri, **branch_context}))
        elif source_type == SourceType.TABULAR:
            sends.append(Send("ingest_tabular", {"file_uri": uri, **branch_context}))
        else:
            logger.warning("Skipping unsupported file: %s", uri)
            unsupported.append(uri)

    if missing:
        raise ValueError(f"Files not found: {missing}")

    if not sends:
        raise ValueError(
            f"No processable files found. Unsupported files: {unsupported}"
        )

    logger.info(
        "Routing %d files to ingestion nodes (%d skipped)",
        len(sends), len(unsupported),
    )
    return sends


# ---------------------------------------------------------------------------
# Parallel ingestion nodes
# ---------------------------------------------------------------------------

def run_document_ingestion(inputs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process PDF/image documents via Document AI or LLM vision.

    Runs in parallel with :func:`run_tabular_ingestion`.  Tenant context is
    received via ``inputs`` but not currently used for storage routing (the
    agent reads files via the MCP provider and returns typed data).

    Args:
        inputs: Dict containing ``file_uri``, ``graph_id``, ``tenant_id``,
            ``client_id``.

    Returns:
        Partial state update dict with ``physical_documents``,
        ``processing_errors``, and ``active_node_ids``.
    """
    from src.agents.ingestion import IngestionAgent

    file_uri: str = inputs["file_uri"]
    pm = get_progress_manager()

    filename = file_uri.split("/")[-1] if "/" in file_uri else file_uri
    logger.info("--- Document Ingestion: %s ---", file_uri)
    pm.start_agent(AgentStage.INGESTION.value, "Reading your files...")
    pm.think(f"Opening document: {filename}")

    mcp_provider = LocalFileMCPProvider()
    agent = IngestionAgent(
        project_id=settings.PROJECT_ID,
        location=settings.LOCATION,
        mcp_provider=mcp_provider,
    )

    try:
        results = agent.route_and_process(file_uri)
        pm.think(f"Extracted data from {filename}")
        return {
            "physical_documents": results.get("physical_documents", []),
            # A sales invoice (e.g. the harvest volume) can come from a PDF too;
            # propagate it so the modeler can resolve the functional unit.
            "sales": results.get("sales", []),
            "processing_errors": [],
            "active_node_ids": [],
        }
    except Exception as exc:
        logger.error("Document ingestion failed for %s: %s", file_uri, exc)
        pm.think(f"Could not read {filename}")
        return {
            "physical_documents": [],
            "sales": [],
            "processing_errors": [f"Failed {file_uri}: {exc}"],
            "active_node_ids": [],
        }


def run_tabular_ingestion(inputs: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process CSV/Excel files via LLM schema mapping.

    Runs in parallel with :func:`run_document_ingestion`.

    Args:
        inputs: Dict containing ``file_uri``, ``graph_id``, ``tenant_id``,
            ``client_id``.

    Returns:
        Partial state update dict with ``ledger_transactions``, ``sales``,
        ``processing_errors``, and ``active_node_ids``.
    """
    from src.agents.ingestion import IngestionAgent

    file_uri: str = inputs["file_uri"]
    pm = get_progress_manager()

    filename = file_uri.split("/")[-1] if "/" in file_uri else file_uri
    logger.info("--- Tabular Ingestion: %s ---", file_uri)
    pm.start_agent(AgentStage.INGESTION.value, "Reading your files...")
    pm.think(f"Analyzing spreadsheet: {filename}")

    mcp_provider = LocalFileMCPProvider()
    agent = IngestionAgent(
        project_id=settings.PROJECT_ID,
        location=settings.LOCATION,
        mcp_provider=mcp_provider,
    )

    try:
        results = agent.route_and_process(file_uri)
        tx_count = len(results.get("ledger_transactions", []))
        pm.think(f"Found {tx_count} transactions in {filename}")
        return {
            "ledger_transactions": results.get("ledger_transactions", []),
            "sales": results.get("sales", []),
            "processing_errors": [],
            "active_node_ids": [],
        }
    except Exception as exc:
        logger.error("Tabular ingestion failed for %s: %s", file_uri, exc)
        pm.think(f"Could not read {filename}")
        return {
            "ledger_transactions": [],
            "sales": [],
            "processing_errors": [f"Failed {file_uri}: {exc}"],
            "active_node_ids": [],
        }


# ---------------------------------------------------------------------------
# Reduce / synchronisation node
# ---------------------------------------------------------------------------

def sync_ingestion(state: AgentState) -> Dict[str, Any]:
    """
    Synchronisation node after parallel ingestion branches (Reduce step).

    LangGraph's ``Annotated[List, operator.add]`` annotations already merged
    all branch results into ``state`` before this node runs.  This node exists
    only to log the merged totals and emit a progress event.

    Args:
        state: Fully merged ``AgentState`` after all parallel branches.

    Returns:
        Empty dict (no state mutation needed).
    """
    pm = get_progress_manager()

    tx = state.get("ledger_transactions", [])
    docs = state.get("physical_documents", [])
    errors = state.get("processing_errors", [])
    total = len(tx) + len(docs)

    logger.info(
        "--- Sync Ingestion complete: %d transactions, %d documents, %d errors ---",
        len(tx), len(docs), len(errors),
    )

    if errors:
        logger.warning("Processing errors during ingestion: %s", errors)

    pm.complete_agent(AgentStage.INGESTION.value, f"Loaded {total} data points")
    return {}


# ---------------------------------------------------------------------------
# Downstream sequential agent nodes
# ---------------------------------------------------------------------------

def run_modeler(state: AgentState) -> Dict[str, Any]:
    """Node: Modeler — builds the graph skeleton from ingested data."""
    from src.agents.modeler import ModelerAgent

    logger.info("--- Starting Node: Modeler ---")
    pm = get_progress_manager()
    pm.start_agent(AgentStage.MODELER.value, "Understanding your business activities...")

    agent = ModelerAgent(project_id=settings.PROJECT_ID, location=settings.LOCATION)
    result = agent.build_graph(state)

    tx_count = len(state.get("ledger_transactions", []))
    pm.complete_agent(AgentStage.MODELER.value, f"Classified {tx_count} expenses")
    return result


def run_mapper(state: AgentState) -> Dict[str, Any]:
    """Node: Mapper — resolves emission factors for graph resources."""
    from src.agents.mapper import EmissionMapperAgent

    logger.info("--- Starting Node: Mapper ---")
    pm = get_progress_manager()
    pm.start_agent(AgentStage.MAPPER.value, "Finding carbon emission data...")

    agent = EmissionMapperAgent()
    result = agent.map_resources(state)

    pm.complete_agent(AgentStage.MAPPER.value, "Matched all items with carbon factors")
    return result


def run_auditor(state: AgentState) -> Dict[str, Any]:
    """Node: Auditor — final validation, unit conversion, and reporting."""
    from src.agents.auditor import run_auditor_agent

    logger.info("--- Starting Node: Auditor ---")
    pm = get_progress_manager()
    pm.start_agent(AgentStage.AUDITOR.value, "Calculating your carbon footprint...")

    result = run_auditor_agent(state)

    pm.complete_agent(AgentStage.AUDITOR.value, "Emissions calculated and verified")
    return result


def run_gap_detector(state: AgentState) -> Dict[str, Any]:
    """Node: Gap Detector — identifies missing data and generates questions."""
    from src.agents.gap_detector import run_gap_detector_agent

    logger.info("--- Starting Node: Gap Detector ---")
    pm = get_progress_manager()
    pm.start_agent(AgentStage.GAP_DETECTOR.value, "Checking data quality...")

    result = run_gap_detector_agent(state)

    gap_count = len(result.get("gap_reports", []))
    if gap_count > 0:
        pm.complete_agent(
            AgentStage.GAP_DETECTOR.value, f"Found {gap_count} areas to improve"
        )
    else:
        pm.complete_agent(AgentStage.GAP_DETECTOR.value, "Data quality looks good!")

    return result


def run_funding_scanner(state: AgentState) -> Dict[str, Any]:
    """Node: Funding Scanner — maps carbon hotspots to public funding schemes."""
    from src.agents.funding import FundingAgent

    logger.info("--- Starting Node: Funding Scanner ---")
    pm = get_progress_manager()
    pm.start_agent(AgentStage.FUNDING_SCANNER.value, "Scanning for financial grants...")

    agent = FundingAgent(project_id=settings.PROJECT_ID, location=settings.LOCATION)
    result = agent.run(state)

    opp_count = len(result.get("funding_opportunities", []))
    pm.complete_agent(
        AgentStage.FUNDING_SCANNER.value,
        f"Found {opp_count} funding opportunit{'y' if opp_count == 1 else 'ies'}",
    )
    return result


def run_user_response(state: AgentState) -> Dict[str, Any]:
    """Node: Wait for human input to resolve gaps."""
    # This node is primarily a pause point for interrupt_before
    return {}


def route_after_gap_detector(state: AgentState) -> str:
    """Route to UserResponse if there are gaps, otherwise END."""
    if state.get("gap_reports"):
        return "UserResponse"
    return END


def route_after_user_response(state: AgentState) -> str:
    """Route back to mapper if validations exist, else END."""
    # When user_validations are injected into state via API update_state,
    # route back to mapper to recount emissions.
    if state.get("user_validations"):
        return "mapper"
    return END


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_workflow() -> StateGraph:
    """
    Construct the LangGraph ``StateGraph`` with parallel ingestion.

    Graph structure::

        START
          │
          ├──> ingest_documents (parallel) ──┐
          │                                   ├──> sync_ingestion
          └──> ingest_tabular  (parallel) ───┘
                                               │
                                             modeler
                                               │
                                             mapper
                                               │
                                             auditor
                                               │
                                           gap_detector
                                               │
                                             END

    Returns:
        Uncompiled ``StateGraph`` instance.
    """
    workflow = StateGraph(AgentState)

    # Nodes
    workflow.add_node("ingest_documents", run_document_ingestion)
    workflow.add_node("ingest_tabular", run_tabular_ingestion)
    workflow.add_node("sync_ingestion", sync_ingestion)
    workflow.add_node("modeler", run_modeler)
    workflow.add_node("mapper", run_mapper)
    workflow.add_node("auditor", run_auditor)
    workflow.add_node("funding_scanner", run_funding_scanner)
    workflow.add_node("gap_detector", run_gap_detector)
    workflow.add_node("UserResponse", run_user_response)

    # Parallel branching from START (Map step)
    workflow.add_conditional_edges(START, route_by_source_type)

    # Reduce after parallel branches
    workflow.add_edge("ingest_documents", "sync_ingestion")
    workflow.add_edge("ingest_tabular", "sync_ingestion")

    # Sequential downstream
    workflow.add_edge("sync_ingestion", "modeler")
    workflow.add_edge("modeler", "mapper")
    workflow.add_edge("mapper", "auditor")
    workflow.add_edge("auditor", "funding_scanner")   # Priority 2: Funding Scanner
    workflow.add_edge("funding_scanner", "gap_detector")
    
    workflow.add_conditional_edges("gap_detector", route_after_gap_detector)
    workflow.add_conditional_edges("UserResponse", route_after_user_response)

    return workflow


# ---------------------------------------------------------------------------
# Workflow compilation with Postgres persistence
# ---------------------------------------------------------------------------

def compile_workflow(
    checkpointer=None,
    interrupt_before: List[str] = None,
):
    """
    Compile the workflow with optional persistence configuration.

    If ``checkpointer`` is ``None``, this function attempts to create a
    ``PostgresSaver`` from the ``DATABASE_URL`` environment variable.  If that
    variable is absent, it falls back to a ``MemorySaver`` and logs a warning.

    The ``PostgresSaver.setup()`` call is idempotent — it creates the
    checkpoint schema tables if they do not exist and is safe to call on every
    startup.

    Args:
        checkpointer: Explicit checkpointer instance.  If provided, skips
            environment-variable lookup.
        interrupt_before: List of node names where execution should pause for
            human input (used by the Gap Resolution loop).

    Returns:
        Compiled LangGraph application (``CompiledGraph``).
    """
    workflow = build_workflow()
    compile_kwargs: Dict[str, Any] = {}

    if checkpointer is not None:
        compile_kwargs["checkpointer"] = checkpointer
        logger.info("Workflow compiled with explicit checkpointer.")

    else:
        database_url = os.environ.get("DATABASE_URL")

        if database_url:
            try:
                from langgraph.checkpoint.postgres import PostgresSaver

                saver = PostgresSaver.from_conn_string(database_url)
                saver.setup()  # Idempotent: creates schema tables if absent
                compile_kwargs["checkpointer"] = saver

                logger.info(
                    "Workflow compiled with PostgresSaver (DATABASE_URL set)."
                )
            except Exception as exc:
                logger.error(
                    "Failed to initialise PostgresSaver (DATABASE_URL=%s): %s. "
                    "Falling back to MemorySaver.",
                    database_url, exc,
                )
                from langgraph.checkpoint.memory import MemorySaver
                compile_kwargs["checkpointer"] = MemorySaver()
        else:
            logger.warning(
                "DATABASE_URL not set — using in-memory checkpointer. "
                "State will NOT persist across server restarts. "
                "Set DATABASE_URL=postgresql://... for production."
            )
            from langgraph.checkpoint.memory import MemorySaver
            compile_kwargs["checkpointer"] = MemorySaver()

    if interrupt_before is None:
        interrupt_before = ["UserResponse"]

    if interrupt_before:
        compile_kwargs["interrupt_before"] = interrupt_before
        logger.info("Workflow will interrupt before: %s", interrupt_before)

    return workflow.compile(**compile_kwargs)


# ---------------------------------------------------------------------------
# Module-level compiled application
# ---------------------------------------------------------------------------

# Compiled once at import time.  The checkpointer is determined by the
# DATABASE_URL environment variable; see compile_workflow() for details.
app = compile_workflow()


# ---------------------------------------------------------------------------
# Convenience pipeline runner
# ---------------------------------------------------------------------------

def run_pipeline(
    file_uris: List[str],
    graph_id: str = None,
    tenant_id: str = "default",
    client_id: str = "default",
) -> Dict[str, Any]:
    """
    Convenience function to run the full pipeline synchronously.

    Creates a graph in ``GraphManager``, initialises the ``AgentState``, and
    invokes the compiled workflow.  The composite key is used as the LangGraph
    ``thread_id`` so the checkpoint is tenant-scoped.

    Args:
        file_uris: List of file paths or GCS URIs to process.
        graph_id: Optional logical graph UUID.  Auto-generated if omitted.
        tenant_id: White-label partner identifier.
        client_id: SME / end-client identifier.

    Returns:
        Final ``AgentState`` dict after the pipeline completes.
    """
    from src.core.graph_manager import make_composite_key

    gm = GraphManager.get_instance()
    graph_id = gm.create_graph(
        graph_id=graph_id,
        tenant_id=tenant_id,
        client_id=client_id,
    )

    initial_state = create_initial_state(
        file_uris=file_uris,
        graph_id=graph_id,
        tenant_id=tenant_id,
        client_id=client_id,
    )

    composite = make_composite_key(tenant_id, client_id, graph_id)
    config = {"configurable": {"thread_id": composite}}

    logger.info(
        "Starting pipeline — tenant=%s client=%s graph_id=%s files=%d",
        tenant_id, client_id, graph_id, len(file_uris),
    )
    return app.invoke(initial_state, config=config)
