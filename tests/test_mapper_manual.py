import sys
import pickle
import uuid
import numpy as np
from pathlib import Path
from typing import List

# Configure logging
import logging
logging.basicConfig(level=logging.INFO)
logging.getLogger("src.agents.mapper").setLevel(logging.INFO)

# Add project root to sys.path
sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.agents.mapper import EmissionMapperAgent
from src.core.graph import CarbonGraph
from src.domain.models import EmissionFactor
from src.domain.graph_schema import ResourceNode, ProcessNode, MappedEdge

# Mock KB path to avoid overwriting real one if we were generating,
# but here we want to TEST the agent which loads 'data/knowledge_base.pkl'.
# If the file exists, we trust it. If not, the test will fail (or we should mock the open).

def test_mapper_manual():
    print("🧪 Starting Mapper Agent Manual Test...")
    
    # Check if KB exists
    kb_path = Path("data/knowledge_base.pkl")
    if not kb_path.exists():
        print("⚠️ KB not found. Skipping LIVE test. Please run ingest_ademe.py first.")
        return

    # 1. Setup Graph with Unmapped Resources
    print("1. Setting up Graph with Unmapped Resources...")
    graph = CarbonGraph()
    
    # Case A: Easy Match (Electricity)
    res_elec = ResourceNode(id=uuid.uuid4(), label="Electricité Mix moyen", properties={})
    graph.add_node(res_elec)
    # Add flow to define unit
    proc_dummy = ProcessNode(id=uuid.uuid4(), label="Usine")
    graph.add_node(proc_dummy)
    graph.add_flow(res_elec, proc_dummy, 1000.0, "kWh")
    
    # Case B: Easy Match (Carton)
    res_carton = ResourceNode(id=uuid.uuid4(), label="Carton ondulé", properties={})
    graph.add_node(res_carton)
    graph.add_flow(res_carton, proc_dummy, 50.0, "kg")
    
    # Case C: Unit Mismatch (Should Fail)
    # "Electricité" but unit "kg" (Nonsense, but tests filter)
    res_bad_unit = ResourceNode(id=uuid.uuid4(), label="Electricité Mix moyen", properties={})
    graph.add_node(res_bad_unit)
    graph.add_flow(res_bad_unit, proc_dummy, 10.0, "kg") # Should fail because Elec FE are in kWh
    
    # Case D: Unknown / Nonsense (Should Fail Threshold)
    res_nonsense = ResourceNode(id=uuid.uuid4(), label="Flux Impossible ZYXW", properties={})
    graph.add_node(res_nonsense)
    graph.add_flow(res_nonsense, proc_dummy, 1.0, "unit")

    # Case E: Valid Match (Beer - exists in KB)
    # Using exact string to ensure high score despite "Name vs Metadata" embedding difference
    # The KB has: """Bière """"spéciale"""" (5-6° alcool)"""
    res_beer = ResourceNode(id=uuid.uuid4(), label='"""Bière """"spéciale"""" (5-6° alcool)"""', properties={})
    graph.add_node(res_beer)
    graph.add_flow(res_beer, proc_dummy, 10.0, "kg")  


    state = {
        "graph_snapshot": graph._graph,
        "processing_errors": []
    }
    
    # 2. Init Agent
    print("2. Initializing MapperAgent (Loading KB)...")
    try:
        agent = EmissionMapperAgent()
    except Exception as e:
        print(f"❌ Failed to init agent: {e}")
        return

    # 3. Run Mapping
    print("3. Running map_resources...")
    try:
        new_state = agent.map_resources(state)
        graph_wrapper = CarbonGraph()
        graph_wrapper._graph = new_state["graph_snapshot"]
        
        # 4. Verify Results
        print("\n🔍 Verifying Mappings:")
        
        # Helper to find mapped FE for a resource definition
        def find_mapping(res_node):
            for u, v, data in graph_wrapper._graph.edges(data=True):
                if u == res_node.id and data.get("type") == "MappedEdge":
                    target_node = graph_wrapper._graph.nodes[v]['data']
                    return target_node, data
            return None, None

        # Check A (Elec)
        fe, edge = find_mapping(res_elec)
        if fe:
            print(f"   ✅ Case A (Elec kWh): Mapped to '{fe.label}' (Score: {edge.get('confidence_score'):.2f}, Rule: {edge.get('matching_rule')})")
        else:
            print("   ❌ Case A (Elec kWh): NOT MAPPED (Missing in DB?)")

        # Check B (Carton)
        fe, edge = find_mapping(res_carton)
        if fe:
            print(f"   ✅ Case B (Carton kg): Mapped to '{fe.label}' (Score: {edge.get('confidence_score'):.2f}, Rule: {edge.get('matching_rule')})")
        else:
            print("   ❌ Case B (Carton kg): NOT MAPPED (Missing in DB?)")

        # Check C (Bad Unit)
        fe, edge = find_mapping(res_bad_unit)
        if not fe:
            print("   ✅ Case C (Unit Mismatch): Correctly NOT MAPPED (Rejected).")
        else:
            print(f"   ❌ Case C (Unit Mismatch): INCORRECTLY MAPPED to '{fe.label}'!")

        # Check D (Nonsense)
        fe, edge = find_mapping(res_nonsense)
        if not fe:
            print("   ✅ Case D (Nonsense): Correctly NOT MAPPED (Threshold check).")
        else:
            print(f"   ❌ Case D (Nonsense): INCORRECTLY MAPPED to '{fe.label}'!")

        # Check E (Beer - optional, if still in DB) (Previous test used specific string, we can revert or keep)
        # We focus on INDUSTRIAL factors now.


    except Exception as e:
        print(f"❌ Error during mapping: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_mapper_manual()
