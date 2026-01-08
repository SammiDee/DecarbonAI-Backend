import shutil
import uuid
import os
import json
from typing import List, Dict, Any
from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks
from pydantic import BaseModel

from src.core.workflow import app as graph_app
from src.core.gcp import upload_to_gcs
# We import AgentState to know keys, but result is a dict
from src.domain.viz_schemas import AuditorOutput, SankeyData

router = APIRouter()

# --- Persistent State (POC) ---
STATE_FILE = "data/latest_state.json"
LATEST_STATE: Dict[str, Any] = {"status": "idle"}

def save_state():
    try:
        os.makedirs("data", exist_ok=True)
        # Handle Pydantic and NetworkX serialization
        state_copy = {}
        for k, v in LATEST_STATE.items():
            if hasattr(v, "model_dump"):
                state_copy[k] = v.model_dump()
            elif k == "graph_snapshot" and v is not None:
                import networkx as nx
                if hasattr(v, "nodes"):
                    # Create a copy for serialization
                    g_copy = v.copy()
                    # Convert all node 'data' to dicts
                    for n, data in g_copy.nodes(data=True):
                        if "data" in data and hasattr(data["data"], "model_dump"):
                            data["data"] = data["data"].model_dump()
                    state_copy[k] = nx.node_link_data(g_copy)
                else:
                    state_copy[k] = v
            else:
                state_copy[k] = v
        
        with open(STATE_FILE, "w") as f:
            json.dump(state_copy, f, default=str)
    except Exception as e:
        print(f"Error saving state: {e}")

def load_state():
    global LATEST_STATE
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                LATEST_STATE = json.load(f)
                # Note: graph_snapshot remains a dict here, which is fine for raw graph route
                # but might need conversion for graph_app.invoke if we were resuming.
                # For this POC, we mainly persistence for visualization.
        except Exception as e:
            print(f"Error loading state: {e}")

# Initial load
load_state()

class TriggerRequest(BaseModel):
    file_uris: List[str]

@router.post("/upload", summary="Upload a file to ingestion area")
async def upload_document(file: UploadFile = File(...)):
    """
    Uploads a file (PDF, CSV, etc.) to a temporary area (or GCS).
    Returns the URI to be used in /trigger.
    """
    try:
        # Create temp directory if not exists
        os.makedirs("/tmp/decarbonai_uploads", exist_ok=True)
        
        file_id = str(uuid.uuid4())
        safe_filename = f"{file_id}_{file.filename}"
        local_path = f"/tmp/decarbonai_uploads/{safe_filename}"
        
        with open(local_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        # In a real env, we would upload to GCS here:
        # gcs_uri = upload_to_gcs(local_path, f"uploads/{safe_filename}")
        
        # For now, we return the local path as the URI, expecting IngestionAgent to handle it
        # (or we assume we are in a mode where local paths work)
        return {
            "file_id": file_id,
            "filename": file.filename,
            "uri": local_path  # Using local path as URI for POC convenience
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def run_pipeline_task(initial_state: Dict[str, Any]):
    global LATEST_STATE
    try:
        LATEST_STATE["status"] = "processing"
        save_state()
        
        # Run the graph
        result = graph_app.invoke(initial_state)
        
        # Update global state with results
        LATEST_STATE.update(result)
        LATEST_STATE["status"] = "completed"
        save_state()
    except Exception as e:
        print(f"Background Pipeline failed: {e}")
        LATEST_STATE["status"] = "failed"
        LATEST_STATE["error"] = str(e)
        save_state()

@router.post("/trigger", summary="Run the analysis pipeline")
async def trigger_pipeline(request: TriggerRequest, background_tasks: BackgroundTasks):
    """
    Triggers the LangGraph workflow in the background.
    """
    global LATEST_STATE
    
    # Initialize initial state for the graph
    initial_state = {
        "gcs_file_uris": request.file_uris,
        "ledger_transactions": [],
        "physical_documents": [],
        "surfaces": [],
        "sales": [],
        "processing_errors": [],
        "graph_snapshot": None,
        "viz_ready_data": None
    }
    
    # Reset status
    LATEST_STATE = {"status": "processing", "processed_files": len(request.file_uris)}
    save_state()
    
    # Add to background tasks
    background_tasks.add_task(run_pipeline_task, initial_state)
    
    return {
        "status": "started",
        "message": "Analysis started in background. Check /api/status for progress."
    }

@router.get("/status")
def get_status():
    """
    Returns the current status of the background analysis.
    """
    return {
        "status": LATEST_STATE.get("status", "idle"),
        "processed_files": LATEST_STATE.get("processed_files", 0),
        "error": LATEST_STATE.get("error")
    }

@router.get("/graph/visualize")
def get_graph_data():
    """
    Returns the visualization data or the current processing status.
    """
    # ALWAYS check status first
    current_status = LATEST_STATE.get("status", "idle")
    if current_status == "processing":
        return {
            "status": "processing",
            "message": "Analysis in progress..."
        }
        
    data = LATEST_STATE.get("viz_ready_data")
    if not data:
        return {
            "status": current_status,
            "message": "No analysis data available."
        }
    return data

@router.get("/graph/raw")
def get_raw_graph():
    """
    Returns the full serialized graph (Nodes & Edges) or status.
    """
    current_status = LATEST_STATE.get("status", "idle")
    if current_status == "processing":
        return {
            "status": "processing",
            "message": "Graph is being built..."
        }

    snapshot = LATEST_STATE.get("graph_snapshot")
    if not snapshot:
        return {
            "status": current_status,
            "message": "No graph available."
        }
    
    # Re-wrap to use the serialize method
    from src.core.graph import CarbonGraph
    import networkx as nx
    gw = CarbonGraph()
    
    if isinstance(snapshot, dict):
        # It was loaded from JSON (persistence)
        gw._graph = nx.node_link_graph(snapshot)
    else:
        # It is a fresh NetworkX object in memory
        gw._graph = snapshot
        
    return gw.serialize()

@router.get("/audit/csv")
def get_audit_csv():
    """
    Returns the generated audit pack CSV.
    """
    csv_path = "data/audit_pack.csv"
    if not os.path.exists(csv_path):
        raise HTTPException(status_code=404, detail="Audit CSV not found. Run /trigger first.")
    
    from fastapi.responses import FileResponse
    return FileResponse(csv_path, media_type="text/csv", filename="audit_pack.csv")

@router.get("/gaps")
def get_gaps():
    """
    Returns data gaps identified in the analysis.
    """
    current_status = LATEST_STATE.get("status", "idle")
    if current_status == "processing":
        return {
            "total_gaps": 0,
            "critical_count": 0,
            "gaps": [],
            "status": "processing"
        }

    gap_reports = LATEST_STATE.get("gap_reports", [])
    
    # Calculate summary stats
    total_gaps = len(gap_reports)
    critical_count = sum(1 for g in gap_reports if g.get("severity") == "CRITICAL")
    
    # Format for frontend summary list (lightweight)
    gaps_summary = []
    for report in gap_reports:
        # Check if it has proposals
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
            "smart_proposal": report.get("smart_proposal")
        })

    return {
        "total_gaps": total_gaps,
        "critical_count": critical_count,
        "gaps": gaps_summary
    }

@router.get("/gaps/{process_id}")
def get_gap_detail(process_id: str):
    """
    Returns full details for a specific gap, including smart proposals.
    """
    gap_reports = LATEST_STATE.get("gap_reports", [])
    
    # Find the report
    report = next((r for r in gap_reports if r.get("process_id") == process_id), None)
    
    if not report:
        raise HTTPException(status_code=404, detail="Gap report not found for this process")
        
    return report

class ValidationRequest(BaseModel):
    action: str  # confirm, adjust, skip
    validated_proposals: List[Dict[str, Any]] = []

@router.post("/gaps/{process_id}/validate")
def validate_gap_proposal(process_id: str, request: ValidationRequest):
    """
    Validates the proposals and updates the graph (Mock/Stub for POC).
    In a real implementation, this would:
    1. Update the 'graph_snapshot' in LATEST_STATE
    2. Rerun the Auditor to update calculations
    """
    global LATEST_STATE
    
    # 1. Check if we have the report
    gap_reports = LATEST_STATE.get("gap_reports", [])
    report = next((r for r in gap_reports if r.get("process_id") == process_id), None)
    
    if not report:
        raise HTTPException(status_code=404, detail="Gap report not found")
    
    # 2. Inject Nodes/Edges into Graph Snapshot
    graph_snapshot = LATEST_STATE.get("graph_snapshot")
    if not graph_snapshot:
         raise HTTPException(status_code=500, detail="Graph snapshot not found in state")

    from src.core.graph import CarbonGraph
    from src.domain.graph_schema import ResourceNode, FlowEdge
    import networkx as nx
    
    # Reconstitute the graph object
    gw = CarbonGraph()
    if isinstance(graph_snapshot, dict):
        gw._graph = nx.node_link_graph(graph_snapshot)
    else:
        gw._graph = graph_snapshot

    new_nodes_created = []
    
    # Find the actual ProcessNode in the graph by its name
    process_name = report.get("process_name", "")
    target_process_node_id = None
    
    for node_id, attrs in gw._graph.nodes(data=True):
        node_data = attrs.get("data")
        if attrs.get("type") == "ProcessNode" and node_data:
            if hasattr(node_data, "label") and node_data.label == process_name:
                target_process_node_id = node_id
                break
            elif isinstance(node_data, dict) and node_data.get("label") == process_name:
                target_process_node_id = node_id
                break
    
    if not target_process_node_id:
        raise HTTPException(status_code=404, detail=f"ProcessNode '{process_name}' not found in graph")

    # Process validations
    if request.action == "confirm" or request.action == "edit":
        for proposal in request.validated_proposals:
             # Create Resource Node logic matches `MapperAgent` but manual here
             resource_name = proposal.get("resource", "Unknown Resource")
             quantity = float(proposal.get("quantity", 0))
             unit = proposal.get("unit", "")
             
             new_id = str(uuid.uuid4())
             res_node = ResourceNode(
                 id=new_id,
                 label=resource_name,
                 type="RESOURCE",
                 properties={
                     "inferred": True,
                     "source": "GAP_RESOLUTION",
                     "original_gap_process": process_name
                 }
             )
             
             # Add Node
             gw.add_node(res_node)
             new_nodes_created.append(res_node)
             
             # Add Edge to Process
             edge = FlowEdge(
                 source=new_id,
                 target=target_process_node_id,
                 type="CONSUMES",
                 quantity=quantity,
                 unit=unit,
                 properties={"inferred": True}
             )
             gw.add_edge(edge)
             print(f"Injected {resource_name} ({quantity} {unit}) -> {process_name} ({target_process_node_id})")

    # 3. Re-run Auditor to update State
    from src.agents.auditor import run_auditor_agent
    
    # We create a temporary state wrapper for the Auditor
    # It expects "graph_snapshot"
    temp_state = {"graph_snapshot": gw._graph}
    audited_state = run_auditor_agent(temp_state)
    
    # 4. Merge results back to Global State
    LATEST_STATE["graph_snapshot"] = audited_state["graph_snapshot"]
    LATEST_STATE["viz_ready_data"] = audited_state["viz_ready_data"]
    LATEST_STATE["audit_status"] = audited_state.get("audit_status") # if available
    
    # Remove the gap report
    LATEST_STATE["gap_reports"] = [r for r in gap_reports if r.get("process_id") != process_id]
    
    save_state()
    
    return {
        "success": True,
        "message": "Données validées, graphe mis à jour et émissions recalculées.",
        "graph_updated": True,
        "new_nodes": [n.label for n in new_nodes_created]
    }

@router.post("/gaps/{process_id}/upload-proof")
async def upload_gap_proof(process_id: str, file: UploadFile = File(...)):
    """
    Uploads a proof document for a gap.
    """
    # Just mock success for UX flow
    return {
        "success": True, 
        "message": f"Fichier {file.filename} reçu et analysé.",
        "data_quality_upgrade": {
            "from": "AI_ESTIMATE", 
            "to": "PHYSICAL_PROOF"
        }
    }

class ChatRequest(BaseModel):
    message: str

@router.post("/chat")
async def chat_with_analyst(request: ChatRequest):
    """
    Interacts with the AI Analyst based on the current audit data.
    """
    from src.agents.analyst import run_analyst_agent
    
    # We pass the LATEST_STATE for context
    if not LATEST_STATE:
        return {"answer": "I don't have any audit data yet. Please upload a file first.", "suggested_viz": None}
    
    response = run_analyst_agent(LATEST_STATE, request.message)
    return response

@router.get("/viz/sankey", response_model=SankeyData)
def get_sankey():
    """
    Specific endpoint for Sankey data (subset of visualize).
    """
    data = LATEST_STATE.get("viz_ready_data")
    if not data or not isinstance(data, dict):
        # data might be AuditorOutput object or dict depending on how Auditor returns it
        raise HTTPException(status_code=404, detail="No data available.")
    
    # Handle dict vs Object
    if hasattr(data, "sankey_data"):
        return data.sankey_data
    elif "sankey_data" in data:
        return data["sankey_data"]
    
    raise HTTPException(status_code=500, detail="Invalid data format stored.")

@router.post("/reset")
def reset_state():
    """
    Resets the application state and deletes the persistence file.
    """
    global LATEST_STATE
    # Reset to base idle state
    LATEST_STATE = {"status": "idle"}
    if os.path.exists(STATE_FILE):
        try:
            os.remove(STATE_FILE)
        except Exception as e:
            print(f"Error deleting state file: {e}")
            
    # Also clean up any mock CSV or internal results if they are in data/
    # (Though STATE_FILE is the main one)
    return {"message": "State reset successfully"}

@router.get("/inventory")
def get_inventory():
    """
    Mock inventory endpoint to prevent frontend crash.
    """
    # Frontend expects an array to reduce()
    return []

