
import sys
import os
import json
from uuid import uuid4

# Add src to path
sys.path.append(os.getcwd())

from src.agents.auditor import run_auditor_agent, _build_sankey_data, _build_scope_breakdown
from src.domain.viz_schemas import AuditorOutput

def test_transformation_logic():
    print("Testing data transformation logic...")
    
    # Mock flows
    flows = [
        {"resource_name": "Res A", "process": "Proc 1", "scope": 1, "computed_co2": 100.0},
        {"resource_name": "Res B", "process": "Proc 1", "scope": 2, "computed_co2": 50.0},
        {"resource_name": "Res A", "process": "Proc 2", "scope": 3, "computed_co2": 200.0},
    ]
    
    # Test Sankey
    sankey = _build_sankey_data(flows)
    print("Sankey Nodes:", len(sankey["nodes"]))
    print("Sankey Links:", len(sankey["links"]))
    assert len(sankey["nodes"]) > 0
    assert len(sankey["links"]) > 0
    
    # Test Scope Breakdown
    scopes = _build_scope_breakdown(flows)
    # Expect Scope 1: 100, Scope 2: 50, Scope 3: 200
    print("Scope Breakdown:", scopes)
    s1 = next((s for s in scopes if s["label"] == "Scope 1"), None)
    assert s1 is not None and s1["value"] == 100.0

    print("✅ Transformation logic passed.")

def test_auditor_agent_integration():
    print("\nTesting Auditor Agent integration (mocking LLM indirectly)...")
    # We can't easily mock the internal LLM call without patching, 
    # but we can check if the AuditorOutput model accepts our data structure.
    
    # Simulate data that would come from the agent's internal logic
    fake_flows = [
        {"resource_name": "Diesel", "process": "Logistics", "scope": 1, "computed_co2": 500.0}
    ]
    
    sankey = _build_sankey_data(fake_flows)
    scopes = _build_scope_breakdown(fake_flows)
    
    # Try to instantiate Pydantic model
    try:
        output = AuditorOutput(
            audit_status="OK",
            sankey_data=sankey,
            scope_breakdown=scopes,
            anomalies=[]
        )
        print("✅ AuditorOutput instantiated successfully.")
        print(output.model_dump_json(indent=2))
    except Exception as e:
        print(f"❌ Validation Failed: {e}")
        raise e

if __name__ == "__main__":
    test_transformation_logic()
    test_auditor_agent_integration()
