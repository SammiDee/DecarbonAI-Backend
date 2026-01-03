import sys
import pandas as pd
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

# Add project root to sys.path
sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.agents.ingestion import IngestionAgent
from src.domain.models import LedgerTransaction

def test_ingestion_agent():
    print("🧪 Testing Ingestion Agent...")

    # 1. Create Dummy CSV (Ledger)
    csv_path = "data/test_ledger.csv"
    data = {
        "Date comptable": ["2023-01-01", "2023-01-02", "Total"],
        "Libellé transaction": ["Achat Engie", "Vente Client", ""],
        "Montant HT": ["500.0", "1000.0", "1500.0"],
        "Devise": ["EUR", "EUR", ""]
    }
    df = pd.DataFrame(data)
    # Add some noise (empty col)
    df["EmptyCol"] = "" 
    df.to_csv(csv_path, index=False)
    print(f"✅ Created dummy CSV at {csv_path}")

    # 2. Mock Agent & LLM
    agent = IngestionAgent(project_id="test-project")
    
    # Mock LLM to avoid API cost and ensure test determinism
    mock_response = MagicMock()
    mock_response.text = '{"date": "Date comptable", "label": "Libellé transaction", "amount": "Montant HT", "currency": "Devise"}'
    agent.llm.generate_content = MagicMock(return_value=mock_response)
    print("✅ Mocked Gemini LLM")

    # 3. Run Process
    results = agent.route_and_process(csv_path)
    
    # 4. Verify Results
    assert "ledger_transactions" in results
    txs = results["ledger_transactions"]
    print(f"✅ Extracted {len(txs)} transactions")
    
    # Check cleaning (Total should be removed)
    assert len(txs) == 2 
    
    t1: LedgerTransaction = txs[0]
    print(f"   Tx 1: {t1.date.date()} - {t1.label} - {t1.amount} {t1.currency}")
    
    assert t1.label == "Achat Engie"
    assert t1.amount == 500.0
    assert t1.date.year == 2023
    
    # Cleanup
    Path(csv_path).unlink()
    print("✅ Cleanup done")
    print("🎉 Ingestion Agent Verified Successfully!")

if __name__ == "__main__":
    test_ingestion_agent()
