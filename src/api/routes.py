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
    Returns data gaps identified in the audit.
    Mocking for now to match frontend expected structure.
    """
    return {
        "total_gaps": 0,
        "critical_count": 0,
        "gaps": []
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
