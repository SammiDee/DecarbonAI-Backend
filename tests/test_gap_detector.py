import uuid
import networkx as nx
from src.core.graph import CarbonGraph
from src.domain.graph_schema import ProcessNode, ResourceNode
from src.agents.gap_detector import GapDetectorAgent, run_gap_detector_agent
from src.core.state import AgentState

def test_gap_detector_orphan_node():
    """
    Test que le GapDetector identifie un ProcessNode orphelin (sans flux entrant).
    Cas : 'Forçage Hydroponique' sans électricité.
    """
    # 1. Setup Graph
    graph_wrapper = CarbonGraph()
    
    # Add Standard Processes (IDs must match expected keys)
    NAMESPACE_PROCESS = uuid.uuid5(uuid.NAMESPACE_DNS, "decarbonai.process")
    forcage_id = uuid.uuid5(NAMESPACE_PROCESS, "forcage")
    forcage_node = ProcessNode(id=forcage_id, label="Forçage Hydroponique", properties={"key": "FORCAGE"})
    graph_wrapper.add_node(forcage_node)
    
    # Add a Resource but NOT connected (or connected to another process)
    culture_id = uuid.uuid5(NAMESPACE_PROCESS, "culture")
    culture_node = ProcessNode(id=culture_id, label="Culture Amont", properties={"key": "CULTURE"})
    graph_wrapper.add_node(culture_node)
    
    res_node = ResourceNode(id=uuid.uuid4(), label="Engrais NPK")
    graph_wrapper.add_node(res_node)
    graph_wrapper.add_flow(res_node, culture_node, 1000, "kg") # Connected to Culture, not Forçage

    # 2. Setup State
    state: AgentState = {
        "gcs_file_uris": [],
        "ledger_transactions": [],
        "physical_documents": [],
        "surfaces": [],
        "sales": [],
        "processing_errors": [],
        "graph_snapshot": graph_wrapper.graph,
        "viz_ready_data": None
    }

    # 3. Run Agent
    agent = GapDetectorAgent()
    updated_state = agent.run_gap_detector(state)

    # 4. Verify Results
    assert "gap_reports" in updated_state
    reports = updated_state["gap_reports"]
    
    # We expect a gap for FORCAGE (missing ENERGY and ENERGY/Eau) 
    # and a gap for CULTURE (missing ENERGY - fuel)
    
    forcage_report = next((r for r in reports if r["process_name"] == "Forçage Hydroponique"), None)
    assert forcage_report is not None
    assert forcage_report["severity"] == "CRITICAL"
    assert "ENERGY" in forcage_report["missing_data_types"]
    assert forcage_report["coverage_score"] == 0.0
    
    # Check questions
    questions = forcage_report["suggested_questions"]
    assert len(questions) > 0
    energy_q = next((q for q in questions if "énergie" in q["text"].lower()), None)
    assert energy_q is not None
    assert energy_q["level"] == 1

def test_gap_detector_partial_coverage():
    """
    Test que le GapDetector calcule correctement un score partiel.
    Cas : 'Conditionnement' avec Carton (MATERIALS) mais sans électricité (ENERGY).
    """
    graph_wrapper = CarbonGraph()
    
    NAMESPACE_PROCESS = uuid.uuid5(uuid.NAMESPACE_DNS, "decarbonai.process")
    cond_id = uuid.uuid5(NAMESPACE_PROCESS, "conditionnement")
    cond_node = ProcessNode(id=cond_id, label="Conditionnement", properties={"key": "CONDITIONNEMENT"})
    graph_wrapper.add_node(cond_node)
    
    # Add Carton (Matches MATERIALS keywords)
    carton_node = ResourceNode(id=uuid.uuid4(), label="Carton ondulé")
    graph_wrapper.add_node(carton_node)
    graph_wrapper.add_flow(carton_node, cond_node, 500, "kg")

    state: AgentState = {
        "graph_snapshot": graph_wrapper.graph
    }

    agent = GapDetectorAgent()
    updated_state = agent.run_gap_detector(state)
    
    cond_report = next((r for r in updated_state["gap_reports"] if r["process_name"] == "Conditionnement"), None)
    assert cond_report is not None
    # CONDITIONNEMENT expects MATERIALS and ENERGY. We have MATERIALS. Coverage = 0.5
    assert cond_report["coverage_score"] == 0.5
    assert cond_report["missing_data_types"] == ["ENERGY"]
    assert cond_report["severity"] == "MEDIUM" # ENERGY is severity MEDIUM for CONDITIONNEMENT

if __name__ == "__main__":
    # Manually run tests for simplicity in POC
    try:
        test_gap_detector_orphan_node()
        print("✅ test_gap_detector_orphan_node passed!")
        test_gap_detector_partial_coverage()
        print("✅ test_gap_detector_partial_coverage passed!")
    except AssertionError as e:
        print(f"❌ Test failed: {e}")
    except Exception as e:
        print(f"❌ Error during tests: {e}")
