import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))

from uuid import uuid4
from src.core.graph import CarbonGraph
from src.domain.graph_schema import ProcessNode, ResourceNode, EmissionFactorNode

def test_graph_engine():
    graph = CarbonGraph()
    
    # 1. Create Nodes
    p1 = ProcessNode(id=uuid4(), label="Cultivation")
    r1 = ResourceNode(id=uuid4(), label="Electricity")
    r2 = ResourceNode(id=uuid4(), label="Fertilizer")
    ef_node = EmissionFactorNode(id=uuid4(), label="Elec FR", ademe_id="1234", factor_value=0.05)
    
    # 2. Add Nodes
    print(" Adding Nodes...")
    graph.add_node(p1)
    graph.add_node(r1)
    graph.add_node(r2)
    graph.add_node(ef_node)
    
    # 3. Add Flows (p1 -> r1)
    print(" Adding Flow...")
    graph.add_flow(p1, r1, quantity=100.0, unit="kWh")
    
    # 4. Check Orphans (r2 is orphan? No, it's just added. Wait, it has no edges.)
    # r2 has no edges. p1 has out-edge. r1 has in-edge. ef_node has no edges.
    print(" Checking Orphans...")
    orphans = graph.get_orphans()
    orphan_labels = [n.label for n in orphans]
    print(f" Orphans: {orphan_labels}")
    assert "Fertilizer" in orphan_labels
    assert "Elec FR" in orphan_labels
    assert "Cultivation" not in orphan_labels
    
    # 5. Check Unmapped Resources
    # r1 is ResourceNode. Connected to p1 (incoming). But NO outgoing to EF.
    # So r1 SHOULD be unmapped.
    # r2 is ResourceNode. No outgoing to EF.
    # So r2 SHOULD be unmapped.
    print(" Checking Unmapped Resources...")
    unmapped = graph.find_unmapped_resources()
    unmapped_labels = [n.label for n in unmapped]
    print(f" Unmapped: {unmapped_labels}")
    assert "Electricity" in unmapped_labels
    assert "Fertilizer" in unmapped_labels
    
    # 6. Serialization
    print(" Testing Serialization...")
    data = graph.serialize()
    print(f" Serialized: {len(data['nodes'])} nodes, {len(data['edges'])} edges")
    assert len(data['nodes']) == 4
    assert len(data['edges']) == 1

    print("✅ Graph Engine Verified Successfully!")

if __name__ == "__main__":
    test_graph_engine()
