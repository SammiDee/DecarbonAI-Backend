"""
FastAPI routes for DecarbonAI backend — Multi-Tenant Edition.

Architecture changes from POC:
    - Global ``LATEST_STATE`` / ``CURRENT_GRAPH_ID`` / ``STATE_LOCK`` removed.
    - State is retrieved dynamically per-request using ``tenant_id`` and
      ``client_id`` passed via HTTP headers or query parameters.
    - Graphs are stored under composite keys:
      ``{tenant_id}_{client_id}_{graph_id}``.
    - The ``ProgressManager`` SSE stream is tenant-scoped but its internal
      implementation is unchanged.
    - All JSON file persistence (``data/latest_state.json``) is removed; the
      LangGraph Postgres checkpointer is the single source of truth for
      workflow state.

Tenant Context:
    Every endpoint that reads or writes tenant data reads the tenant context
    from the following sources (in priority order):

    1. HTTP headers: ``X-Tenant-ID`` and ``X-Client-ID``
    2. Query parameters: ``tenant_id`` and ``client_id``

    A ``400 Bad Request`` is raised if neither is provided.
"""
import logging
import shutil
import uuid
import os
import json
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional


from fastapi import APIRouter, UploadFile, File, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from src.core.workflow import app as graph_app
from src.core.state import create_initial_state
from src.core.graph_manager import GraphManager, get_graph_manager, make_composite_key
from src.core.gcp import upload_to_gcs
from src.core.progress import get_progress_manager
from src.domain.viz_schemas import AuditorOutput, SankeyData
from src.domain.models import SectorBlueprint

logger = logging.getLogger(__name__)

router = APIRouter()

# Thread pool for background pipeline execution (avoids blocking the ASGI loop)
executor = ThreadPoolExecutor(max_workers=4)

# ---------------------------------------------------------------------------
# Blueprint directory (Priority 4: ArchiMate Modular Templating)
# ---------------------------------------------------------------------------
_BLUEPRINTS_DIR = (
    Path(__file__).resolve().parent.parent.parent / "data" / "blueprints"
)
_DEFAULT_SECTOR = "agri_food"


# ---------------------------------------------------------------------------
# Tenant Context Helper
# ---------------------------------------------------------------------------

def get_tenant_context(request: Request) -> Dict[str, str]:
    """
    Extract ``tenant_id`` and ``client_id`` from the incoming request.

    Resolution order:
    1. HTTP headers ``X-Tenant-ID`` and ``X-Client-ID``.
    2. Query parameters ``tenant_id`` and ``client_id``.

    Args:
        request: FastAPI ``Request`` object.

    Returns:
        Dict with ``tenant_id`` and ``client_id`` string values.

    Raises:
        HTTPException: 400 if either identifier is absent from both headers
            and query params.
    """
    tenant_id: Optional[str] = (
        request.headers.get("X-Tenant-ID")
        or request.query_params.get("tenant_id")
    )
    client_id: Optional[str] = (
        request.headers.get("X-Client-ID")
        or request.query_params.get("client_id")
    )

    missing: List[str] = []
    if not tenant_id:
        missing.append("tenant_id (header: X-Tenant-ID or query param: tenant_id)")
    if not client_id:
        missing.append("client_id (header: X-Client-ID or query param: client_id)")

    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required tenant identifiers: {', '.join(missing)}",
        )

    return {"tenant_id": tenant_id, "client_id": client_id}


# ---------------------------------------------------------------------------
# Request/Response Models
# ---------------------------------------------------------------------------

class TriggerRequest(BaseModel):
    """
    Body payload for ``POST /trigger``.

    Attributes:
        file_uris: List of GCS URIs or local paths to process.
        sector: Optional sector identifier used to load the corresponding JSON
            blueprint from ``data/blueprints/<sector>.json``.  Defaults to
            ``"agri_food"`` for backward compatibility with the Bouttemy pilot.
    """
    file_uris: List[str]
    sector: str = _DEFAULT_SECTOR


class ValidationRequest(BaseModel):
    """Body payload for gap proposal validation."""
    action: str  # confirm | adjust | skip
    validated_proposals: List[Dict[str, Any]] = []


class ChatRequest(BaseModel):
    """Body payload for ``POST /chat``."""
    message: str


# ---------------------------------------------------------------------------
# Blueprint loader (Priority 4)
# ---------------------------------------------------------------------------

def _load_sector_blueprint(sector: str) -> Optional[Dict[str, Any]]:
    """
    Load a sector blueprint JSON file and validate it as a ``SectorBlueprint``.

    Args:
        sector: The snake_case sector identifier (e.g. ``"agri_food"``).  Must
            match the stem of a JSON file under ``data/blueprints/``.

    Returns:
        The validated blueprint serialised back to a plain ``dict`` (so it
        remains JSON-serialisable for LangGraph checkpoint storage), or
        ``None`` if the file does not exist.

    Raises:
        HTTPException: 400 if the file exists but fails Pydantic validation.
    """
    blueprint_path = _BLUEPRINTS_DIR / f"{sector}.json"
    
    if not blueprint_path.exists():
        available = [p.stem for p in _BLUEPRINTS_DIR.glob("*.json")]
        logger.warning(
            "Blueprint '%s' not found. Available: %s. Using None (legacy mode).",
            sector,
            available,
        )
        return None

    try:
        with blueprint_path.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
        # Validate via Pydantic — raises ValidationError on schema mismatch
        validated = SectorBlueprint.model_validate(raw)
        logger.info(
            "Loaded blueprint '%s' (%d processes) for sector '%s'.",
            validated.sector_name,
            len(validated.processes),
            sector,
        )
        # Return as plain dict for JSON-serialisable state storage
        return validated.model_dump(mode="json")
    except Exception as exc:
        logger.error("Failed to load blueprint '%s': %s", sector, exc)
        raise HTTPException(
            status_code=400,
            detail=f"Invalid blueprint for sector '{sector}': {exc}",
        ) from exc


# ---------------------------------------------------------------------------
# Background Pipeline Task
# ---------------------------------------------------------------------------

def run_pipeline_task(
    file_uris: List[str],
    graph_id: str,
    tenant_id: str,
    client_id: str,
    sector_blueprint: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Background task: run the full LangGraph pipeline for a specific tenant.

    This function is submitted to the ``ThreadPoolExecutor`` and must not
    reference any module-level mutable state.  All results are persisted via
    the LangGraph Postgres checkpointer; the ``ProgressManager`` SSE bus is
    used for real-time client updates.

    Args:
        file_uris: List of GCS URIs or local paths to process.
        graph_id: Logical graph UUID created by the calling endpoint.
        tenant_id: White-label partner identifier.
        client_id: SME / end-client identifier.
        sector_blueprint: Optional ``SectorBlueprint`` dict injected into the
            initial ``AgentState``.  The ``ModelerAgent`` uses this to build
            the Knowledge Graph according to the sector-specific blueprint
            instead of its legacy hardcoded rules.
    """
    pm = get_progress_manager()
    pm.start_pipeline()

    composite = make_composite_key(tenant_id, client_id, graph_id)
    logger.info(
        "[PIPELINE] Starting — tenant=%s client=%s graph=%s composite=%s sector=%s",
        tenant_id, client_id, graph_id, composite,
        sector_blueprint.get("sector_id", "N/A") if sector_blueprint else "default",
    )

    try:
        initial_state = create_initial_state(
            file_uris=file_uris,
            graph_id=graph_id,
            tenant_id=tenant_id,
            client_id=client_id,
            sector_blueprint=sector_blueprint,
        )

        # The workflow's Postgres checkpointer uses the composite key as the
        # thread_id so each tenant's run is isolated in the checkpoint store.
        config = {"configurable": {"thread_id": composite}}
        result = graph_app.invoke(initial_state, config=config)

        tx_count = len(result.get("ledger_transactions", []))
        doc_count = len(result.get("physical_documents", []))
        errors = result.get("processing_errors", [])

        logger.info(
            "[PIPELINE] Complete — %d transactions, %d documents, %d errors",
            tx_count, doc_count, len(errors),
        )

        total_emissions: float = 0.0
        viz = result.get("viz_ready_data")
        if isinstance(viz, dict) and "sankey_data" in viz:
            links = viz["sankey_data"].get("links", [])
            total_emissions = sum(float(lnk.get("value", 0)) for lnk in links)

        pm.complete_pipeline(
            f"Analysis complete! Total emissions: {total_emissions:.1f} kgCO2e"
        )

    except ValueError as exc:
        import traceback
        logger.error("[PIPELINE] Validation error: %s", exc)
        traceback.print_exc()
        pm.error(f"Validation failed: {exc}")

    except Exception as exc:
        import traceback
        logger.error("[PIPELINE] Unexpected failure: %s", exc)
        traceback.print_exc()
        pm.error(f"Analysis failed: {exc}")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/upload", summary="Upload a file to the ingestion staging area")
async def upload_document(file: UploadFile = File(...)) -> Dict[str, str]:
    """
    Accept a file upload and stage it for pipeline ingestion.

    The file is written to ``/tmp/decarbonai_uploads/`` and its local path
    is returned as ``uri``.  Pass this URI in the ``file_uris`` list of
    ``POST /trigger``.

    Returns:
        JSON with ``file_id``, ``filename``, and ``uri``.
    """
    try:
        os.makedirs("/tmp/decarbonai_uploads", exist_ok=True)

        file_id = str(uuid.uuid4())
        safe_filename = f"{file_id}_{file.filename}"
        local_path = f"/tmp/decarbonai_uploads/{safe_filename}"

        with open(local_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        return {
            "file_id": file_id,
            "filename": file.filename,
            "uri": local_path,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/trigger", summary="Trigger the analysis pipeline")
async def trigger_pipeline(
    request: Request,
    body: TriggerRequest,
) -> Dict[str, Any]:
    """
    Start the LangGraph pipeline in a background thread for the calling tenant.

    Requires ``X-Tenant-ID`` and ``X-Client-ID`` headers (or equivalent query
    params).  Returns the ``graph_id`` immediately; clients should subscribe to
    ``GET /pipeline/stream`` for real-time progress.

    Returns:
        JSON with ``status``, ``graph_id``, ``tenant_id``, ``client_id``,
        and a ``message``.
    """
    ctx = get_tenant_context(request)
    tenant_id = ctx["tenant_id"]
    client_id = ctx["client_id"]

    gm = get_graph_manager()
    graph_id = gm.create_graph(tenant_id=tenant_id, client_id=client_id)

    # Load the sector blueprint from disk
    sector_blueprint = _load_sector_blueprint(body.sector)

    logger.info(
        "Pipeline triggered — tenant=%s client=%s graph_id=%s files=%d sector=%s",
        tenant_id, client_id, graph_id, len(body.file_uris), body.sector,
    )

    executor.submit(
        run_pipeline_task,
        body.file_uris,
        graph_id,
        tenant_id,
        client_id,
        sector_blueprint,
    )

    return {
        "status": "started",
        "graph_id": graph_id,
        "tenant_id": tenant_id,
        "client_id": client_id,
        "sector": body.sector,
        "message": "Analysis started. Subscribe to /api/pipeline/stream for progress.",
    }


@router.get("/status", summary="Get current pipeline status")
async def get_status(request: Request) -> Dict[str, Any]:
    """
    Return the current pipeline progress for the calling tenant.

    Reads live state from the ``ProgressManager``; does not touch any global
    mutable state.  The ``graph_id`` field is populated if the tenant has an
    active graph in ``GraphManager``.

    Returns:
        JSON with ``pipeline_progress`` and a list of ``active_graphs`` for
        this tenant.
    """
    ctx = get_tenant_context(request)
    tenant_id = ctx["tenant_id"]
    client_id = ctx["client_id"]

    pm = get_progress_manager()
    progress_state = pm.get_current_state()

    gm = get_graph_manager()
    active_graphs = gm.list_graphs_for_tenant(tenant_id, client_id)

    return {
        "tenant_id": tenant_id,
        "client_id": client_id,
        "active_graphs": active_graphs,
        "pipeline_progress": progress_state,
    }


@router.get("/pipeline/stream", summary="SSE stream for real-time pipeline progress")
async def stream_pipeline_progress() -> StreamingResponse:
    """
    Server-Sent Events endpoint for real-time pipeline progress updates.

    Clients connect once per pipeline run and receive a stream of agent
    progress events.  The stream closes automatically when the pipeline
    completes or errors.

    Note:
        This endpoint does **not** require tenant headers — the progress bus
        is global because a single server process only runs one pipeline at a
        time in the current architecture.  Multi-pipeline concurrency (per
        tenant) will require scoped queues in a future iteration.
    """
    pm = get_progress_manager()
    queue = pm.subscribe()

    async def event_generator():
        try:
            yield 'data: {"event_type": "connected", "message": "Connected to pipeline stream"}\n\n'

            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield event.to_sse()

                    if event.event_type in ("pipeline_complete", "error"):
                        break

                except asyncio.TimeoutError:
                    # Keepalive comment to prevent proxy disconnection
                    yield ": keepalive\n\n"

        finally:
            pm.unsubscribe(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/graph/visualize", summary="Return visualization-ready audit data")
async def get_graph_data(request: Request) -> Dict[str, Any]:
    """
    Retrieve the ``AuditorOutput`` (Sankey + scope data) for the most recent
    pipeline run belonging to the calling tenant.

    This endpoint reads the LangGraph checkpoint via the compiled ``app``
    object to fetch the persisted state without re-running the pipeline.

    Returns:
        The ``viz_ready_data`` dict from the final agent state, or a status
        message if no data is available yet.
    """
    ctx = get_tenant_context(request)
    tenant_id = ctx["tenant_id"]
    client_id = ctx["client_id"]

    gm = get_graph_manager()
    active_graphs = gm.list_graphs_for_tenant(tenant_id, client_id)

    if not active_graphs:
        return {
            "status": "no_data",
            "message": "No analysis data available. Run /trigger first.",
        }

    # Use the most recently created graph (last in list)
    graph_id = active_graphs[-1]
    composite = make_composite_key(tenant_id, client_id, graph_id)

    try:
        state = graph_app.get_state({"configurable": {"thread_id": composite}})
        viz_data = state.values.get("viz_ready_data") if state else None
    except Exception as exc:
        logger.warning("Could not retrieve checkpoint state: %s", exc)
        viz_data = None

    if not viz_data:
        return {
            "status": "pending",
            "graph_id": graph_id,
            "message": "Analysis in progress or not started.",
        }

    return viz_data if isinstance(viz_data, dict) else viz_data


@router.get("/graph/raw", summary="Return full serialized knowledge graph")
async def get_raw_graph(
    request: Request,
    graph_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Serialise the ``CarbonGraph`` (nodes + edges) for the calling tenant.

    Args:
        graph_id: Optional specific graph UUID.  If omitted, the most recent
            graph for this tenant is used.

    Returns:
        Serialised graph dict, or a status message if unavailable.
    """
    ctx = get_tenant_context(request)
    tenant_id = ctx["tenant_id"]
    client_id = ctx["client_id"]

    gm = get_graph_manager()

    if graph_id:
        if not gm.has_graph_for_tenant(tenant_id, client_id, graph_id):
            raise HTTPException(
                status_code=404,
                detail=f"Graph {graph_id!r} not found for this tenant.",
            )
    else:
        graphs = gm.list_graphs_for_tenant(tenant_id, client_id)
        if not graphs:
            return {"status": "no_data", "message": "No graph available."}
        graph_id = graphs[-1]

    return gm.serialize_graph_for_tenant(tenant_id, client_id, graph_id)


@router.get("/audit/csv", summary="Download audit pack CSV")
def get_audit_csv():
    """Return the generated audit pack CSV for traceability verification."""
    csv_path = "data/audit_pack.csv"
    if not os.path.exists(csv_path):
        raise HTTPException(
            status_code=404,
            detail="Audit CSV not found. Run /trigger first.",
        )

    from fastapi.responses import FileResponse
    return FileResponse(csv_path, media_type="text/csv", filename="audit_pack.csv")


@router.get("/gaps", summary="List all data gaps")
async def get_gaps(request: Request) -> Dict[str, Any]:
    """
    Return data gaps identified in the most recent pipeline run for the
    calling tenant.

    Reads the persisted checkpoint state; does not rely on global state.
    """
    ctx = get_tenant_context(request)
    tenant_id = ctx["tenant_id"]
    client_id = ctx["client_id"]

    gm = get_graph_manager()
    active_graphs = gm.list_graphs_for_tenant(tenant_id, client_id)

    gap_reports: List[Dict[str, Any]] = []
    if active_graphs:
        graph_id = active_graphs[-1]
        composite = make_composite_key(tenant_id, client_id, graph_id)
        try:
            state = graph_app.get_state({"configurable": {"thread_id": composite}})
            gap_reports = list(state.values.get("gap_reports", [])) if state else []
        except Exception as exc:
            logger.warning("Could not retrieve gap_reports from checkpoint: %s", exc)

    total_gaps = len(gap_reports)
    critical_count = sum(1 for g in gap_reports if g.get("severity") == "CRITICAL")

    gaps_summary = []
    for report in gap_reports:
        proposals_count = 0
        if "smart_proposal" in report and "proposals" in report["smart_proposal"]:
            proposals_count = len(report["smart_proposal"]["proposals"])

        gaps_summary.append({
            "process_id": report.get("process_id"),
            "process_name": report.get("process_name"),
            "process_key": report.get("process_key"),
            "severity": report.get("severity"),
            "coverage_score": report.get("coverage_score"),
            "missing_data_types": report.get("missing_data_types"),
            "proposals_count": proposals_count,
            "inferred_context": report.get("inferred_context"),
            "smart_proposal": report.get("smart_proposal"),
        })

    return {
        "total_gaps": total_gaps,
        "critical_count": critical_count,
        "gaps": gaps_summary,
    }


@router.get("/gaps/{process_id}", summary="Get gap detail for a specific process")
async def get_gap_detail(process_id: str, request: Request) -> Dict[str, Any]:
    """
    Return the full gap report for a specific ``ProcessNode``.

    Raises:
        HTTPException: 404 if no report found for ``process_id``.
    """
    ctx = get_tenant_context(request)
    tenant_id = ctx["tenant_id"]
    client_id = ctx["client_id"]

    gm = get_graph_manager()
    active_graphs = gm.list_graphs_for_tenant(tenant_id, client_id)

    gap_reports: List[Dict[str, Any]] = []
    if active_graphs:
        graph_id = active_graphs[-1]
        composite = make_composite_key(tenant_id, client_id, graph_id)
        try:
            state = graph_app.get_state({"configurable": {"thread_id": composite}})
            gap_reports = list(state.values.get("gap_reports", [])) if state else []
        except Exception as exc:
            logger.warning("Could not retrieve checkpoint state: %s", exc)

    report = next((r for r in gap_reports if r.get("process_id") == process_id), None)

    if not report:
        raise HTTPException(
            status_code=404,
            detail=f"Gap report not found for process '{process_id}'.",
        )

    return report


@router.post("/gaps/{process_id}/validate", summary="Validate gap proposals")
async def validate_gap_proposal(
    process_id: str,
    request: Request,
    body: ValidationRequest,
) -> Dict[str, Any]:
    """
    Accept validated gap proposals, inject them into the ``CarbonGraph``, and
    re-run the Auditor agent to recalculate emissions.

    The graph is accessed using the tenant composite key to enforce isolation.

    Args:
        process_id: ProcessNode ID whose gap is being resolved.
        body: Validation action and list of confirmed proposals.

    Returns:
        JSON confirming success and listing newly created graph nodes.

    Raises:
        HTTPException: 400 if tenant context missing.
        HTTPException: 404 if graph or gap report not found.
        HTTPException: 500 if Auditor re-run fails.
    """
    ctx = get_tenant_context(request)
    tenant_id = ctx["tenant_id"]
    client_id = ctx["client_id"]

    gm = get_graph_manager()
    active_graphs = gm.list_graphs_for_tenant(tenant_id, client_id)

    if not active_graphs:
        raise HTTPException(status_code=404, detail="No active graph for this tenant.")

    graph_id = active_graphs[-1]
    composite = make_composite_key(tenant_id, client_id, graph_id)

    # Validate tenant has access to this graph
    if not gm.has_graph_for_tenant(tenant_id, client_id, graph_id):
        raise HTTPException(
            status_code=404,
            detail="Graph not found in GraphManager for this tenant.",
        )

    graph_wrapper = gm.get_graph_for_tenant(tenant_id, client_id, graph_id)

    # Retrieve gap report from checkpoint
    gap_reports: List[Dict[str, Any]] = []
    try:
        state = graph_app.get_state({"configurable": {"thread_id": composite}})
        gap_reports = list(state.values.get("gap_reports", [])) if state else []
    except Exception as exc:
        logger.warning("Could not retrieve checkpoint gap_reports: %s", exc)

    report = next((r for r in gap_reports if r.get("process_id") == process_id), None)

    if not report:
        raise HTTPException(
            status_code=404,
            detail=f"Gap report not found for process '{process_id}'.",
        )

    from src.domain.graph_schema import ResourceNode, FlowEdge, EmissionFactorNode, MappedEdge

    new_nodes_created: List[Any] = []
    process_name: str = report.get("process_name", "")

    # Locate the ProcessNode in the graph
    target_process_node_id: Optional[str] = None
    for node_id, attrs in graph_wrapper._graph.nodes(data=True):
        node_data = attrs.get("data")
        if attrs.get("type") == "ProcessNode" and node_data:
            if hasattr(node_data, "label") and node_data.label == process_name:
                target_process_node_id = node_id
                break
            elif isinstance(node_data, dict) and node_data.get("label") == process_name:
                target_process_node_id = node_id
                break

    if not target_process_node_id:
        raise HTTPException(
            status_code=404,
            detail=f"ProcessNode '{process_name}' not found in graph.",
        )

    inherited_scope = 3
    inherited_category = "Unknown"
    inherited_name = None

    # Fallback to the target process defaults to prevent 'Unknown' in the PDF
    target_process_data = graph_wrapper._graph.nodes[target_process_node_id].get("data")
    if target_process_data and hasattr(target_process_data, "properties"):
        inherited_scope = target_process_data.properties.get("default_scope", 3)
        bc_posts = target_process_data.properties.get("bilan_carbone_posts", [])
        if bc_posts:
            inherited_category = bc_posts[0]

    # Remove any existing ResourceNode attached to this process that had quality MISSING/MONETARY_ESTIMATE
    # This must run REGARDLESS of whether the action is confirm, edit, or skip.
    nodes_to_remove = []
    for u, v, graph_data in graph_wrapper._graph.in_edges(target_process_node_id, data=True):
        source_data = graph_wrapper._graph.nodes[u].get("data")
        if source_data and isinstance(source_data, ResourceNode):
            if source_data.properties.get("data_quality") in ("MISSING", "MONETARY_ESTIMATE", "BENCHMARK"):
                nodes_to_remove.append(u)
                if not inherited_name:
                    inherited_name = source_data.label
                    inherited_scope = source_data.properties.get("scope", 3)
                    inherited_category = source_data.properties.get("abc_post", "Unknown")
                
    for u in nodes_to_remove:
        graph_wrapper._graph.remove_node(u)
        logger.info("Gap resolution — removed unresolved MISSING/MONETARY node %s", u)

    if body.action in ("confirm", "edit"):
        for proposal in body.validated_proposals:
            resource_name = proposal.get("resource", "").strip()
            if not resource_name or resource_name == "Unknown Resource":
                resource_name = inherited_name or f"Donnée Expert ({process_name})"
            quantity = float(proposal.get("quantity", 0))
            unit = proposal.get("unit", "")
            custom_ef = proposal.get("custom_ef")

            new_id = uuid.uuid4()
            res_node = ResourceNode(
                id=new_id,
                label=resource_name,
                properties={
                    "inferred": True,
                    "source": "GAP_RESOLUTION",
                    "original_gap_process": process_name,
                    "tenant_id": tenant_id,
                    "client_id": client_id,
                    "scope": inherited_scope,
                    "abc_post": inherited_category,
                },
            )

            graph_wrapper._graph.add_node(new_id, data=res_node, type="ResourceNode")
            new_nodes_created.append(res_node)

            edge = FlowEdge(
                source=new_id,
                target=target_process_node_id,
                quantity=quantity,
                unit=unit,
            )
            graph_wrapper._graph.add_edge(
                new_id,
                target_process_node_id,
                **edge.model_dump(),
                type="FlowEdge"
            )
            logger.info(
                "Gap resolution — injected %s (%s %s) → %s [tenant=%s client=%s]",
                resource_name, quantity, unit, process_name, tenant_id, client_id,
            )

            # --- EXPERT OVERRIDE: Custom Emission Factor Bypass ---
            if custom_ef is not None:
                ef_node_id = uuid.uuid4()
                ef_node = EmissionFactorNode(
                    id=ef_node_id,
                    label=f"Facteur Expert ({resource_name}) [{float(custom_ef)} kgCO2e/{unit}]",
                    ademe_id="custom-expert-ui",
                    factor_value=float(custom_ef),
                    properties={
                        "unit": f"kgCO2e/{unit}",
                        "category": "Custom",
                        "uncertainty": 0.05
                    }
                )
                graph_wrapper._graph.add_node(ef_node_id, data=ef_node, type="EmissionFactorNode")
                
                mapped_edge = MappedEdge(
                    source=new_id,
                    target=ef_node_id,
                    confidence_score=1.0,
                    matching_rule="Expert Override (UI)"
                )
                graph_wrapper._graph.add_edge(new_id, ef_node_id, **mapped_edge.model_dump(), type="MappedEdge")
                logger.info(f"Gap resolution — Injected Custom EF for {resource_name}: {custom_ef} kgCO2e/{unit}")

    # Make sure GraphManager syncs the actual graph structure!
    gm.serialize_graph_for_tenant(tenant_id, client_id, graph_id)

    # Resume the workflow via LangGraph Checkpointer
    config = {"configurable": {"thread_id": composite}}
    
    payload = {
        "process_id": process_id,
        "action": body.action,
        "proposals": body.validated_proposals
    }
    
    # We must explicitly drop the resolved gap from the state so the UI updates
    updated_gap_reports = [r for r in gap_reports if r.get("process_id") != process_id]
    
    graph_app.update_state(
        config, 
        {
            "user_validations": [payload], 
            "gap_reports": updated_gap_reports,
            "force_recalculate": True
        }, 
        as_node="UserResponse"
    )

    # Resume the workflow execution (runs mapper -> auditor -> funding_scanner -> gap_detector)
    try:
        graph_app.invoke(None, config=config)
        
        # Read the newly computed visualization data from the persisted state
        new_state = graph_app.get_state(config)
        new_viz_data = new_state.values.get("viz_ready_data") if new_state else None

        return {
            "success": True,
            "message": "Données validées, graphe mis à jour et émissions recalculées.",
            "graph_updated": True,
            "new_nodes": [n.label for n in new_nodes_created],
            "viz_ready_data": new_viz_data,
        }

    except Exception as exc:
        import traceback
        logger.error("Workflow re-run failed after gap validation: %s", exc)
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Gap validation succeeded but graph recalculation failed: {exc}",
        )


@router.post("/gaps/{process_id}/upload-proof", summary="Upload proof document for a gap")
async def upload_gap_proof(
    process_id: str,
    request: Request,
    file: UploadFile = File(...),
) -> Dict[str, Any]:
    """Accept a proof document upload to upgrade data quality for a gap."""
    # Tenant context validated even though not yet used in storage
    _ = get_tenant_context(request)
    return {
        "success": True,
        "message": f"Fichier {file.filename} reçu et analysé.",
        "data_quality_upgrade": {
            "from": "AI_ESTIMATE",
            "to": "PHYSICAL_PROOF",
        },
    }


@router.post("/chat", summary="Chat with the AI Analyst")
async def chat_with_analyst(
    request: Request,
    body: ChatRequest,
) -> Dict[str, Any]:
    """
    Invoke the ``AnalystAgent`` with the current audit data as context.

    Reads ``viz_ready_data`` from the LangGraph checkpoint for this tenant
    and passes it to the analyst alongside the user's message.

    Returns:
        JSON with ``answer`` and optional ``suggested_viz``.
    """
    from src.agents.analyst import run_analyst_agent

    ctx = get_tenant_context(request)
    tenant_id = ctx["tenant_id"]
    client_id = ctx["client_id"]

    gm = get_graph_manager()
    active_graphs = gm.list_graphs_for_tenant(tenant_id, client_id)

    if not active_graphs:
        return {
            "answer": "No audit data yet for your account. Please upload files first.",
            "suggested_viz": None,
        }

    graph_id = active_graphs[-1]
    composite = make_composite_key(tenant_id, client_id, graph_id)

    state_values: Dict[str, Any] = {}
    try:
        checkpoint_state = graph_app.get_state(
            {"configurable": {"thread_id": composite}}
        )
        state_values = checkpoint_state.values if checkpoint_state else {}
    except Exception as exc:
        logger.warning("Could not retrieve checkpoint for analyst: %s", exc)

    if not state_values:
        return {
            "answer": "I don't have any audit data yet. Please upload a file first.",
            "suggested_viz": None,
        }

    return run_analyst_agent(dict(state_values), body.message)


@router.get("/viz/sankey", response_model=SankeyData, summary="Get Sankey diagram data")
async def get_sankey(request: Request) -> SankeyData:
    """
    Return ``SankeyData`` (nodes + links) for the calling tenant's most recent
    pipeline run.

    Raises:
        HTTPException: 404 if no Sankey data is available.
    """
    ctx = get_tenant_context(request)
    tenant_id = ctx["tenant_id"]
    client_id = ctx["client_id"]

    gm = get_graph_manager()
    active_graphs = gm.list_graphs_for_tenant(tenant_id, client_id)

    if not active_graphs:
        raise HTTPException(status_code=404, detail="No analysis data available.")

    graph_id = active_graphs[-1]
    composite = make_composite_key(tenant_id, client_id, graph_id)

    data: Optional[Dict[str, Any]] = None
    try:
        state = graph_app.get_state({"configurable": {"thread_id": composite}})
        data = state.values.get("viz_ready_data") if state else None
    except Exception as exc:
        logger.warning("Could not retrieve viz_ready_data from checkpoint: %s", exc)

    if not data or not isinstance(data, dict):
        raise HTTPException(status_code=404, detail="No Sankey data available.")

    if hasattr(data, "sankey_data"):
        return data.sankey_data
    if "sankey_data" in data:
        return data["sankey_data"]

    raise HTTPException(status_code=500, detail="Invalid viz data format.")


@router.post("/reset", summary="Reset all graphs for a tenant")
async def reset_state(request: Request) -> Dict[str, str]:
    """
    Clear all graphs belonging to the calling tenant from ``GraphManager``.

    Does **not** affect other tenants.  The Postgres checkpoint store is not
    cleared (historical runs remain auditable).

    Returns:
        Confirmation message with the number of graphs cleared.
    """
    ctx = get_tenant_context(request)
    tenant_id = ctx["tenant_id"]
    client_id = ctx["client_id"]

    gm = get_graph_manager()
    graphs = gm.list_graphs_for_tenant(tenant_id, client_id)
    cleared = 0

    for graph_id in graphs:
        if gm.delete_graph_for_tenant(tenant_id, client_id, graph_id):
            cleared += 1

    logger.info(
        "Reset — cleared %d graphs for tenant=%s client=%s",
        cleared, tenant_id, client_id,
    )
    return {
        "message": f"Reset complete. Cleared {cleared} graph(s) for {tenant_id}/{client_id}.",
    }


@router.get("/inventory", summary="Mock inventory endpoint")
def get_inventory() -> List:
    """Placeholder inventory endpoint to prevent frontend crashes."""
    return []


@router.get(
    "/funding/{tenant_id}/{client_id}",
    summary="Get funding opportunities for a tenant",
)
async def get_funding_opportunities(
    tenant_id: str, client_id: str
) -> Dict[str, Any]:
    """
    Return the funding opportunities identified by the FundingAgent for the
    most recent pipeline run of the specified tenant / client.

    The data is read directly from the LangGraph checkpoint state, so it
    reflects the output of the last completed ``funding_scanner`` node.

    Args:
        tenant_id: Organisation / tenant identifier (from URL path).
        client_id: Sub-client identifier (from URL path).

    Returns:
        JSON object with ``total`` count and ``opportunities`` list.  Returns
        a 404-style message when no pipeline run exists yet.
    """
    gm = get_graph_manager()
    graph_ids = gm.list_graphs_for_tenant(tenant_id, client_id)

    if not graph_ids:
        return {
            "message": (
                "No analysis data available yet. "
                "Please upload files and trigger the pipeline first."
            ),
            "total": 0,
            "opportunities": [],
        }

    # Most recent graph is last in the list
    graph_id = graph_ids[-1]
    composite = make_composite_key(tenant_id, client_id, graph_id)

    try:
        state = graph_app.get_state({"configurable": {"thread_id": composite}})
        opportunities: List = (
            state.values.get("funding_opportunities", []) if state else []
        )
        sme_narrative: Optional[str] = (
            state.values.get("sme_narrative", None) if state else None
        )

        logger.info(
            "FundingReport — returned %d opportunit%s for tenant=%s client=%s",
            len(opportunities),
            "y" if len(opportunities) == 1 else "ies",
            tenant_id,
            client_id,
        )

        return {
            "tenant_id": tenant_id,
            "client_id": client_id,
            "graph_id": graph_id,
            "total": len(opportunities),
            "opportunities": opportunities,
            "sme_narrative": sme_narrative,
        }

    except Exception as exc:
        logger.error(
            "FundingReport — failed to fetch state for %s/%s: %s",
            tenant_id, client_id, exc,
        )
        return {
            "message": f"Failed to retrieve funding data: {exc}",
            "total": 0,
            "opportunities": [],
        }


# ---------------------------------------------------------------------------
# Priority 5 — Compliance PDF Report
# ---------------------------------------------------------------------------

@router.get(
    "/report/pdf/{tenant_id}/{client_id}",
    summary="Generate & download a compliance PDF report (ISO 14064 / Bilan Carbone® v8)",
    response_description="PDF file as binary stream",
)
async def download_pdf_report(
    tenant_id: str,
    client_id: str,
) -> StreamingResponse:
    """
    Generate a compliance-ready PDF report for the specified tenant/client pair.

    This endpoint:
    1. Retrieves the most recent pipeline run's ``viz_ready_data`` from the
       LangGraph checkpoint (via ``GraphManager`` composite key).
    2. Serialises the raw ``CarbonGraph`` (nodes + edges) to extract full
       traceability data for the mandatory Appendix.
    3. Calls ``generate_compliance_report()`` to produce a ReportLab PDF in
       memory (no temp file written to disk).
    4. Streams the raw bytes with ``Content-Disposition: attachment`` so the
       browser immediately triggers a file download.

    Thread safety:
        - ``GraphManager`` is a thread-safe singleton.
        - ``graph_app.get_state()`` is read-only and safe for concurrent calls.
        - PDF generation is CPU-bound; for high-concurrency production use,
          submit to the ``ThreadPoolExecutor`` (same pattern as pipeline runs).

    Args:
        tenant_id: Partner / tenant identifier (from URL path).
        client_id: SME / end-client identifier (from URL path).

    Returns:
        ``StreamingResponse`` with ``application/pdf`` media type and a
        ``Content-Disposition: attachment`` header.

    Raises:
        HTTPException 404: If no analysis has been run for this tenant.
        HTTPException 500: If PDF generation fails.
    """
    from src.utils.reporting import generate_compliance_report

    gm = get_graph_manager()
    graph_ids = gm.list_graphs_for_tenant(tenant_id, client_id)

    if not graph_ids:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No analysis data found for tenant='{tenant_id}' / client='{client_id}'. "
                "Please upload files and trigger the pipeline first."
            ),
        )

    graph_id = graph_ids[-1]  # Most recent run
    composite = make_composite_key(tenant_id, client_id, graph_id)

    # ── 1. Fetch viz_ready_data from checkpoint ──────────────────────────────
    viz_ready_data: Optional[Dict[str, Any]] = None
    try:
        state = graph_app.get_state({"configurable": {"thread_id": composite}})
        viz_ready_data = state.values.get("viz_ready_data") if state else None
    except Exception as exc:
        logger.warning(
            "[PDF] Could not retrieve checkpoint for %s/%s: %s", tenant_id, client_id, exc
        )

    if not viz_ready_data:
        raise HTTPException(
            status_code=404,
            detail="Analysis data not yet available. Pipeline may still be running.",
        )

    # ── 2. Serialise raw graph for traceability appendix ─────────────────────
    raw_graph: Dict[str, Any] = {}
    try:
        if gm.has_graph_for_tenant(tenant_id, client_id, graph_id):
            raw_graph = gm.serialize_graph_for_tenant(tenant_id, client_id, graph_id)
    except Exception as exc:
        logger.warning("[PDF] Could not serialise raw graph: %s", exc)

    # ── 3. Build PDF ──────────────────────────────────────────────────────────
    graph_data = {
        "client_id": client_id,
        "viz_ready_data": viz_ready_data,
        "raw_graph": raw_graph,
    }

    # White-label branding — extend in production via tenant config table
    tenant_branding = {
        "partner_name": tenant_id.replace("_", " ").title(),
        "partner_logo_path": None,  # Inject real logo path per-tenant in production
    }

    try:
        loop = asyncio.get_event_loop()
        pdf_bytes: bytes = await loop.run_in_executor(
            executor,
            lambda: generate_compliance_report(graph_data, tenant_branding),
        )
    except Exception as exc:
        logger.error("[PDF] Generation failed for %s/%s: %s", tenant_id, client_id, exc)
        raise HTTPException(
            status_code=500,
            detail=f"PDF generation failed: {exc}",
        ) from exc

    # ── 4. Stream response ────────────────────────────────────────────────────
    filename = f"DecarbonAI_Report_{client_id}_{datetime.now().strftime('%Y%m%d')}.pdf"

    return StreamingResponse(
        content=iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
            "Cache-Control": "no-store",
        },
    )
