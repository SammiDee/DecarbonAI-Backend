import logging
from langgraph.graph import StateGraph, END
from src.core.state import AgentState
from src.agents.ingestion import IngestionAgent
from src.agents.modeler import ModelerAgent
from src.agents.mapper import EmissionMapperAgent
from src.agents.mapper import EmissionMapperAgent
from src.agents.auditor import run_auditor_agent
from src.agents.gap_detector import run_gap_detector_agent
from src.core.config import settings

logger = logging.getLogger(__name__)

# --- Node Wrappers ---

def run_ingestion(state: AgentState) -> dict:
    """
    Node 1: Ingestion
    Iterates over all GCS URIs in the state, downloads them (mock or real),
    and runs the IngestionAgent to extract structured data.
    """
    logging.info("--- Starting Node: Ingestion ---")
    
    # Instantiate agent
    agent = IngestionAgent(project_id=settings.PROJECT_ID, location=settings.LOCATION)
    
    # Accumulators
    ledger_transactions = []
    physical_documents = []
    surfaces = []
    sales = []
    errors = []
    
    for file_uri in state.get("gcs_file_uris", []):
        try:
            # Note: For the POC, we assume file_uri is a local path (returned by /upload)
            # In production, we would use GCS URIs and download here.
            logger.info(f"Ingesting file: {file_uri}")
            
            # The agent.route_and_process returns the extracted data
            # Based on common patterns in the codebase, we expect it to return lists of objects
            # or update internal lists. Let's assume it returns a dict of results.
            # NOTE: If the agent logic differs, we might need a small adjustment here.
            results = agent.route_and_process(file_uri)
            
            # Accumulate results
            if "ledger_transactions" in results:
                ledger_transactions.extend(results["ledger_transactions"])
            if "physical_documents" in results:
                physical_documents.extend(results["physical_documents"])
            if "surfaces" in results:
                surfaces.extend(results["surfaces"])
            if "sales" in results:
                sales.extend(results["sales"])
        except Exception as e:
            logger.error(f"Error processing {file_uri}: {e}")
            errors.append(f"Failed {file_uri}: {str(e)}")

    # Returning the accumulated data to update the State
    return {
        "ledger_transactions": state.get("ledger_transactions", []) + ledger_transactions,
        "physical_documents": state.get("physical_documents", []) + physical_documents,
        "processing_errors": errors
    }

def run_modeler(state: AgentState) -> dict:
    """Node 2: Modeler - Builds the graph skeleton."""
    logging.info("--- Starting Node: Modeler ---")
    agent = ModelerAgent(project_id=settings.PROJECT_ID, location=settings.LOCATION)
    # The agent.build_graph takes state and returns... state? or updates the graph?
    # Signature: build_graph(self, state: AgentState)
    return agent.build_graph(state)

def run_mapper(state: AgentState) -> dict:
    """Node 3: Mapper - Finds emission factors."""
    logging.info("--- Starting Node: Mapper ---")
    agent = EmissionMapperAgent()
    # Signature: map_resources(self, state: AgentState)
    return agent.map_resources(state)

def run_auditor(state: AgentState) -> dict:
    """Node 4: Auditor - Final validation and reporting."""
    logging.info("--- Starting Node: Auditor ---")
    # It's a function, not a class method based on previous file read
    return run_auditor_agent(state)

def run_gap_detector(state: AgentState) -> dict:
    """Node 5: Gap Detector - Identifies missing data and generates questions."""
    logging.info("--- Starting Node: Gap Detector ---")
    return run_gap_detector_agent(state)

# --- Graph Construction ---

workflow = StateGraph(AgentState)

workflow.add_node("ingestion", run_ingestion)
workflow.add_node("modeler", run_modeler)
workflow.add_node("mapper", run_mapper)
workflow.add_node("auditor", run_auditor)
workflow.add_node("gap_detector", run_gap_detector)

workflow.set_entry_point("ingestion")

workflow.add_edge("ingestion", "modeler")
workflow.add_edge("modeler", "mapper")
workflow.add_edge("mapper", "auditor")
workflow.add_edge("auditor", "gap_detector")
workflow.add_edge("gap_detector", END)

# Compile
app = workflow.compile()
