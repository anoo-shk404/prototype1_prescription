import json
import re
from typing import Dict, List, Any
from datetime import datetime

class PrescriptionDosageCalculator:
    """
    Complete dosage calculator for medical prescriptions with frequency patterns
    """
    
    TIME_SLOTS = ["Morning", "Afternoon", "Evening", "Night"]
    
    def __init__(self, prescription_json: Dict[str, Any]):
        self.data = prescription_json
        self.medications = self.data.get('prescription', {}).get('medications', [])
    
    def parse_frequency(self, frequency_pattern: str) -> Dict[str, Any]:
        """
        Parse frequency pattern like '1-0-0-1' into structured data
        
        Returns:
            dict with doses_per_day, timing_list, and timing_description
        """
        if not frequency_pattern or frequency_pattern == '0-0-0-0':
            return {
                'doses_per_day': 0,
                'timing_list': [],
                'timing_description': 'Not prescribed'
            }
        
        # Check if frequency pattern is invalid (like "UNKNOWN")
        frequency_upper = str(frequency_pattern).upper().strip()
        if frequency_upper in ['UNKNOWN', 'N/A', 'NA', 'NOT SPECIFIED', 'NOT AVAILABLE']:
            return {
                'doses_per_day': 0,
                'timing_list': [],
                'timing_description': f'Frequency not specified ({frequency_pattern})'
            }
        
        # Try to parse numeric pattern
        try:
            # Check if it's a valid numeric pattern (contains digits and dashes)
            if not (frequency_pattern.count('-') > 0 and any(char.isdigit() for char in frequency_pattern)):
                return {
                    'doses_per_day': 0,
                    'timing_list': [],
                    'timing_description': f'Invalid frequency format ({frequency_pattern})'
                }
            
            doses = [int(d) for d in frequency_pattern.split('-')]
            
            # Ensure we have 4 time slots (Morning, Afternoon, Evening, Night)
            if len(doses) < 4:
                doses = doses + [0] * (4 - len(doses))
            elif len(doses) > 4:
                doses = doses[:4]
            
            doses_per_day = sum(doses)
            
            timing_list = [
                self.TIME_SLOTS[i] 
                for i, dose in enumerate(doses) 
                if dose > 0
            ]
            
            timing_description = ' + '.join(timing_list) if timing_list else 'Not specified'
            
            return {
                'doses_per_day': doses_per_day,
                'timing_list': timing_list,
                'timing_description': timing_description
            }
        except (ValueError, AttributeError) as e:
            # If parsing fails, return default
            return {
                'doses_per_day': 0,
                'timing_list': [],
                'timing_description': f'Invalid frequency format ({frequency_pattern})'
            }
    
    def calculate_dosage(self, medication: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calculate complete dosage information for a single medication
        """
        # Extract strength value (remove 'MG' suffix and extract numeric value)
        strength_str = medication.get('strength', '0')
        # Remove common units and extract numeric value
        strength_clean = re.sub(r'\s*(MG|GM|G|ML|IU|MCG)\s*', '', strength_str, flags=re.IGNORECASE).strip()
        # Extract first number found
        match = re.search(r'[\d.]+', strength_clean)
        strength = float(match.group(0)) if match else 0.0
        
        # Parse frequency
        frequency = medication.get('frequency', '0-0-0-0')
        freq_info = self.parse_frequency(frequency)
        
        # Calculate total daily dose
        daily_dose = strength * freq_info['doses_per_day']
        
        # Calculate total course dose
        duration_days = medication.get('duration', 0)
        total_course_dose = daily_dose * duration_days
        
        return {
            'medication_name': medication.get('name'),
            'strength_per_dose': strength,
            'unit': 'MG',
            'frequency_pattern': frequency,
            'doses_per_day': freq_info['doses_per_day'],
            'timing': freq_info['timing_description'],
            'timing_list': freq_info['timing_list'],
            'daily_dose': daily_dose,
            'duration_days': duration_days,
            'total_course_dose': total_course_dose,
            'route': medication.get('route'),
            'form': medication.get('form')
        }
    
    def calculate_all_dosages(self) -> List[Dict[str, Any]]:
        """
        Calculate dosages for all medications in prescription
        """
        return [self.calculate_dosage(med) for med in self.medications]
    
    def generate_summary(self) -> Dict[str, Any]:
        """
        Generate complete prescription summary with patient info
        """
        dosages = self.calculate_all_dosages()
        
        # Safely extract patient demographics with defaults
        demographics = self.data.get('patient_demographics', {})
        diagnosis = self.data.get('diagnosis', {})
        
        return {
            'patient_info': {
                'age': demographics.get('age', 'N/A'),
                'sex': demographics.get('sex', 'N/A'),
                'diagnosis': diagnosis.get('provisional_diagnosis') or diagnosis.get('final_diagnosis') or 'Not specified'
            },
            'prescription_date': self.data.get('processed_date', 'N/A'),
            'medications': dosages,
            'total_medications': len(dosages)
        }
    
    def print_readable_summary(self):
        """
        Print human-readable prescription summary
        """
        summary = self.generate_summary()
        
        print("=" * 80)
        print("PRESCRIPTION DOSAGE SUMMARY")
        print("=" * 80)
        print(f"\nPatient: {summary['patient_info']['age']}yo {summary['patient_info']['sex']}")
        print(f"Diagnosis: {summary['patient_info']['diagnosis']}")
        print(f"Date: {summary['prescription_date']}")
        print(f"\nTotal Medications: {summary['total_medications']}")
        print("\n" + "-" * 80)
        
        for i, med in enumerate(summary['medications'], 1):
            print(f"\n{i}. {med['medication_name']}")
            print(f"   Strength: {med['strength_per_dose']} {med['unit']} per dose")
            print(f"   Frequency: {med['frequency_pattern']} ({med['timing']})")
            print(f"   Doses per day: {med['doses_per_day']}")
            print(f"   Daily dose: {med['daily_dose']} {med['unit']}")
            print(f"   Duration: {med['duration_days']} days")
            print(f"   Total course dose: {med['total_course_dose']} {med['unit']}")
            print(f"   Route: {med['route']} | Form: {med['form']}")
        
        print("\n" + "=" * 80)


# Usage Example
if __name__ == "__main__":
    # Your JSON data
    prescription_data = {
        "document_type": "medical_prescription",
        "patient_demographics": {
            "age": 18,
            "sex": "F",
            "pattern_matched": "pattern_5"
        },
        "diagnosis": {
            "provisional_diagnosis": "Systemic Lupus Erythematoses Renal- Lupus nephritis: Class III + V Haematological- anaemia,"
        },
        "prescription": {
            "medications": [
                {
                    "serial_number": 1,
                    "route": "ORAL",
                    "form": "CAP/TAB",
                    "name": "PREDNISOLONE",
                    "strength": "5MG",
                    "frequency": "1-0-0-0",
                    "duration": 30,
                    "availability": "Available",
                    "pattern_used": 1
                },
                {
                    "serial_number": 2,
                    "route": "ORAL",
                    "form": "CAP/TAB",
                    "name": "MMF",
                    "strength": "750 MG",
                    "frequency": "1-0-0-1",
                    "duration": 30,
                    "availability": "Available",
                    "pattern_used": 1
                },
                {
                    "serial_number": 3,
                    "route": "ORAL",
                    "form": "CAP/TAB",
                    "name": "HYDROXYCHLOROQUINE",
                    "strength": "200 MG",
                    "frequency": "0-0-0-1",
                    "duration": 30,
                    "availability": "Available",
                    "pattern_used": 1
                },
                {
                    "serial_number": 4,
                    "route": "ORAL",
                    "form": "CAP/TAB",
                    "name": "CALCIUM CARBONATE",
                    "strength": "500MG",
                    "frequency": "1-0-0-1",
                    "duration": 30,
                    "availability": "Available",
                    "pattern_used": 1
                }
            ]
        },
        "processed_date": "2025-11-02T19:37:06.741845"
    }
    
    # Create calculator and generate summary
    calculator = PrescriptionDosageCalculator(prescription_data)
    
    # Get structured data
    summary = calculator.generate_summary()
    
    # Print readable format
    calculator.print_readable_summary()
    
    # Or export as JSON
    print("\n\nJSON Export:")
    print(json.dumps(summary, indent=2))

