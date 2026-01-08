import logging
import sys
import os
import json
import pickle

# Ensure project root is in path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.state import AgentState
from src.core.graph import CarbonGraph
from src.agents.ingestion import IngestionAgent
from src.agents.modeler import ModelerAgent as FluxBuilderAgent
from src.agents.mapper import EmissionMapperAgent
from src.agents.auditor import run_auditor_agent
from src.agents.analyst import run_analyst_agent

# Setup Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("BouttemyPipeline")

def run_pipeline():
    logger.info("🚀 Starting Bouttemy Endives Pipeline...")
    
    # 1. Initialize State
    state: AgentState = {
        "ingested_data": {},
        "graph_snapshot": None,
        "viz_ready_data": None
    }
    
    # Files
    ledger_file = os.path.abspath("data/bouttemy_ledger.csv")
    if not os.path.exists(ledger_file):
        logger.error(f"❌ Input file not found: {ledger_file}")
        return

    # ---------------------------------------------------------
    # STEP 1: INGESTION
    # ---------------------------------------------------------
    logger.info("--- 📥 STEP 1: INGESTION ---")
    ingest_agent = IngestionAgent()
    ingested_results = ingest_agent.route_and_process(ledger_file)
    
    # Merging into state (simple dictionary merge for now)
    state["ingested_data"].update(ingested_results)
    
    ledger_tx = state["ingested_data"].get("ledger_transactions", [])
    logger.info(f"✅ CSV Ingestion complete. Found {len(ledger_tx)} transactions.")

    # 1.5 Ingest Mock PDFs
    mock_dir = "data/input_mocks"
    if os.path.exists(mock_dir):
        pdf_files = [f for f in os.listdir(mock_dir) if f.lower().endswith(".pdf")]
        logger.info(f"📂 Found {len(pdf_files)} PDF files in {mock_dir}. Processing...")
        
        for pdf_file in pdf_files:
            full_path = os.path.join(mock_dir, pdf_file)
            try:
                # Reuse agent
                pdf_results = ingest_agent.route_and_process(full_path)
                
                # Merge into state lists
                for key, items in pdf_results.items():
                    if key not in state["ingested_data"]:
                        state["ingested_data"][key] = []
                    state["ingested_data"][key].extend(items)
                    
            except Exception as e:
                logger.error(f"Failed to ingest {pdf_file}: {e}")
                
        logger.info("✅ PDF Ingestion complete.")
    else:
        logger.warning(f"⚠️ Mock dir {mock_dir} not found.")

    # ---------------------------------------------------------
    # STEP 2: MODELER (Flux Builder)
    # ---------------------------------------------------------
    logger.info("--- 🏗️ STEP 2: MODELER ---")
    modeler = FluxBuilderAgent()
    state = modeler.build_graph(state)
    
    graph = state["graph_snapshot"]
    logger.info(f"DEBUG: Graph type is {type(graph)}")
    # Check if graph is CarbonGraph wrapper or raw nx.DiGraph
    # Note: nx.DiGraph has a 'graph' attribute (dict), so hasattr(..., 'graph') is ambiguous.
    graph = state["graph_snapshot"]
    logger.info(f"DEBUG: Graph type is {type(graph)}")
    
    # Robust check:
    # 1. If it acts like a graph (has .nodes), use it. (Covers raw networkx.DiGraph)
    # 2. If it wraps a graph (has .graph which has .nodes), unwraps it. (Covers CarbonGraph)
    if hasattr(graph, "nodes"):
         nx_graph = graph
    elif hasattr(graph, "graph") and hasattr(graph.graph, "nodes"):
         nx_graph = graph.graph
    else:
         # Fallback
         nx_graph = graph
        
    res_nodes = [n for n, d in nx_graph.nodes(data=True) if d.get("type") == "ResourceNode"]
    logger.info(f"✅ Modeler complete. Graph has {nx_graph.number_of_nodes()} nodes.")
    logger.info(f"   Resource Nodes identified: {len(res_nodes)}")
    for r in res_nodes[:5]:
        logger.info(f"   - {nx_graph.nodes[r]['data'].label}")

    # ---------------------------------------------------------
    # STEP 3: MAPPER (Emission Linking)
    # ---------------------------------------------------------
    logger.info("--- 🔗 STEP 3: ID MAPPER ---")
    mapper = EmissionMapperAgent()
    state = mapper.map_resources(state)
    
    
    cg_check._graph = state["graph_snapshot"]
    unmapped = cg_check.find_unmapped_resources()
    
    logger.info(f"✅ Mapping complete. Unmapped resources remaining: {len(unmapped)}")
    if unmapped:
        logger.warning(f"   Unmapped: {[u.label for u in unmapped]}")

    # ---------------------------------------------------------
    # STEP 3.5: GAP DETECTOR
    # ---------------------------------------------------------
    from src.agents.gap_detector import run_gap_detector_agent
    logger.info("--- 🕵️ STEP 3.5: GAP DETECTOR ---")
    state = run_gap_detector_agent(state)
    logger.info(f"✅ Gap Detection complete. Found {len(state.get('gap_reports', []))} gaps.")

    # ---------------------------------------------------------
    # STEP 4: AUDITOR (Calc & Viz)
    # ---------------------------------------------------------
    logger.info("--- 📐 STEP 4: AUDITOR ---")
    state = run_auditor_agent(state)
    
    viz_data = state.get("viz_ready_data")
    if viz_data and viz_data.get("audit_status"):
        logger.info(f"✅ Auditor complete. Status: {viz_data['audit_status']}")
        # Save output
        with open("data/bouttemy_audit_output.json", "w") as f:
            json.dump(viz_data, f, indent=2)
        logger.info("   Saved JSON to data/bouttemy_audit_output.json")
    else:
        logger.error("❌ Auditor returned no data.")

    # ---------------------------------------------------------
    # STEP 5: ANALYST (Chat)
    # ---------------------------------------------------------
    logger.info("--- 🧠 STEP 5: ANALYST ---")
    query = "Quelles sont mes principales sources d'émissions et comment les réduire ?"
    response = run_analyst_agent(state, query)
    
    logger.info(f"❓ User Query: {query}")
    logger.info(f"💬 Analyst Answer: {response.get('answer')}")

    # ---------------------------------------------------------
    # SAVE GRAPH SNAPSHOT (for visualization)
    # ---------------------------------------------------------
    graph_path = "data/graph_snapshot.pkl"
    with open(graph_path, "wb") as f:
        pickle.dump(state["graph_snapshot"], f)
    logger.info(f"💾 Graph snapshot saved to {graph_path}")

    logger.info("🏁 Pipeline Finished Successfully.")

    # --- SAVE TO LATEST_STATE FOR API ---
    try:
        import networkx as nx
        final_output = {
            "status": "completed",
            "processed_files": 1,
            "ingested_data": state.get("ingested_data"),
            "viz_ready_data": state.get("viz_ready_data"),
            "audit_status": state.get("viz_ready_data", {}).get("audit_status", "UNKNOWN"),
            # We need to extract gaps if they exist in state, but pipeline currently doesn't run GapDetector?
            # Creating empty or retrieving if exists.
            "gap_reports": state.get("gap_reports", []) 
        }
        
        # Serialize Graph
        g_obj = state["graph_snapshot"]
        if hasattr(g_obj, "_graph"): # CarbonGraph wrapper
            g_obj = g_obj._graph
        
        final_output["graph_snapshot"] = nx.node_link_data(g_obj)

        with open("data/latest_state.json", "w") as f:
            json.dump(final_output, f, default=str, indent=2)
        logger.info("✅ Saved full state to data/latest_state.json for API.")
    except Exception as e:
        logger.error(f"Failed to save latest_state.json: {e}")
    
    return state  # Return for programmatic access

def main():
    """Entry point for the pipeline."""
    return run_pipeline()

if __name__ == "__main__":
    main()
