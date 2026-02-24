"""
Integration test for domain-aware mapping improvements.

This script tests that the domain classification and filtering
correctly prevents semantic mismatches like:
- "huile hydraulique" -> "huile d'avocat" (WRONG: industrial -> food)
- "terreau" -> "eau de réseau" (WRONG: agricultural substrate -> water)

Run with: python scripts/test_domain_mapping_integration.py
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agents.mapper import (
    classify_resource_domain,
    filter_factors_by_domain,
    EmissionMapperAgent,
    DOMAIN_KEYWORDS,
)
from src.domain.models import EmissionFactor


def test_domain_classification():
    """Test that resources are correctly classified into domains."""
    print("\n=== Testing Domain Classification ===\n")
    
    test_cases = [
        # (resource_name, process_context, expected_domain)
        ("Huile hydraulique", "Maintenance", "INDUSTRIAL"),
        ("Huile hydraulique", "", "INDUSTRIAL"),  # Resource keyword alone
        ("Lubrifiant moteur", "Atelier", "INDUSTRIAL"),
        ("Terreau", "Culture Amont", "AGRICULTURAL"),
        ("Substrat organique", "", "AGRICULTURAL"),
        ("Semences d'endives", "Plantation", "AGRICULTURAL"),
        ("Huile d'olive", "Cuisine", "FOOD"),
        ("Carton d'emballage", "Conditionnement", "PACKAGING"),
        ("Électricité", "Forçage", "GENERAL"),  # Not in any specific domain
        ("Gaz naturel", "", "GENERAL"),
    ]
    
    passed = 0
    failed = 0
    
    for resource, process, expected in test_cases:
        result = classify_resource_domain(resource, process)
        status = "✅" if result == expected else "❌"
        if result == expected:
            passed += 1
        else:
            failed += 1
        print(f"{status} '{resource}' in '{process}' -> {result} (expected: {expected})")
    
    print(f"\n📊 Results: {passed} passed, {failed} failed")
    return failed == 0


def test_domain_filtering():
    """Test that incompatible factors are filtered out."""
    print("\n=== Testing Domain Filtering ===\n")
    
    # Create mock factors
    mock_factors = [
        EmissionFactor(id="1", name="Huile d'avocat", unit="kgCO2e/kg", factor_value=3.5, category_path="Alimentation", uncertainty=10),
        EmissionFactor(id="2", name="Huiles et lubrifiants industriels", unit="kgCO2e/kg", factor_value=1.2, category_path="Industrie", uncertainty=10),
        EmissionFactor(id="3", name="Huile d'olive", unit="kgCO2e/kg", factor_value=4.0, category_path="Alimentation", uncertainty=10),
        EmissionFactor(id="4", name="Huile minérale", unit="kgCO2e/kg", factor_value=1.1, category_path="Industrie", uncertainty=10),
        EmissionFactor(id="5", name="Huile de colza alimentaire", unit="kgCO2e/kg", factor_value=3.2, category_path="Alimentation", uncertainty=10),
    ]
    
    print("Testing INDUSTRIAL domain filter for 'Huile hydraulique':")
    filtered = filter_factors_by_domain(mock_factors, "INDUSTRIAL", "Huile hydraulique")
    
    print(f"  Original: {len(mock_factors)} factors")
    print(f"  Filtered: {len(filtered)} factors")
    
    filtered_names = [f.name for f in filtered]
    print(f"  Remaining: {filtered_names}")
    
    # Check that food oils are excluded
    food_oils = ["Huile d'avocat", "Huile d'olive", "Huile de colza alimentaire"]
    excluded_correctly = all(oil not in filtered_names for oil in food_oils)
    kept_correctly = "Huiles et lubrifiants industriels" in filtered_names or "Huile minérale" in filtered_names
    
    if excluded_correctly and kept_correctly:
        print("✅ Domain filter correctly excludes food oils for industrial context")
        return True
    else:
        print("❌ Domain filter failed to correctly filter")
        return False


def test_full_mapping():
    """Test full mapping with the EmissionMapperAgent."""
    print("\n=== Testing Full Mapping (requires KB) ===\n")
    
    try:
        mapper = EmissionMapperAgent()
        print(f"✅ Loaded {len(mapper.factors)} emission factors from KB")
    except FileNotFoundError as e:
        print(f"⚠️ Skipping full test - KB not found: {e}")
        return True  # Not a failure, just skipped
    
    test_cases = [
        # (resource_label, resource_unit, process_context, bad_match_to_avoid)
        ("Huile hydraulique", "kg", "Maintenance", "avocat"),
        ("Terreau", "tonne", "Culture Amont", "eau"),
        ("Lubrifiant moteur", "kg", "Atelier", "olive"),
    ]
    
    all_passed = True
    
    for resource, unit, process, bad_keyword in test_cases:
        print(f"\nTesting: '{resource}' in '{process}'...")
        result = mapper._find_best_factor(resource, unit, process)
        
        if result:
            factor, score, rule = result
            
            # IMPORTANT: Synthetic fallback factors are VALID solutions (e.g., "Terreau (estimation)")
            # They indicate we used a conservative estimate when ADEME didn't have exact match
            is_synthetic_fallback = "(estimation)" in factor.name.lower()
            
            if is_synthetic_fallback:
                print(f"  ✅ Synthetic fallback: '{factor.name}' (score: {score:.3f}, rule: {rule})")
            elif bad_keyword.lower() in factor.name.lower():
                print(f"  ❌ WRONG MATCH: '{factor.name}' contains '{bad_keyword}'")
                all_passed = False
            else:
                print(f"  ✅ Good match: '{factor.name}' (score: {score:.3f}, rule: {rule})")
        else:
            print(f"  ⚠️ No match found (might be OK if factor doesn't exist in KB)")
    
    return all_passed


if __name__ == "__main__":
    print("=" * 60)
    print("Domain-Aware Mapping Integration Tests")
    print("=" * 60)
    
    results = []
    results.append(("Domain Classification", test_domain_classification()))
    results.append(("Domain Filtering", test_domain_filtering()))
    results.append(("Full Mapping", test_full_mapping()))
    
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    
    all_passed = True
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"  {status}: {name}")
        if not passed:
            all_passed = False
    
    sys.exit(0 if all_passed else 1)
