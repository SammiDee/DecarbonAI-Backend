#!/usr/bin/env python3
"""
Bouttemy Endives Pipeline - Updated for New Architecture

Uses:
- GraphManager singleton for graph management
- create_initial_state for state initialization  
- MCP-based ingestion
- Parallel-ready workflow structure

Run: uv run python scripts/run_bouttemy_pipeline.py
"""
import logging
import sys
import os
import json

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.state import AgentState, create_initial_state
from src.core.graph import CarbonGraph
from src.core.graph_manager import GraphManager, get_graph_manager
from src.agents.ingestion import IngestionAgent
from src.agents.modeler import ModelerAgent
from src.agents.mapper import EmissionMapperAgent
from src.agents.auditor import run_auditor_agent
from src.agents.gap_detector import run_gap_detector_agent
from src.core.mcp import LocalFileMCPProvider

# Setup Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("BouttemyPipeline")


def run_pipeline():
    logger.info("🚀 Starting Bouttemy Endives Pipeline (New Architecture)...")
    
    # Initialize GraphManager and create a new graph
    gm = get_graph_manager()
    graph_id = gm.create_graph()
    logger.info(f"📊 Created graph with ID: {graph_id[:8]}...")
    
    # Collect file URIs
    file_uris = []
    ledger_file = os.path.abspath("data/bouttemy_ledger.csv")
    if os.path.exists(ledger_file):
        file_uris.append(ledger_file)
    else:
        logger.error(f"❌ Input file not found: {ledger_file}")
        return None
    
    # Add mock PDFs
    mock_dir = "data/input_mocks"
    if os.path.exists(mock_dir):
        pdf_files = [
            os.path.abspath(os.path.join(mock_dir, f)) 
            for f in os.listdir(mock_dir) 
            if f.lower().endswith(".pdf")
        ]
        file_uris.extend(pdf_files)
        logger.info(f"📂 Found {len(pdf_files)} PDF files in {mock_dir}")
    
    # Create initial state using the new architecture
    state: AgentState = create_initial_state(file_uris, graph_id, tenant_id="default", client_id="default")
    logger.info(f"✅ State initialized with {len(file_uris)} files")
    
    # ---------------------------------------------------------
    # STEP 1: INGESTION (Using MCP)
    # ---------------------------------------------------------
    logger.info("--- 📥 STEP 1: INGESTION ---")
    
    # Create MCP provider for local files
    mcp_provider = LocalFileMCPProvider(base_path=".")
    ingest_agent = IngestionAgent(mcp_provider=mcp_provider)
    
    all_transactions = []
    all_physical_docs = []
    all_surfaces = []
    all_sales = []
    
    for file_uri in file_uris:
        try:
            results = ingest_agent.route_and_process(file_uri)
            all_transactions.extend(results.get("ledger_transactions", []))
            all_physical_docs.extend(results.get("physical_documents", []))
            all_surfaces.extend(results.get("surfaces", []))
            all_sales.extend(results.get("sales", []))
            logger.info(f"  ✅ Processed: {os.path.basename(file_uri)}")
        except Exception as e:
            logger.error(f"  ❌ Failed to process {file_uri}: {e}")
            state["processing_errors"].append(f"{file_uri}: {str(e)}")
    
    # Update state with ingested data (keep as objects for modeler)
    state["ledger_transactions"] = all_transactions
    state["physical_documents"] = all_physical_docs
    state["surfaces"] = all_surfaces
    state["sales"] = all_sales
    
    logger.info(f"✅ Ingestion complete:")
    logger.info(f"   - Transactions: {len(all_transactions)}")
    logger.info(f"   - Physical Documents: {len(all_physical_docs)}")
    logger.info(f"   - Surfaces: {len(all_surfaces)}")
    logger.info(f"   - Sales: {len(all_sales)}")

    # ---------------------------------------------------------
    # STEP 2: MODELER (Flux Builder)
    # ---------------------------------------------------------
    logger.info("--- 🏗️ STEP 2: MODELER ---")
    modeler = ModelerAgent()
    
    # The modeler now uses GraphManager internally
    modeler_result = modeler.build_graph(state)
    
    # Merge results back to state
    state.update(modeler_result)
    
    # Get graph for inspection
    graph_wrapper = gm.get_graph_for_tenant("default", "default", graph_id)
    res_nodes = [n for n, d in graph_wrapper._graph.nodes(data=True) if d.get("type") == "ResourceNode"]
    
    logger.info(f"✅ Modeler complete. Graph has {graph_wrapper._graph.number_of_nodes()} nodes.")
    logger.info(f"   ResourceNodes: {len(res_nodes)}")
    for r in res_nodes[:5]:
        node_data = graph_wrapper._graph.nodes[r].get("data")
        label = node_data.label if hasattr(node_data, "label") else node_data.get("label", str(r))
        logger.info(f"   - {label}")

    # ---------------------------------------------------------
    # STEP 3: MAPPER (Emission Linking)
    # ---------------------------------------------------------
    logger.info("--- 🔗 STEP 3: MAPPER ---")
    mapper = EmissionMapperAgent()
    
    # Mapper also uses GraphManager internally
    mapper_result = mapper.map_resources(state)
    state.update(mapper_result)
    
    # Check unmapped resources
    unmapped = graph_wrapper.find_unmapped_resources()
    logger.info(f"✅ Mapping complete. Unmapped resources remaining: {len(unmapped)}")
    if unmapped:
        for u in unmapped[:5]:
            logger.warning(f"   ⚠️ Unmapped: {u.label}")

    # ---------------------------------------------------------
    # STEP 3.5: GAP DETECTOR
    # ---------------------------------------------------------
    logger.info("--- 🕵️ STEP 3.5: GAP DETECTOR ---")
    gap_result = run_gap_detector_agent(state)
    state.update(gap_result)
    
    gap_reports = state.get("gap_reports", [])
    logger.info(f"✅ Gap Detection complete. Found {len(gap_reports)} gaps.")
    for gap in gap_reports[:3]:
        logger.info(f"   - {gap.get('process_name')}: {gap.get('severity')} (coverage: {gap.get('coverage_score', 0):.2f})")

    # ---------------------------------------------------------
    # STEP 4: AUDITOR (Calc & Viz)
    # ---------------------------------------------------------
    logger.info("--- 📐 STEP 4: AUDITOR ---")
    auditor_result = run_auditor_agent(state)
    state.update(auditor_result)
    
    viz_data = state.get("viz_ready_data")
    if viz_data and isinstance(viz_data, dict) and viz_data.get("audit_status"):
        logger.info(f"✅ Auditor complete. Status: {viz_data['audit_status']}")
        
        # Save output
        with open("data/bouttemy_audit_output.json", "w") as f:
            json.dump(viz_data, f, indent=2, default=str)
        logger.info("   Saved JSON to data/bouttemy_audit_output.json")
    else:
        logger.warning("⚠️ Auditor returned incomplete or no data.")

    # Save audit CSV
    import pandas as pd
    csv_path = "data/audit_pack.csv"
    if os.path.exists(csv_path):
        logger.info(f"   Audit Pack CSV available at: {csv_path}")

    # ---------------------------------------------------------
    # STEP 5: ANALYST (Chat) - Optional Demo
    # ---------------------------------------------------------
    logger.info("--- 🧠 STEP 5: ANALYST ---")
    try:
        from src.agents.analyst import run_analyst_agent
        query = "Quelles sont mes principales sources d'émissions et comment les réduire ?"
        response = run_analyst_agent(state, query)
        
        logger.info(f"❓ User Query: {query}")
        logger.info(f"💬 Analyst Answer: {response.get('answer', 'No answer')[:200]}...")
    except Exception as e:
        logger.warning(f"⚠️ Analyst step skipped: {e}")

    # ---------------------------------------------------------
    # SAVE FINAL STATE
    # ---------------------------------------------------------
    logger.info("--- 💾 SAVING RESULTS ---")
    
    # Serialize the graph
    graph_data = gm.serialize_graph_for_tenant("default", "default", graph_id)
    
    # Build final output
    final_output = {
        "status": "completed",
        "processed_files": len(file_uris),
        "graph_id": graph_id,
        "graph_data": graph_data,
        "viz_ready_data": viz_data,
        "audit_status": viz_data.get("audit_status") if viz_data else "UNKNOWN",
        "gap_reports": gap_reports,
        "stats": {
            "total_nodes": graph_wrapper._graph.number_of_nodes(),
            "total_edges": graph_wrapper._graph.number_of_edges(),
            "transactions_ingested": len(all_transactions),
            "physical_docs_ingested": len(all_physical_docs)
        }
    }

    with open("data/latest_state.json", "w") as f:
        json.dump(final_output, f, default=str, indent=2)
    logger.info("✅ Saved full state to data/latest_state.json")

    logger.info("🏁 Pipeline Finished Successfully!")
    logger.info(f"   Total nodes: {graph_wrapper._graph.number_of_nodes()}")
    logger.info(f"   Total edges: {graph_wrapper._graph.number_of_edges()}")
    
    return state


def main():
    """Entry point for the pipeline."""
    return run_pipeline()


if __name__ == "__main__":
    main()
