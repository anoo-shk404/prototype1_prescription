import json
import os
import sys

# Add scripts directory to path so we can import modules
scripts_dir = os.path.join(os.path.dirname(__file__), 'scripts')
sys.path.insert(0, scripts_dir)

from extract_text import extract_text_from_pdf, process_medical_report
from dosage_calculation import PrescriptionDosageCalculator

# Import RAG validation
sys.path.insert(0, os.path.dirname(__file__))  # Add project root to path
from rag.dosage_validator import DosageValidator

# ✅ Hardcode your PDF file name here (it must be in the scripts folder)
PDF_FILENAME = "CHANDRA.pdf"

def main():
    print("=" * 80)
    print("JIPMER PRESCRIPTION PROCESSING SYSTEM")
    print("=" * 80)
    print(f"\nProcessing PDF: {PDF_FILENAME}\n")
    
    # Construct full path to the PDF file (in scripts directory)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    scripts_dir = os.path.join(script_dir, 'scripts')
    pdf_path = os.path.join(scripts_dir, PDF_FILENAME)
    
    # Check if the file exists
    if not os.path.exists(pdf_path):
        print(f"❌ PDF file not found: {pdf_path}")
        print(f"Please ensure {PDF_FILENAME} is in the 'scripts' folder.")
        return
    
    try:
        # Step 1: Extract text from PDF
        print("Step 1: Extracting text from PDF...")
        pdf_text = extract_text_from_pdf(pdf_path)
        
        if not pdf_text:
            print("❌ Failed to extract text from PDF. The file might be corrupted or empty.")
            return
        
        print("✓ Text extracted successfully\n")
        
        # Step 2: Process the medical report and get JSON
        print("Step 2: Processing medical report...")
        json_output = process_medical_report(pdf_text)
        
        # Parse JSON string to dict
        prescription_data = json.loads(json_output)
        
        print("✓ Medical report processed successfully\n")
        
        # Step 3: Display extracted JSON
        print("=" * 80)
        print("EXTRACTED PRESCRIPTION DATA (JSON):")
        print("=" * 80)
        print(json.dumps(prescription_data, indent=2, ensure_ascii=False))
        print("\n" + "=" * 80 + "\n")
        
        # Step 4: Calculate dosages using dosage_calculation.py
        print("Step 3: Calculating medication dosages...")
        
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
            print("\nStep 4: Validating dosages against drug rules database...")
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
                
            except Exception as e:
                print(f"⚠️  Warning: Error during dosage validation: {e}")
                import traceback
                traceback.print_exc()
            
        except KeyError as e:
            print(f"⚠️  Warning: Missing required field in prescription data: {e}")
            print("Some dosage calculations may be incomplete.")
            print("\nAvailable keys in prescription_data:")
            print(list(prescription_data.keys()))
        
        print("\n✓ Processing completed successfully!")
        
    except Exception as e:
        print(f"\n❌ Error processing file: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()

