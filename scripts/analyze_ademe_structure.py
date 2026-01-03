import pickle
from pathlib import Path
from collections import Counter

def analyze_kb():
    kb_path = Path("data/knowledge_base.pkl")
    if not kb_path.exists():
        print("❌ KB not found.")
        return

    with open(kb_path, "rb") as f:
        kb_data = pickle.load(f)
    
    factors = [item[0] for item in kb_data]
    print(f"Loaded {len(factors)} factors.")

    # 1. Analyze Units
    units = [f.unit for f in factors]
    unit_counts = Counter(units)
    print("\n--- Top 10 Units ---")
    for u, c in unit_counts.most_common(10):
        print(f"{u}: {c}")

    # 2. Check for Monetary Units
    monetary = [f for f in factors if "eur" in f.unit.lower() or "k€" in f.unit.lower()]
    print(f"\n--- Found {len(monetary)} Monetary Factors ---")
    for f in monetary[:5]:
        print(f"{f.name} ({f.unit})")

    # 3. Search for specific terms
    terms = ["chariot", "levage", "manutention", "carton", "emballage"]
    for term in terms:
        matches = [f for f in factors if term in f.name.lower()]
        print(f"\n--- Matches for '{term}' ({len(matches)}) ---")
        for f in matches[:5]:
            print(f"{f.name} | Unit: {f.unit} | Cat: {f.category_path}")

if __name__ == "__main__":
    analyze_kb()
