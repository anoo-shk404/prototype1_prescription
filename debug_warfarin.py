import pandas as pd
import re
import sys
sys.path.insert(0, '.')
sys.path.insert(0, './rag')
from rag.retriever import DrugRulesRetriever

# Test the regex parsing directly
dose_str = "2.5mg-10mg"
print(f"Testing regex on: '{dose_str}'")
range_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)', dose_str, re.IGNORECASE)
if range_match:
    print(f"  Match found!")
    print(f"  Group 1 (min): {range_match.group(1)}")
    print(f"  Group 2 (max): {range_match.group(2)}")
    parsed_min = float(range_match.group(1))
    parsed_max = float(range_match.group(2))
    print(f"  Parsed min: {parsed_min}")
    print(f"  Parsed max: {parsed_max}")
else:
    print("  No match found!")
    # Try alternative patterns
    print("\nTrying alternative patterns...")
    alt1 = re.search(r'(\d+\.?\d*)\s*-\s*(\d+\.?\d*)', dose_str)
    if alt1:
        print(f"  Alt1 match: {alt1.groups()}")
    
    alt2 = re.search(r'(\d+(?:\.\d+)?)mg\s*-\s*(\d+(?:\.\d+)?)mg', dose_str, re.IGNORECASE)
    if alt2:
        print(f"  Alt2 match: {alt2.groups()}")

# Now test the retriever
retriever = DrugRulesRetriever()
rules = retriever.find_drug_rule("WARFARIN")
print("\n" + "="*50)
print("Testing actual validation:")
rule = rules[0]['data']
dose_day_str = rule.get('dose/day', '')
print(f"dose/day from CSV: '{dose_day_str}'")

if pd.notna(dose_day_str) and str(dose_day_str).strip():
    dose_str = str(dose_day_str).strip()
    print(f"After str(): '{dose_str}'")
    range_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)', dose_str, re.IGNORECASE)
    if range_match:
        print(f"  Regex match: min={range_match.group(1)}, max={range_match.group(2)}")
    else:
        print("  Regex did NOT match!")

validation = retriever.validate_dosage("WARFARIN", 5.0, "0-1-0")
print(f"\nValidation errors: {validation.get('errors')}")
