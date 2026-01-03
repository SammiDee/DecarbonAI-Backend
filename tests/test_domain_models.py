import sys
from datetime import datetime
from pathlib import Path

# Add project root to sys.path
sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.domain.models import (
    LedgerTransaction, 
    EnergyBill, 
    AgriculturalSurface, 
    SalesFlow
)
from src.core.state import AgentState

def test_models():
    print("Testing Domain Models...")

    # 1. Ledger
    ledger = LedgerTransaction(
        origin_file_uri="gs://bucket/gl.csv",
        row_index=1,
        date=datetime.now(),
        label="ACHAT ENGIE",
        amount=500.0,
        supplier_name="ENGIE"
    )
    print(f"✅ LedgerTransaction created: {ledger.label} - {ledger.amount} {ledger.currency}")

    # 2. Energy
    bill = EnergyBill(
        origin_file_uri="gs://bucket/facture.pdf",
        site_name="Usine Nord",
        energy_type="Electricity",
        quantity_kwh=1000.0,
        amount_eur=150.0
    )
    print(f"✅ EnergyBill created: {bill.site_name} - {bill.quantity_kwh} kWh")

    # 3. Surface
    surface = AgriculturalSurface(
        origin_file_uri="gs://bucket/pac.pdf",
        parcel_id="P123",
        crop_type="Blé Tendre",
        surface_ha=50.5
    )
    print(f"✅ AgriculturalSurface created: {surface.crop_type} - {surface.surface_ha} ha")

    # 4. Sales
    sale = SalesFlow(
        origin_file_uri="gs://bucket/ventes.csv",
        product="Endives",
        quantity_tonnes=20.0,
        destination="Paris"
    )
    print(f"✅ SalesFlow created: {sale.product} - {sale.quantity_tonnes} t")

    # 5. State
    state: AgentState = {
        "gcs_file_uris": ["gs://bucket/file.csv"],
        "ledger_transactions": [ledger],
        "energy_bills": [bill],
        "surfaces": [surface],
        "sales": [sale],
        "processing_errors": [],
        "graph_snapshot": None
    }
    print(f"✅ AgentState initialized with {len(state['ledger_transactions'])} ledger transaction.")

if __name__ == "__main__":
    test_models()
