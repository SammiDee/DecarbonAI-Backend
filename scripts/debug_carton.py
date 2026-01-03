import sys
from pathlib import Path
import logging

# Add project root
sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.agents.mapper import EmissionMapperAgent

# Setup logging
logging.basicConfig(level=logging.INFO)

# Test Cases
test_cases = [
    ("CARTONS D'EMBALLAGE", "EUR"), # Target: Monetary Carton
    ("CARTONS D'EMBALLAGE", "kg"),  # Target: Physical Carton
    ("Facture Electricité", "EUR"), # Target: Monetary Electricity? Or Energy?
]

print("Initializing Agent... (Load KB + Models)")
agent = EmissionMapperAgent()
print("Agent Ready.\n")

for label, unit in test_cases:
    print(f"--- Testing: '{label}' ({unit}) ---")
    result = agent._find_best_factor(label, unit)
    
    if result:
        factor, score, rule = result
        print(f"✅ MATCH FOUND:")
        print(f"   Factor: {factor.name}")
        print(f"   Unit:   {factor.unit}")
        print(f"   Score:  {score:.4f}")
        print(f"   Rule:   {rule}")
    else:
        print(f"❌ NO MATCH FOUND")
    print("-" * 30)

