import sys
import pickle
from pathlib import Path

# Add project root
sys.path.append(str(Path(__file__).resolve().parent.parent))

path = Path("data/knowledge_base.pkl")
with open(path, "rb") as f:
    data = pickle.load(f)

print(f"Loaded {len(data)} items. Listing Monetary Factors (unit contains eur/k€)...")

monetary_factors = []
carton_factors = []

for ef, vec in data:
    u = ef.unit.lower()
    if "eur" in u or "k€" in u or "euro" in u:
        monetary_factors.append(ef)
    
    if "carton" in ef.name.lower():
        carton_factors.append(ef)

print(f"\n--- Found {len(monetary_factors)} Monetary Factors ---")
for ef in monetary_factors:
    print(f"[{ef.id}] {ef.name} ({ef.unit})")

print(f"\n--- Found {len(carton_factors)} Carton Factors ---")
for ef in carton_factors:
    print(f"[{ef.id}] {ef.name} ({ef.unit})")
