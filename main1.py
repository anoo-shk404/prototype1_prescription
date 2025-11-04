import json
import os
import sys

# Add scripts directory to path so we can import modules
scripts_dir = os.path.join(os.path.dirname(__file__), 'scripts')
sys.path.insert(0, scripts_dir)

from dosage_calculation import PrescriptionDosageCalculator

# Import RAG validation
sys.path.insert(0, os.path.dirname(__file__))  # Add project root to path
from rag.dosage_validator import DosageValidator

# ✅ Hardcode your test JSON file name here (it must be in the same folder as this script)
TEST_JSON_FILE = "testfile.json"

def main():
    print("=" * 80)
    print("JIPMER PRESCRIPTION VALIDATION TESTING SYSTEM")
    print("=" * 80)
    print(f"\nLoading test prescription from: {TEST_JSON_FILE}\n")
    
    # Construct full path to the test JSON file
    script_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.join(script_dir, TEST_JSON_FILE)
    
    # Check if the file exists
    if not os.path.exists(json_path):
        print(f"❌ Test JSON file not found: {json_path}")
        print(f"Please ensure {TEST_JSON_FILE} is in the same folder as this script.")
        print("\nTip: Create a testfile.json with prescription data in the same format")
        print("as the output from extract_text.py")
        return
    
    try:
        # Step 1: Load test JSON
        print("Step 1: Loading test prescription JSON...")
        with open(json_path, 'r', encoding='utf-8') as f:
            prescription_data = json.load(f)
        
        print("✓ Test prescription loaded successfully\n")
        
        # Step 2: Display loaded JSON
        print("=" * 80)
        print("TEST PRESCRIPTION DATA (JSON):")
        print("=" * 80)
        print(json.dumps(prescription_data, indent=2, ensure_ascii=False))
        print("\n" + "=" * 80 + "\n")
        
        # Step 3: Calculate dosages using dosage_calculation.py
        print("Step 2: Calculating medication dosages...")
        
        try:
            calculator = PrescriptionDosageCalculator(prescription_data)
            
            # Display readable dosage summary
            calculator.print_readable_summary()
            
            # Also display JSON format of dosage summary
            print("\n" + "=" * 80)
            print("DOSAGE CALCULATION SUMMARY (JSON):")
            print("=" * 80)
            summary = calculator.generate_summary()
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            print("\n" + "=" * 80)
            
            # Step 4: Validate dosages against RAG database (CSV rules)
            print("\nStep 3: Validating dosages against drug rules database...")
            try:
                validator = DosageValidator()
                validation_report = validator.validate_prescription(summary)
                
                # Display validation report
                validator.print_validation_report(validation_report)
                
                # Also display JSON format
                print("\n" + "=" * 80)
                print("VALIDATION REPORT (JSON):")
                print("=" * 80)
                # Remove the full medication_validations for cleaner JSON output
                validation_json = {
                    'total_medications': validation_report['total_medications'],
                    'validated': validation_report['validated'],
                    'errors': validation_report['errors'],
                    'warnings': validation_report['warnings'],
                    'interactions_count': len(validation_report['interactions']),
                    'interactions': validation_report['interactions']
                }
                print(json.dumps(validation_json, indent=2, ensure_ascii=False))
                print("\n" + "=" * 80)
                
                # Summary of issues found
                print("\n" + "=" * 80)
                print("VALIDATION SUMMARY:")
                print("=" * 80)
                if validation_report['errors']:
                    print(f"❌ ERRORS FOUND: {len(validation_report['errors'])}")
                else:
                    print("✓ No errors found")
                
                if validation_report['warnings']:
                    print(f"⚠️  WARNINGS FOUND: {len(validation_report['warnings'])}")
                else:
                    print("✓ No warnings found")
                
                if validation_report['interactions']:
                    print(f"🔗 DRUG INTERACTIONS FOUND: {len(validation_report['interactions'])}")
                    for interaction in validation_report['interactions']:
                        print(f"   - {interaction['drug1']} + {interaction['drug2']} ({interaction['severity']})")
                else:
                    print("✓ No drug interactions found")
                
                print("=" * 80)
                
            except Exception as e:
                print(f"⚠️  Warning: Error during dosage validation: {e}")
                import traceback
                traceback.print_exc()
            
        except KeyError as e:
            print(f"⚠️  Warning: Missing required field in prescription data: {e}")
            print("Some dosage calculations may be incomplete.")
            print("\nAvailable keys in prescription_data:")
            print(list(prescription_data.keys()))
        
        print("\n✓ Test completed successfully!")
        
    except json.JSONDecodeError as e:
        print(f"❌ Error: Invalid JSON format in {TEST_JSON_FILE}")
        print(f"Details: {e}")
        print("\nPlease ensure the JSON file is properly formatted.")
    except Exception as e:
        print(f"\n❌ Error processing test file: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()

