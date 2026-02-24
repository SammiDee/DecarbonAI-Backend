import sys
from pathlib import Path
from datetime import datetime
import pandas as pd
import networkx as nx

# Add project root to sys.path
sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.agents.modeler import ModelerAgent
from src.core.state import AgentState
from src.domain.models import LedgerTransaction, PhysicalDocument, AgriculturalSurface, SalesFlow

def test_modeler_manual():
    print("🧪 Starting Modeler Agent Manual Test...")
    
    # 1. Setup Mock Data
    transactions = [
        # Matchable transaction (Energy)
        LedgerTransaction(
            origin_file_uri="test_gl.csv",
            row_index=1,
            date=datetime(2023, 1, 15),
            label="FACTURE ENGIE JANVIER",
            amount=1500.0,
            supplier_name="ENGIE",
            account_code="606100"
        ),
        # Unmatchable transaction (High Value -> Processed)
        LedgerTransaction(
            origin_file_uri="test_gl.csv",
            row_index=2,
            date=datetime(2023, 1, 20),
            label="ACHAT CARTONS EMBALLAGE",
            amount=5000.0,
            supplier_name="CARTON PACK",
            account_code="601000"
        ),
        # Low value transaction (Should be skipped)
        LedgerTransaction(
            origin_file_uri="test_gl.csv",
            row_index=3,
            date=datetime(2023, 1, 25),
            label="Petit matériel",
            amount=50.0,
            supplier_name="BRICO",
            account_code="606300"
        )
    ]
    
    bills = [
        PhysicalDocument(
            origin_file_uri="bill.pdf",
            document_type="ENERGY_BILL",
            site_name="Site A",
            resource_label="Gas",
            quantity=15000.0,
            unit="kWh",
            amount_eur=1480.0, # Close enough to 1500 (-1.3%)
        )
    ]
    
    surfaces = [
        AgriculturalSurface(
            origin_file_uri="pac.pdf",
            crop_type="Endives",
            surface_ha=10.5
        )
    ]
    
    match_sales_flow = SalesFlow(
        origin_file_uri="sales.csv",
        product_name="Endives Vrac",
        quantity=25.0,
        unit="Tonnes",
        revenue=4000.0,
        destination="Rungis"
    )

    state: AgentState = {
        "gcs_file_uris": [],
        "ledger_transactions": transactions,
        "physical_documents": bills,
        "surfaces": surfaces,
        "sales": [match_sales_flow],
        "processing_errors": [],
        "graph_snapshot": None
    }

    # 2. Init Agent
    agent = ModelerAgent()
    print("✅ ModelerAgent instantiated.")
    
    # 3. Run Build Graph
    print("⏳ Building Graph (this calls Gemini 2.5)...")
    try:
        new_state = agent.build_graph(state)
        graph = new_state["graph_snapshot"]
        
        print(f"✅ Graph built. Nodes: {graph.number_of_nodes()}, Edges: {graph.number_of_edges()}")
        
        # 4. Inspections
        print("\n🔍 Inspecting Nodes:")
        for n, attrs in graph.nodes(data=True):
            data = attrs.get('data')
            label = getattr(data, 'label', 'N/A')
            print(f" - [{attrs.get('type')}] {label}")
            
            # Check Reconciliation
            if "Gas" in label and "Facturé" in label:
                print("   ✨ CONFIRMATION: Energy Bill Reconciliation worked (Gas matched).")
                
            # Check Classification
            if "Carton" in label or "Emballage" in label:
                 print("   ✨ CONFIRMATION: LLM Classification worked (Cartons identified).")

        print("\n🔍 Inspecting Edges (Flows):")
        for u, v, attrs in graph.edges(data=True):
            src_lbl = graph.nodes[u]['data'].label
            tgt_lbl = graph.nodes[v]['data'].label
            qty = attrs.get('quantity')
            unit = attrs.get('unit')
            print(f" - {src_lbl} --({qty} {unit})--> {tgt_lbl}")
            
    except Exception as e:
        print(f"❌ Error during graph building: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_modeler_manual()
