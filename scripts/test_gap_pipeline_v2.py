
import logging
import sys
import os
import uuid

# Add src to path

# Add src to path
sys.path.append(os.getcwd())

from src.agents.gap_detector import run_gap_detector_agent
from src.core.graph import CarbonGraph
from src.domain.graph_schema import ProcessNode, ResourceNode, FlowEdge

# Configure logging
logging.basicConfig(level=logging.INFO)

def test_gap_detector_pipeline():
    print("\n--- Testing Gap Detector Pipeline V2 ---")
    
    # 1. Create a mock graph
    graph = CarbonGraph()
    
    # Create an "orphan" process (Forçage)
    forcage_id = str(uuid.uuid4())
    forcage_node = ProcessNode(
        id=forcage_id,
        label="Forçage Hydroponique",
        properties={"key": "FORCAGE"}
    )
    graph.add_node(forcage_node)
    
    # Add a production output (Endives) to allow inference
    endive_id = str(uuid.uuid4())
    endive_node = ResourceNode(
        id=endive_id,
        label="Endives Sachet 1kg",
        category="PRODUCT",
        properties={}
    )
    graph.add_node(endive_node)
    
    # Edge: Forçage -> Endive (Production/Flow)
    # Usually Sales is Flow from Process to Customer, but here let's assume Process -> Resource for simplicity of graph structure
    # Or typically Resource (Intrant) -> Process -> Resource (Output)
    # Gap Detector looks for incoming edges to the process.
    # To infer production volume, it looks for "Endive" nodes connected to the process?
    # Let's check logic: _gather_context looks for ResourceNode with "endive" in label, and checks edges connected to it.
    
    # Let's create a Sales Flow: Process -> Resource (Endive)
    # The gap detector logic: for node_id in graph.nodes... if "endive" in label...
    graph.add_flow(
        source=forcage_node,
        target=endive_node,
        quantity=80, # 80 tonnes
        unit="t"
    )
    
    # 2. Setup State
    state = {
        "graph_snapshot": graph._graph,
        "gap_reports": []
    }
    
    # 3. Run Agent
    print("Running Gap Detector Agent...")
    result_state = run_gap_detector_agent(state)
    
    # 4. Verify Results
    reports = result_state.get("gap_reports", [])
    print(f"\nGap Reports Found: {len(reports)}")
    
    for r in reports:
        print(f"\n[Process: {r['process_name']}]")
        print(f"Severity: {r['severity']}")
        print(f"Missing: {r['missing_data_types']}")
        print(f"Score: {r['coverage_score']}")
        
        # Check Smart Proposal
        sp = r.get("smart_proposal", {})
        print("\n[Smart Proposal]")
        print(sp.get("context_summary"))
        print("\nProposals:")
        for p in sp.get("proposals", []):
            print(f"- {p['resource']}: {p['quantity']} {p['unit']} ({p['uncertainty']})")
    
    # Assertions
    assert len(reports) > 0, "Should have detected at least one gap"
    forcage_report = next((r for r in reports if r["process_key"] == "FORCAGE"), None)
    assert forcage_report is not None
    assert "ENERGY" in forcage_report["missing_data_types"]
    
    # Verify inference (80t -> ~125m2)
    inferred = forcage_report["inferred_context"]
    print(f"\nInferred Surface: {inferred['surface_m2']} m2")
    assert inferred['surface_m2'] is not None
    # 80 * 1000 / (160 * 4) = 125
    assert 120 < inferred['surface_m2'] < 130
    
    print("\n✅ Test Passed: Gap Detector Logic V2 verified.")

    # --- SAVE STATE FOR API ---
    import json
    import networkx as nx
    
    print("\nSaving state to data/latest_state.json for API usage...")
    
    # Prepare state dict conforming to what routes.py expects
    # routes.py handles both raw Graph objects (if in memory) or node-link dicts (from JSON)
    # We must save as JSON-friendly dicts.
    
    final_output = {
        "status": "completed",
        "processed_files": 1,
        "gap_reports": reports,
        "viz_ready_data": {
            # Mocking viz data for the frontend to render something 
            "audit_status": "AUDIT_COMPLETED",
            "sankey_data": {
                "nodes": [
                    {"id": "FORCAGE_NODE", "label": "Forçage Hydroponique"}, # ID matched below
                    {"id": "ENDIVE_OUTPUT", "label": "Endives Sachet 1kg"},
                ],
                "links": [
                     # No input flows yet (that's the gap!)
                     # Output flow
                     {"source": "FORCAGE_NODE", "target": "ENDIVE_OUTPUT", "value": 80, "unit": "t"}
                ]
            }
        }
    }
    
    # Serialize Graph
    # The graph in result_state['graph_snapshot'] is a nx.DiGraph or CarbonGraph wrapper
    g_obj = result_state['graph_snapshot']
    if hasattr(g_obj, "_graph"): # CarbonGraph wrapper
        g_obj = g_obj._graph
        
    final_output["graph_snapshot"] = nx.node_link_data(g_obj)
    
    # Needs to ensure IDs string match perfectly for the frontend
    # In the code above we used random UUIDs. Let's fix them to known values for easier testing if possible,
    # OR we rely on the graph snapshot.
    # The Sankey mock above is risky if IDs don't match graph snapshot. 
    # Let's generate Sankey data DYNAMICALLY from the graph to be safe.
    
    s_nodes = []
    s_links = []
    for n, d in g_obj.nodes(data=True):
        label = d.get("label", str(n))
        s_nodes.append({"id": str(n), "label": label})
    
    for u, v, d in g_obj.edges(data=True):
        s_links.append({
            "source": str(u),
            "target": str(v),
            "value": d.get("quantity", 1),
            "unit": d.get("unit", "unit")
        })
        
    final_output["viz_ready_data"]["sankey_data"] = {"nodes": s_nodes, "links": s_links}

    with open("data/latest_state.json", "w") as f:
        json.dump(final_output, f, default=str, indent=2)
        
    print("✅ State saved. Restart backend to load this data.")

if __name__ == "__main__":
    test_gap_detector_pipeline()
