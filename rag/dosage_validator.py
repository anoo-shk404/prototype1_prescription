"""
Dosage validation using RAG retrieval from drug rules CSV
"""
import pandas as pd
from typing import Dict, List, Any
from rag.retriever import DrugRulesRetriever

class DosageValidator:
    """
    Validates prescription dosages against drug rules database
    """
    
    def __init__(self):
        self.retriever = DrugRulesRetriever()
    
    def validate_prescription(self, dosage_summary: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate all medications in a prescription dosage summary
        
        Args:
            dosage_summary: Output from PrescriptionDosageCalculator.generate_summary()
            
        Returns:
            Validation report with warnings and errors
        """
        medications = dosage_summary.get('medications', [])
        drug_names = [med.get('medication_name', '') for med in medications]
        
        validation_report = {
            'total_medications': len(medications),
            'validated': 0,
            'warnings': [],
            'errors': [],
            'interactions': [],
            'medication_validations': []
        }
        
        # Validate each medication
        for med in medications:
            drug_name = med.get('medication_name', 'Unknown')
            daily_dose = med.get('daily_dose', 0)
            frequency = med.get('frequency_pattern', '')
            
            if not drug_name or drug_name == 'Unknown':
                continue
            
            # Validate dosage
            validation = self.retriever.validate_dosage(
                drug_name=drug_name,
                daily_dose=daily_dose,
                frequency=frequency
            )
            
            med_validation = {
                'drug_name': drug_name,
                'daily_dose': daily_dose,
                'validation': validation
            }
            
            # Add debug info to errors/warnings to show which CSV drug was matched
            rule = validation.get('rule', {})
            csv_drug = rule.get('Drug', 'Unknown') if rule else 'Unknown'
            
            if validation.get('errors'):
                for err in validation['errors']:
                    error_msg = f"{drug_name}: {err}"
                    if csv_drug != drug_name:
                        error_msg += f" (matched CSV: {csv_drug})"
                    validation_report['errors'].append(error_msg)
            
            if validation.get('warnings'):
                for warn in validation['warnings']:
                    warning_msg = f"{drug_name}: {warn}"
                    if csv_drug != drug_name:
                        warning_msg += f" (matched CSV: {csv_drug})"
                    validation_report['warnings'].append(warning_msg)
            
            validation_report['medication_validations'].append(med_validation)
            validation_report['validated'] += 1
        
        # Check for drug interactions
        interactions = self.retriever.find_drug_interactions(drug_names)
        if interactions:
            for interaction in interactions:
                severity = interaction['data'].get('Severity', 'Unknown')
                risk = interaction['data'].get('Primary Risk', 'Unknown')
                action = interaction['data'].get('Clinical Action Required', 'Unknown')
                
                # Use matched drug names if available (from prescription), otherwise use CSV names
                matched_drug1 = interaction.get('matched_drug1', interaction['drug1'])
                matched_drug2 = interaction.get('matched_drug2', interaction['drug2'])
                
                interaction_report = {
                    'drug1': matched_drug1,
                    'drug2': matched_drug2,
                    'csv_drug1': interaction['drug1'],  # Original CSV drug name
                    'csv_drug2': interaction['drug2'],  # Original CSV drug name
                    'severity': severity,
                    'risk': risk,
                    'action': action
                }
                
                validation_report['interactions'].append(interaction_report)
                
                if severity in ['CONTRAINDICATED', 'MAJOR']:
                    validation_report['errors'].append(
                        f"🚨 {severity} INTERACTION: {matched_drug1} + {matched_drug2}. "
                        f"Risk: {risk}. Action: {action}"
                    )
                elif 'MODERATE' in severity or severity == 'MODERATE-MAJOR':
                    validation_report['warnings'].append(
                        f"⚠️ {severity} interaction: {matched_drug1} + {matched_drug2}. "
                        f"Risk: {risk}. Action: {action}"
                    )
                else:
                    # Any other interactions as warnings
                    validation_report['warnings'].append(
                        f"ℹ️ {severity} interaction: {matched_drug1} + {matched_drug2}. "
                        f"Risk: {risk}. Action: {action}"
                    )
        
        return validation_report
    
    def print_validation_report(self, validation_report: Dict[str, Any]):
        """Print a human-readable validation report"""
        print("\n" + "=" * 80)
        print("DOSAGE VALIDATION REPORT")
        print("=" * 80)
        
        print(f"\nTotal Medications Validated: {validation_report['validated']}/{validation_report['total_medications']}")
        
        if validation_report['errors']:
            print("\n" + "❌ ERRORS:")
            print("-" * 80)
            for error in validation_report['errors']:
                print(f"  • {error}")
        
        if validation_report['warnings']:
            print("\n" + "⚠️  WARNINGS:")
            print("-" * 80)
            for warning in validation_report['warnings']:
                print(f"  • {warning}")
        
        if validation_report['interactions']:
            print("\n" + "🔗 DRUG INTERACTIONS FOUND:")
            print("-" * 80)
            for i, interaction in enumerate(validation_report['interactions'], 1):
                print(f"\n  Interaction #{i}: {interaction['drug1']} + {interaction['drug2']}")
                print(f"    Severity: {interaction['severity']}")
                print(f"    Primary Risk: {interaction['risk']}")
                print(f"    Clinical Action: {interaction['action']}")
                if interaction.get('csv_drug1') and interaction['csv_drug1'] != interaction['drug1']:
                    print(f"    (Matched from CSV: {interaction['csv_drug1']} + {interaction['csv_drug2']})")
        
        if not validation_report['errors'] and not validation_report['warnings']:
            print("\n✓ All dosages appear to be within acceptable ranges!")
        
        print("\n" + "=" * 80)
        
        # Detailed medication validations
        if validation_report['medication_validations']:
            print("\nDETAILED MEDICATION VALIDATIONS:")
            print("-" * 80)
            for med_val in validation_report['medication_validations']:
                drug = med_val['drug_name']
                validation = med_val['validation']
                rule = validation.get('rule', {})
                
                print(f"\n{drug}:")
                print(f"  Calculated Daily Dose: {med_val['daily_dose']}mg")
                
                if rule:
                    # Show match confidence if available
                    if 'score' in validation or 'match_reason' in validation:
                        score = validation.get('score', 'N/A')
                        reason = validation.get('match_reason', 'N/A')
                        print(f"  Match Confidence: {score}/100 - {reason}")
                    
                    if pd.notna(rule.get('dose/day')):
                        print(f"  Recommended Dose: {rule['dose/day']}")
                    if pd.notna(rule.get('minimum dose/day')):
                        print(f"  Minimum Dose: {rule['minimum dose/day']}")
                    if pd.notna(rule.get('maximum dose /day')):
                        print(f"  Maximum Dose: {rule['maximum dose /day']}")
                    if pd.notna(rule.get('dosing freq')):
                        print(f"  Expected Frequency: {rule['dosing freq']}")
                    
                    # Show which CSV drug was matched
                    csv_drug = rule.get('Drug', 'Unknown')
                    if csv_drug != drug:
                        print(f"  Matched CSV Drug: {csv_drug}")
                else:
                    print(f"  ⚠️  No matching drug rule found in database")
                
                if validation.get('valid') is False:
                    print(f"  Status: ❌ VALIDATION FAILED")
                elif validation.get('warnings'):
                    print(f"  Status: ⚠️  WARNINGS PRESENT")
                else:
                    print(f"  Status: ✓ VALID")

