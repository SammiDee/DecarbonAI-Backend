import logging
import sys
from pathlib import Path

# Add project root
sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.core.graph import CarbonGraph
from src.core.state import AgentState
from src.domain.graph_schema import ProcessNode, ResourceNode, EmissionFactorNode
from src.agents.auditor import run_auditor_agent

# Config Log
logging.basicConfig(level=logging.INFO)

from uuid import uuid4

def test_auditor_logic():
    print("🧪 Starting Auditor Agent Manual Test...")
    
    # 1. Setup Mock Graph
    g = CarbonGraph()
    
    # Process
    p_id = str(uuid4())
    p_usine = ProcessNode(id=p_id, label="Usine Lyon", process_type="PROCESS_CULTURE")
    g.add_node(p_usine)
    
    # Resource 1: Gas (Scope 1)
    r1_id = str(uuid4())
    res_gas = ResourceNode(id=r1_id, label="Gaz Naturel", properties={"quantity": 1000.0, "unit": "kWh"})
    g.add_node(res_gas)
    # g.add_flow expect Node objects if it checks .id ??
    # Let's check graph.py: "def add_flow(self, source, target, ...)"
    # If implementation does "source.id", then we must pass objects.
    g.add_flow(res_gas, p_usine, 1000.0, "INPUT") # Usually Resource -> Process for Input
    
    # Factor for Gas
    ef1_id = str(uuid4())
    ef_gas = EmissionFactorNode(
        id=ef1_id, 
        label="Gaz Naturel - Combustion", 
        ademe_id="ADEME_1",
        factor_value=0.2, 
        properties={"uncertainty": 0.1, "unit": "kgCO2e/kWh", "category_path": "Energie > Gaz"}
    )
    g.add_node(ef_gas)
    
    # Link Resource -> Factor (Mapper's Job)
    from src.domain.graph_schema import MappedEdge
    # Use res_gas.id (UUID object)
    mapped_edge = MappedEdge(source=res_gas.id, target=ef_gas.id, confidence_score=0.9, matching_rule="Manual Test")
    g.graph.add_edge(res_gas.id, ef_gas.id, type="MAPPED_TO", **mapped_edge.model_dump())
    
    # Resource 2: Elec (Scope 2)
    r2_id = str(uuid4())
    res_elec = ResourceNode(id=r2_id, label="Electricité", properties={"quantity": 500.0, "unit": "kWh"})
    g.add_node(res_elec)
    g.add_flow(res_elec, p_usine, 500.0, "INPUT")
    
    ef2_id = str(uuid4())
    ef_elec = EmissionFactorNode(
        id=ef2_id, 
        label="Mix Elec FR", 
        ademe_id="ADEME_2",
        factor_value=0.05, 
        properties={"uncertainty": 0.0, "unit": "kgCO2e/kWh", "category_path": "Energie > Electricité"}
    )
    g.add_node(ef_elec)
    g.graph.add_edge(res_elec.id, ef_elec.id, type="MAPPED_TO", **MappedEdge(source=res_elec.id, target=ef_elec.id, confidence_score=0.95, matching_rule="Test").model_dump())

    # 2. Create State
    state: AgentState = {
        "graph_snapshot": g,
        "viz_ready_data": None
    }
    
    # 3. Run Agent
    new_state = run_auditor_agent(state)
    
    # 4. Check Output
    viz_data = new_state.get("viz_ready_data")
    if not viz_data:
        print("❌ Auditor produced NO output.")
        return
        
    print(f"✅ Auditor Status: {viz_data['audit_status']}")
    
    # Check Sankey logic
    nodes = viz_data['sankey_data']['nodes']
    links = viz_data['sankey_data']['links']
    
    print("\n--- Sankey Nodes ---")
    for n in nodes:
        print(f"[{n['category']}] {n['label']} ({n['id']})")
        
    # Check Math
    # Gas: 1000 * 0.2 = 200 kg
    # Elec: 500 * 0.05 = 25 kg
    # Total = 225 kg
    
    print("\n--- Scopes ---")
    scopes = viz_data['scope_breakdown']
    for s in scopes:
        print(f"{s['label']}: {s['value']} kgCO2e")
        
    # Validation
    total_scope = sum(s['value'] for s in scopes)
    print(f"\nTotal Calculated: {total_scope} kgCO2e (Expected ~225)")
    
    if 220 < total_scope < 230:
        print("✅ Math seems correct.")
    else:
        print("❌ Math Error.")

if __name__ == "__main__":
    test_auditor_logic()
