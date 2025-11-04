import json
import re
from datetime import datetime
from typing import Dict, List, Any, Optional
import pdfplumber
import os

class DrugExtractor:
    """Extracts drug dosages dynamically without hardcoding amounts."""

    def __init__(self):
        self.drug_aliases = {
            'CALCIUM': ['CAL', 'CALCIUM', 'CALCI'],
            'VITAMIN D': ['VIT D', 'VIT D3', 'VITAMIN D', 'VITAMIN D3', 'VITD', 'VITD3']
        }
        
        self.validation_ranges = {
            'CALCIUM': {'min': 200, 'max': 1500, 'unit': 'MG'},
            'VITAMIN D': {'min': 100, 'max': 5000, 'unit': 'IU'}
        }

    def normalize_drug_name(self, name: str) -> str:
        """Convert drug name variations to canonical form."""
        name_upper = name.upper().strip()
        for canonical, aliases in self.drug_aliases.items():
            for alias in aliases:
                if alias in name_upper:
                    return canonical
        return name_upper

    def extract_combination_drug(self, text: str) -> List[Dict]:
        """Extract CALCIUM + VITAMIN D combinations with any amounts."""
        pattern = r'''
            ([A-Za-z]+(?:[\s\n]+[A-Za-z0-9]+)*)
            [\s\n]*
            (\d+(?:\.\d+)?)
            [\s\n]*
            (MG|GM|G|MCG|mg|gm|g|mcg)
            [\s\n]*
            \+
            [\s\n]*
            ([A-Za-z]+(?:[\s\n]+[A-Za-z0-9]+)*)
            [\s\n]*
            (\d+(?:\.\d+)?)
            [\s\n]*
            (IU|MCG|MG|iu|mcg|mg)
        '''
        
        results = []
        match = re.search(pattern, text, re.VERBOSE | re.IGNORECASE)
        
        if match:
            results.append({
                'name': self.normalize_drug_name(match.group(1)),
                'amount': float(match.group(2)),
                'unit': match.group(3).upper(),
                'original_text': f"{match.group(1)} {match.group(2)}{match.group(3)}"
            })
            
            results.append({
                'name': self.normalize_drug_name(match.group(4)),
                'amount': float(match.group(5)),
                'unit': match.group(6).upper(),
                'original_text': f"{match.group(4)} {match.group(5)}{match.group(6)}"
            })
        
        return results

    def validate_dosage(self, drug_name: str, amount: float, unit: str) -> Dict:
        """Validate extracted amount against expected ranges."""
        normalized = self.normalize_drug_name(drug_name)
        
        if normalized not in self.validation_ranges:
            return {'valid': None, 'message': f"No validation rules for {drug_name}"}
        
        expected = self.validation_ranges[normalized]
        
        if unit != expected['unit']:
            return {
                'valid': False,
                'message': f"Wrong unit: expected {expected['unit']}, got {unit}"
            }
        
        is_in_range = expected['min'] <= amount <= expected['max']
        
        return {
            'valid': is_in_range,
            'message': "Valid dosage" if is_in_range else "Out of range",
            'range': f"{expected['min']}-{expected['max']} {expected['unit']}"
        }

    def parse_prescription(self, text: str) -> Dict:
        """Extract and validate drug prescription."""
        drugs = self.extract_combination_drug(text)
        
        if not drugs:
            return {'success': False, 'drugs': [], 'error': 'Could not parse'}
        
        for drug in drugs:
            drug['validation'] = self.validate_dosage(
                drug['name'], drug['amount'], drug['unit']
            )
        
        return {'success': True, 'drugs': drugs}

class MedicalReportParser:
    def __init__(self):
        # Define stopwords and unnecessary terms commonly found in medical reports
        self.stopwords = {
            # Administrative terms
            'print', 'date', 'time', 'login', 'page', 'voucher', 'prescription', 'saved', 'by',
            'hospital', 'information', 'services', 'unit', 'department', 'visit', 'summary',
            'jawaharlal', 'institute', 'postgraduate', 'medical', 'education', 'research',
            'jipmer', 'dhanvantri', 'nagar', 'puducherry', 'glomerular', 'clinic', 'Jipmer', 'JIPMER',

            #names of the doctors
            'dr priyamvada ps', 'priyamvada ps', 'priyamvada', 'dr priyamvada', 'dr.priyamvada p.s',
            'dr swathy raju', 'swathy raju', 'swathy', 'dr swathy',
            'dr sreejith parameswaran', 'sreejith parameswaran', 'sreejith', 'dr sreejith', 'drsreejith',
            'dr sabarinath', 'sabarinath',
            'dr karthikeyan', 'karthikeyan',
            'dr gowri', 'gowri', 'dr.gowri',
            'dr rahul thakur', 'rahul', 'thakur', 'rahul thakur', 'dr.rahul thakur',
            'jawaharlal institute of postgraduate medical education & research'
        }
    
    def extract_patient_demographics(self, text: str) -> Dict[str, Any]:
        """Extract patient age and sex from the document header"""
        demographics = {}
        
        # Multiple patterns to try, from most specific to most general
        patterns = [
            # Pattern 1: Look for the exact structure from your PDF
            r'Age/Sex\s+Address\s+H-\d+\s+\d{2}/\d{2}/\d{4}\s+(\d+)/([MF])',
            
            # Pattern 2: More flexible - Age/Sex followed by various content, then age/sex
            r'Age/Sex.*?(\d+)/([MF])\s*\n.*?PANRUTI',
            
            # Pattern 3: Look for age/sex pattern near the beginning of document
            r'H-\d+\s+\d{2}/\d{2}/\d{4}\s+(\d+)/([MF])',
            
            # Pattern 4: Very simple - just find any age/sex pattern near the top
            r'(\d+)/([MF])\s*\n.*?TAMILNADU',
            
            # Pattern 5: Find age/sex anywhere in first 500 characters
            r'(\d+)/([MF])',
        ]
        
        # Try each pattern
        for i, pattern in enumerate(patterns):
            # For pattern 5, only look in first 500 characters to avoid false matches
            search_text = text[:500] if i == 4 else text
            
            match = re.search(pattern, search_text, re.IGNORECASE | re.DOTALL)
            if match:
                try:
                    age = int(match.group(1))
                    sex = match.group(2).upper()
                    # Validate that age is reasonable (between 1 and 120)
                    if 1 <= age <= 120 and sex in ['M', 'F']:
                        demographics['age'] = age
                        demographics['sex'] = sex
                        demographics['pattern_matched'] = f'pattern_{i+1}'
                        break
                except (ValueError, IndexError):
                    continue
        
        return demographics
    
    def remove_hospital_headers(self, text: str) -> str:
        """Remove hospital header information and footers from each page"""
        # Remove the standard JIPMER header that appears on each page
        header_patterns = [
            r'Jawaharlal Institute of Postgraduate Medical Education & Research\s*\(JIPMER\)\s*Dhanvantri Nagar, Puducherry - 605009\.\s*Hospital Information Services Unit\s*Department Of GLOMERULAR DISEASES CLINIC - OP Visit Summary',
            r'Jawaharlal Institute.*?OP Visit Summary',
            r'JIPMER.*?Visit Summary',
        ]
        
        cleaned_text = text
        for pattern in header_patterns:
            cleaned_text = re.sub(pattern, '', cleaned_text, flags=re.DOTALL | re.IGNORECASE)
        
        # Enhanced footer removal patterns
        footer_patterns = [
            # Original pattern
            r'Print Date & Time\s*:\s*Page \d+ of \d+\s*\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}[a-z]*Login\s*:',
            
            # More comprehensive patterns to catch variations
            r'Print Date & Time\s*:\s*Page \d+ of \d+\s*\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}[a-z]*Login\s*:\s*[a-zA-Z0-9.]*',
            
            # Pattern for just the login line
            r'Login\s*:\s*[a-zA-Z0-9.]*',
            
            # Pattern for page numbers with date/time
            r'Page \d+ of \d+\s*\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}[a-z]*',
            
            # Pattern for print date line
            r'Print Date & Time\s*:\s*',
            
            # Pattern to catch the specific format from your PDF
            r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}drsreejithLogin\s*:',
            
            # Pattern to catch any login with username
            r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}[a-z]*Login\s*:\s*',
            
            # More general patterns for footer elements
            r'Page \d+ of \d+',
            r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}[a-z]*',
        ]
        
        for pattern in footer_patterns:
            cleaned_text = re.sub(pattern, '', cleaned_text, flags=re.IGNORECASE)
        
        # Remove any remaining standalone login references
        cleaned_text = re.sub(r'Login\s*:', '', cleaned_text, flags=re.IGNORECASE)
        
        # Clean up multiple consecutive newlines that might result from removals
        cleaned_text = re.sub(r'\n\s*\n\s*\n+', '\n\n', cleaned_text)
        
        return cleaned_text.strip()
    
    def clean_prescription_text(self, text: str) -> str:
        """Clean prescription text by removing headers and unwanted content including footer elements"""
        lines = text.split('\n')
        cleaned_lines = []
        
        for line in lines:
            line = line.strip()
            
            if not line:
                continue
            
            # Skip hospital headers
            if any(keyword in line for keyword in ['Jawaharlal Institute', 'JIPMER', 'Dhanvantri Nagar', 'Hospital Information', 'GLOMERULAR DISEASES CLINIC']):
                continue
            
            # Enhanced footer removal for prescription section
            skip_patterns = [
                r'Print Date.*?Time',
                r'Page \d+ of \d+',
                r'\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}:\d{2}',
                r'Login\s*:',
                r'drsreejith',
                r'saispandana\.g',
                r'Prescription Saved By'
            ]
            
            should_skip = False
            for pattern in skip_patterns:
                if re.search(pattern, line, re.IGNORECASE):
                    should_skip = True
                    break
            
            if not should_skip:
                cleaned_lines.append(line)
        
        return '\n'.join(cleaned_lines)
    
    def clean_procedure_text(self, text: str) -> str:
        """Clean procedure plan text including footer elements"""
        lines = text.split('\n')
        cleaned_lines = []
        
        for line in lines:
            line = line.strip()
            
            # Skip empty lines
            if not line:
                continue
            
            # Skip hospital headers and footers
            skip_keywords = [
                'Jawaharlal Institute', 'JIPMER', 'Dhanvantri Nagar', 
                'Hospital Information', 'GLOMERULAR DISEASES CLINIC', 
                'OP Visit Summary'
            ]
            
            if any(keyword in line for keyword in skip_keywords):
                continue
            
            # Skip page markers, login info, and date/time stamps
            skip_patterns = [
                r'^\s*(Page \d+ of \d+)',
                r'Print Date.*?Time',
                r'^\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}:\d{2}',
                r'Login\s*:',
                r'drsreejith'
            ]
            
            should_skip = False
            for pattern in skip_patterns:
                if re.match(pattern, line, re.IGNORECASE):
                    should_skip = True
                    break
            
            if not should_skip:
                cleaned_lines.append(line)
        
        return '\n'.join(cleaned_lines)
    
    def extract_diagnosis(self, text: str) -> Dict[str, Any]:
        """Extract diagnosis information"""
        diagnosis = {}
        
        # Provisional Diagnosis
        prov_match = re.search(r'Provisional Diagnosis[:\s]+(.*?)(?=Patient History|Chief|Final Diagnosis|Present|General|\n\s*\n)', text, re.DOTALL | re.IGNORECASE)
        if prov_match:
            diagnosis['provisional_diagnosis'] = prov_match.group(1).strip()
        
        # Final Diagnosis
        final_match = re.search(r'Final Diagnosis[:\s]+(.*?)(?=Patient History|Chief|Present|General|\n\s*\n)', text, re.DOTALL | re.IGNORECASE)
        if final_match:
            diagnosis['final_diagnosis'] = final_match.group(1).strip()
        
        return diagnosis
    
    def extract_patient_history(self, text: str) -> Dict[str, Any]:
        """Extract patient history with improved Present Illness extraction and footer filtering"""
        history = {}
        
        # Patient History block - capture everything from "Patient History" to "General Examination"
        hist_match = re.search(r'Patient History\s*:\s*(.*?)(?=General\s+Examination|Investigation)', text, re.DOTALL | re.IGNORECASE)
        if hist_match:
            full_history_text = hist_match.group(1).strip()
            
            # Remove footer elements from history text before processing
            footer_patterns = [
                r'Print Date & Time\s*:\s*',
                r'Page \d+ of \d+',
                r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}[a-z]*',
                r'Login\s*:\s*[a-zA-Z0-9.]*',
                r'drsreejithLogin',
            ]
            
            for pattern in footer_patterns:
                full_history_text = re.sub(pattern, '', full_history_text, flags=re.IGNORECASE)
            
            # Clean up extra whitespace
            full_history_text = re.sub(r'\s+', ' ', full_history_text).strip()
            
            history['full_history'] = full_history_text
            
            # Within the cleaned Patient History block, find specific subsections
            
            # Chief Complaints - look for the specific pattern in your document
            cc_match = re.search(r'Chief\s*Complaints?\s*(.*?)(?=Present\s+Illness|General\s+Examination|\n\s*[A-Z])', full_history_text, re.DOTALL | re.IGNORECASE)
            if cc_match:
                cc_text = cc_match.group(1).strip()
                # Clean up the chief complaints text
                cc_lines = []
                for line in cc_text.split('\n'):
                    line = line.strip()
                    if line and not line.startswith('SENTHAMIZH') and line != 'SENTHAMIZH 28Y/F':
                        cc_lines.append(line)
                if cc_lines:
                    history['chief_complaints'] = '\n'.join(cc_lines)
            
            # Present Illness - improved extraction
            # Look for "Present" followed by "Illness" (they might be on different lines)
            pi_patterns = [
                # Pattern 1: "Present Illness" on same line
                r'Present\s+Illness\s*(.*?)(?=General\s+Examination|Investigation|\n\s*[A-Z][a-z]+\s+[A-Z])',
                # Pattern 2: "Present" and "Illness" might be separated
                r'Present\s*\n?\s*Illness\s*(.*?)(?=General\s+Examination|Investigation|\n\s*[A-Z][a-z]+\s+[A-Z])',
                # Pattern 3: More flexible matching
                r'Present[^:]*?Illness[^:]*?[:\s]*(.*?)(?=General\s+Examination|Investigation)'
            ]
            
            for pattern in pi_patterns:
                pi_match = re.search(pattern, full_history_text, re.DOTALL | re.IGNORECASE)
                if pi_match:
                    pi_text = pi_match.group(1).strip()
                    if pi_text:
                        history['present_illness'] = pi_text
                        break
        
        return history
    
    def parse_general_examination(self, text: str) -> Dict[str, Any]:
        """Parse general examination into structured format - handles both tabular and text formats"""
        structured_exam = {}
        
        # First try to parse tabular format (like the image you showed)
        tabular_parsed = self.parse_tabular_examination(text)
        if tabular_parsed:
            structured_exam.update(tabular_parsed)
        
        # If tabular parsing didn't work or only got partial data, try text-based patterns
        if not structured_exam or len(structured_exam) < 3:  # Less than 3 vital signs found
            text_parsed = self.parse_text_examination(text)
            # Merge text-based results, giving priority to tabular results
            for key, value in text_parsed.items():
                if key not in structured_exam or not structured_exam[key]:
                    structured_exam[key] = value
        
        # If we couldn't parse specific components, store the raw text
        if not structured_exam:
            # Clean the raw text and store it
            cleaned_text = self.remove_stopwords_from_text(text)
            if cleaned_text.strip():
                structured_exam['raw_examination'] = cleaned_text
        
        return structured_exam
    
    def parse_tabular_examination(self, text: str) -> Dict[str, Any]:
        """Parse tabular format examination data - UPDATED to include Hydration"""
        structured_exam = {}
        
        # Patterns for tabular format where parameter and value are on same line
        tabular_patterns = {
            'BP': [
                r'BP\s+(\d+/\d+)',
                r'Blood\s*Pressure\s+(\d+/\d+)'
            ],
            'Pulse': [
                r'Pulse\s+(\d+\s*bpm)',
                r'Pulse\s+(\d+)\s+.*?(?:Pulse\s*Comment|Respiration)',
                r'PR\s+(\d+\s*bpm)'
            ],
            'Respiration': [
                r'Respiration\s+(\d+\s*bpm)',
                r'Respiration\s+(\d+)\s+.*?(?:Respiration\s*Comment|Weight)',
                r'RR\s+(\d+\s*bpm)'
            ],
            'Weight': [
                r'Weight\s+(\d+(?:\.\d+)?kg)',
                r'Weight\s+(\d+(?:\.\d+)?)\s*kg',
                r'Wt\s+(\d+(?:\.\d+)?kg)'
            ],
            'Temperature': [
                r'Temperature\s+(\d+(?:\.\d+)?\s*(?:°F|°C|F|C))',
                r'Temp\s+(\d+(?:\.\d+)?\s*(?:°F|°C|F|C))'
            ],
            # ADDED: Hydration patterns
            'Hydration': [
                r'Hydration\s+([^\n\r]*?)(?=\s+Appearance|\s+BP|\s+Pulse|\s*$|\n)',
                r'Hydration\s+(.+?)(?=Appearance|BP|Pulse|Weight|Temperature|$)',
                r'Hydration[:\s]+([A-Za-z\s]+?)(?=\s*\n|\s*$)'
            ]
        }
        
        # Search for each vital sign in tabular format
        for key, pattern_list in tabular_patterns.items():
            for pattern in pattern_list:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    value = match.group(1).strip()
                    structured_exam[key] = value
                    break
        
        # Extract comments for pulse and respiration with more flexible patterns
        # Pulse Comment - look for "Pulse Comment" followed by value until next field or newline
        pulse_comment_patterns = [
            r'Pulse\s*Comment\s+([^\n\r]*?)(?=\s+Respiration|\s+Weight|\s*$|\n)',
            r'Pulse\s*Comment\s+(.+?)(?=Respiration|Weight|$)',
            r'Pulse\s+\d+\s+bpm\s+Pulse\s*Comment\s+([^\n\r]+?)(?=\s+Respiration|\s*$)'
        ]
        
        for pattern in pulse_comment_patterns:
            pulse_comment_match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if pulse_comment_match:
                comment = pulse_comment_match.group(1).strip()
                if comment and comment.upper() != 'NIL':
                    structured_exam['Pulse_Comment'] = comment
                    break
        
        # Respiration Comment - similar flexible approach
        respiration_comment_patterns = [
            r'Respiration\s*Comment\s+([^\n\r]*?)(?=\s+Weight|\s+Temperature|\s*$|\n)',
            r'Respiration\s*Comment\s+(.+?)(?=Weight|Temperature|Appearance|$)',
            r'Respiration\s+\d+\s+bpm\s+Respiration\s*Comment\s+([^\n\r]+?)(?=\s+Weight|\s*$)'
        ]
        
        for pattern in respiration_comment_patterns:
            respiration_comment_match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if respiration_comment_match:
                comment = respiration_comment_match.group(1).strip()
                if comment and comment.upper() != 'NIL':
                    structured_exam['Respiration_Comment'] = comment
                    break
        
        # Extract appearance with more comprehensive patterns including typo handling
        appearance_patterns = [
            # Pattern for the specific format in this PDF: "Apperance" on one line, description on next
            r'Apperance\s*\n\s*([^\n\r]+?)(?=\s*$|\n\s*\n|\n\s*[A-Z])',
            # Standard "Appearance" patterns
            r'Appearance\s+([^\n\r]+?)(?=\s*$|\n\s*\n|\n\s*[A-Z])',
            # Pattern that captures multi-word appearance descriptions
            r'(?:Appearance|Apperance)\s+((?:[a-zA-Z]+\s+)*[a-zA-Z]+(?:\s+[a-zA-Z]+)*?)(?=\s*$|\n)',
            # More flexible pattern for appearance in table
            r'(?:Appearance|Apperance)\s+(.+?)(?=\n|$)',
            # Pattern to catch appearance at the end of examination block
            r'(?:kg|bpm)\s+(?:Appearance|Apperance)\s+(.+?)(?=\s*$|\n)',
            # Pattern for when appearance description is on the next line
            r'(?:Appearance|Apperance)\s*\n\s*(.+?)(?=\s*$|\n\s*\n)'
        ]
        
        for pattern in appearance_patterns:
            appearance_match = re.search(pattern, text, re.IGNORECASE)
            if appearance_match:
                appearance = appearance_match.group(1).strip()
                if appearance and len(appearance) > 2:
                    # Clean up the appearance text
                    appearance = re.sub(r'\s+', ' ', appearance)
                    structured_exam['Appearance'] = appearance
                    break
        
        return structured_exam
    
    def parse_text_examination(self, text: str) -> Dict[str, Any]:
        """Parse text-based examination format - UPDATED to include Hydration"""
        structured_exam = {}
        
        # Common patterns for vital signs and measurements in text format
        patterns = {
            'BP': [
                r'BP\s*[:\-]?\s*(\d+/\d+)',
                r'Blood\s*Pressure\s*[:\-]?\s*(\d+/\d+)',
                r'(\d+/\d+)\s*mmHg'
            ],
            'Pulse': [
                r'Pulse\s*[:\-]?\s*(\d+\s*(?:bpm|per\s*min|/min)?)',
                r'PR\s*[:\-]?\s*(\d+\s*(?:bpm|per\s*min|/min)?)',
                r'Heart\s*Rate\s*[:\-]?\s*(\d+\s*(?:bpm|per\s*min|/min)?)'
            ],
            'Respiration': [
                r'Respiration\s*[:\-]?\s*(\d+\s*(?:bpm|per\s*min|/min|breaths)?)',
                r'RR\s*[:\-]?\s*(\d+\s*(?:bpm|per\s*min|/min|breaths)?)',
                r'Respiratory\s*Rate\s*[:\-]?\s*(\d+\s*(?:bpm|per\s*min|/min|breaths)?)'
            ],
            'Temperature': [
                r'Temperature\s*[:\-]?\s*(\d+(?:\.\d+)?\s*(?:°F|°C|F|C)?)',
                r'Temp\s*[:\-]?\s*(\d+(?:\.\d+)?\s*(?:°F|°C|F|C)?)',
                r'(\d{2,3}(?:\.\d+)?\s*(?:°F|°C|F|C))'
            ],
            'Weight': [
                r'Weight\s*[:\-]?\s*(\d+(?:\.\d+)?\s*(?:kg|kgs|pounds|lbs)?)',
                r'Wt\s*[:\-]?\s*(\d+(?:\.\d+)?\s*(?:kg|kgs|pounds|lbs)?)',
                r'(\d+(?:\.\d+)?\s*kg)'
            ],
            # ADDED: Hydration patterns for text format
            'Hydration': [
                r'Hydration\s*[:\-]?\s*([A-Za-z\s]+?)(?=\s*BP|\s*Pulse|\s*Temperature|\s*Weight|\n\s*\n)',
                r'Fluid\s*Status\s*[:\-]?\s*([A-Za-z\s]+?)(?=\s*BP|\s*Pulse|\n)',
                r'Hydration\s*[:\-]?\s*([A-Za-z\s]+?)(?=\n|$)'
            ]
        }
        
        # Search for each vital sign
        for key, pattern_list in patterns.items():
            for pattern in pattern_list:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    value = match.group(1).strip()
                    # Clean up the value
                    value = re.sub(r'\s+', ' ', value)
                    structured_exam[key] = value
                    break
        
        # Extract appearance/general condition from text
        appearance_patterns = [
            r'(?:Appearance|General\s*Condition|Physical\s*Appearance)\s*[:\-]?\s*(.*?)(?=BP|Pulse|Temperature|Weight|\n\s*\n)',
            r'(?:no|absence\s*of|without)\s*(edema|pallor|icterus|cyanosis|jaundice)',
            r'(edema|pallor|icterus|cyanosis|jaundice)\s*(?:present|absent|negative|positive)',
            r'(well\s*nourished|poorly\s*nourished|healthy\s*appearing|ill\s*appearing)'
        ]
        
        appearance_findings = []
        for pattern in appearance_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE | re.DOTALL)
            for match in matches:
                finding = match.group(1).strip() if match.group(1) else match.group(0).strip()
                if finding and len(finding) > 2:
                    # Clean the finding
                    finding = re.sub(r'\s+', ' ', finding)
                    appearance_findings.append(finding)
        
        if appearance_findings:
            # Remove duplicates and join
            unique_findings = list(set(appearance_findings))
            structured_exam['Appearance'] = ', '.join(unique_findings)
        
        return structured_exam
    
    def extract_examination(self, text: str) -> Dict[str, Any]:
        """Extract examination findings with structured general examination"""
        examination = {}
        
        # General Examination - enhanced to parse into structured format
        gen_match = re.search(r'General\s*Examination[:\s]+(.*?)(?=Systemic|Investigation|Procedure|\n\s*\n)', text, re.DOTALL | re.IGNORECASE)
        if gen_match:
            gen_text = gen_match.group(1).strip()
            # Parse into structured format
            structured_gen_exam = self.parse_general_examination(gen_text)
            if structured_gen_exam:
                examination['general_examination'] = structured_gen_exam
        
        # Systemic Examination
        sys_match = re.search(r'Systemic\s*Examination[:\s]+(.*?)(?=Investigation|Procedure|\n\s*\n)', text, re.DOTALL | re.IGNORECASE)
        if sys_match:
            sys_text = sys_match.group(1).strip()
            examination['systemic_examination'] = self.remove_stopwords_from_text(sys_text)
        
        return examination
    
    def remove_stopwords_from_text(self, text: str) -> str:
        """Remove stopwords and unnecessary terms from text"""
        if not text:
            return text
        
        # Split into words and filter out stopwords
        words = re.findall(r'\b\w+\b', text.lower())
        filtered_words = []
        
        for word in words:
            # Keep the word if it's not a stopword and has medical relevance
            if (word not in self.stopwords and 
                len(word) > 2 and 
                not word.isdigit() and
                not re.match(r'^\d+$', word)):
                filtered_words.append(word)
        
        # Reconstruct text maintaining original structure but with filtered content
        result_text = text
        
        # Remove common administrative phrases entirely
        admin_phrases = [
            r'Print Date & Time\s*:.*?Login\s*:.*?\n',
            r'Page \d+ of \d+',
            r'Voucher No\s*:.*?\n',
            r'Prescription Saved By.*?\n',
            r'MCI No\s*:.*?\n',
            r'Prescription Type\s*:.*?\n'
        ]
        
        for phrase in admin_phrases:
            result_text = re.sub(phrase, '', result_text, flags=re.IGNORECASE | re.DOTALL)
        
        # Clean up whitespace
        result_text = re.sub(r'\s+', ' ', result_text).strip()
        
        return result_text
    
    def extract_procedure_plan(self, text: str) -> Dict[str, Any]:
        """Extract procedure plan - improved to capture complete section"""
        procedure = {}
        
        # Find Procedure Plan section start
        proc_patterns = [
            r'Procedure\s*Plan\s*[:\s]*',
            r'Treatment\s*Plan\s*[:\s]*'
        ]
        
        proc_start = None
        for pattern in proc_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                proc_start = match
                break
        
        if not proc_start:
            return procedure
        
        # Find the next major section after Procedure Plan
        remaining_text = text[proc_start.end():]
        
        # Look for the next section header
        section_end_patterns = [
            r'\n\s*Prescription\s*[:\s]*',
            r'\n\s*Form\s*\n',
            r'\n\s*Remarks\s*[:\s]*',
            r'\n\s*Print Date',
        ]
        
        end_position = len(remaining_text)  # Default to end of text
        
        for pattern in section_end_patterns:
            match = re.search(pattern, remaining_text, re.IGNORECASE)
            if match:
                end_position = min(end_position, match.start())
        
        # Extract procedure text
        proc_text = remaining_text[:end_position].strip()
        
        if proc_text:
            # Clean up the extracted text
            proc_text = self.clean_procedure_text(proc_text)
            proc_text = self.remove_stopwords_from_text(proc_text)
            procedure['plan'] = proc_text
        
        return procedure
    
    def extract_prescription(self, text: str) -> Dict[str, Any]:
        """Extract prescription information - enhanced to capture all medications"""
        prescription = {}
        
        # Find Prescription section start
        presc_start = re.search(r'Prescription\s*[:\s]*', text, re.IGNORECASE)
        if not presc_start:
            return prescription
        
        # Find the end of prescription section (until Remarks)
        remaining_text = text[presc_start.end():]
        
        # Look for Remarks section or end of document
        remarks_match = re.search(r'\n\s*Remarks\s*[:\s]*', remaining_text, re.IGNORECASE)
        if remarks_match:
            presc_text = remaining_text[:remarks_match.start()].strip()
        else:
            # If no remarks found, look for other end markers
            end_patterns = [
                r'\n\s*Print Date',
                r'\n\s*Page \d+ of \d+',
                r'\n\s*Login\s*:'
            ]
            
            end_position = len(remaining_text)
            for pattern in end_patterns:
                match = re.search(pattern, remaining_text, re.IGNORECASE)
                if match:
                    end_position = min(end_position, match.start())
            
            presc_text = remaining_text[:end_position].strip()
        
        if presc_text:
            # Clean prescription text first
            presc_text = self.clean_prescription_text(presc_text)
            
            # Extract medications from the prescription text
            medications = self.parse_medications(presc_text)
            if medications:
                prescription['medications'] = medications
        
        return prescription
    
    def parse_medications(self, text: str) -> List[Dict[str, Any]]:
        """Parse medications with improved handling of CAP/TAB forms, combination drugs, and fractional frequencies"""
        def _collapse_spaces(s: str) -> str:
            return re.sub(r"\s+", " ", s).strip()

        def _normalize_calcium_vitd(name: str) -> str:
            # Upper-case for matching, preserve original returned canonical string
            u = _collapse_spaces(name).upper()
            # Flexible plus and spacing, handle CAL/CALCIUM and VIT/VITAMIN D/D3 with optional spaces
            cal_vitd_patterns = [
                r"CAL(?:CIUM)?\b\s*\+\s*VIT(?:AMIN)?\s*D\s*3?\b",
                r"VIT(?:AMIN)?\s*D\s*3?\b\s*\+\s*CAL(?:CIUM)?\b",
                r"^CAL\s*\+\s*VIT\s*D\s*3?\b",
                r"CAL(?:CIUM)?\b\s*\+\s*VIT\s*D\s*3?\b",
                r"CAL\b\s*\+\s*VITAMIN\s*D\s*3?\b",
            ]
            for pat in cal_vitd_patterns:
                if re.search(pat, u, re.IGNORECASE):
                    return "CALCIUM + VITAMIN D"
            return _collapse_spaces(name)

        def _normalize_release_modifier(name: str) -> str:
            # Treat "METOPROLOL XL" and "METOPROLOL - XL" the same, likewise for XR/SR
            n = _collapse_spaces(name)
            # Remove optional hyphen before modifiers and normalize spacing
            n = re.sub(r"\s*-\s*(XL|XR|SR)\b", r" \1", n, flags=re.IGNORECASE)
            # Collapse multiple spaces again
            n = _collapse_spaces(n)
            return n

        medications = []
        lines = text.split('\n')
        
        # Pre-process lines to handle multi-line drug names (like CALCIUM 500MG + VITAMIN D3 \n 250IU)
        processed_lines = []
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if not line:
                i += 1
                continue
            
            # Check if this line starts with a serial number (medication entry)
            if re.match(r'^\d+\s+(ORAL|IV|IM|TOPICAL)', line, re.IGNORECASE):
                # Check if the next line continues the drug name (starts with a strength unit or number)
                if i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    # If next line starts with a number followed by unit (like "250IU"), it's part of drug name
                    if re.match(r'^\d+\s*(?:MG|GM|G|ML|MCG|IU)', next_line, re.IGNORECASE):
                        # Merge the lines
                        line = line + ' ' + next_line
                        i += 1  # Skip the next line since we merged it
                    # Also handle spillover where line ends/contains '+' and next line starts with VIT/VITAMIN
                    elif ('+' in line) and re.match(r'^(VIT|VITAMIN)', next_line, re.IGNORECASE):
                        line = line + ' ' + next_line
                        i += 1
                
                processed_lines.append(line)
            else:
                processed_lines.append(line)
            
            i += 1
        
        # Now parse the processed lines
        for line in processed_lines:
            line = line.strip()
            if not line:
                continue
            
            # Skip header lines and administrative content
            skip_keywords = ['SR.NO', 'ROUTE', 'DRUGS', 'FORM', 'STRENGTH', 'FREQUENCY', 'DURATION', 'AVAILABILITY', 
                           'Voucher No', 'Prescribed By', 'MCI No', 'Prescription Type', 'Instructions']
            if any(keyword in line.upper() for keyword in skip_keywords):
                continue
            
            # Enhanced medication parsing patterns with support for combination drugs and fractional frequencies
            med_patterns = [
                # Pattern 1: Combination drugs with embedded strengths (e.g., CALCIUM 500MG + VITAMIN D3 250IU)
                r'^(\d+)\s+(ORAL|IV|IM|TOPICAL)\s+([A-Z\s]+\d+\s*(?:MG|GM|G|ML|MCG|IU)\s*\+\s*[A-Z0-9\s]+\d+\s*(?:MG|GM|G|ML|MCG|IU))\s+(ORAL|IV|IM|TOPICAL)\s+(MG|GM|G|ML|MCG|IU)\s*(\d+)\s+([\d\-/]+)\s+(Available|Not Available)\s*(CAP/TA|CAP/TAB|TAB|CAP)',
                
                # Pattern 2: Standard pattern with fractional frequency support
                r'^(\d+)\s+(ORAL|IV|IM|TOPICAL)\s+(TAB|CAP|INJ|CAP/TA|CAP/TAB|TABLET|CAPSULE)\s+([A-Z0-9][A-Z0-9\s\-/()]+?)\s+([\d.]+\s*(?:MG|GM|G|ML|MCG|IU))\s+(?:MG\s+)?([\d\-/]+)\s+(\d+)\s+(Available|Not Available)\s*',
                
                # Pattern 3: More specific for CAP/TA format (will be converted to CAP/TAB)
                r'^(\d+)\s+(ORAL|IV|IM|TOPICAL)\s+(CAP/TA)\s+([A-Z0-9][A-Z0-9\s\-/()]+?)\s+([\d.]+\s*(?:MG|GM|G|ML|MCG|IU))\s*(?:MG\s+)?([\d\-/]+)\s+(\d+)\s+(Available|Not Available)',
                
                # Pattern 4: Alternative format with fractional frequencies
                r'^(\d+)\s+([A-Z0-9][A-Z0-9\s\-/()]+?)\s+([\d.]+\s*(?:MG|GM|G|ML|MCG|IU))\s+(ORAL|IV|IM|TOPICAL)\s+(?:MG\s+)?(\d+)\s+([\d\-/]+)\s+(Available|Not Available)\s+(CAP/TA|CAP/TAB|TAB|CAP)',
            ]
            
            for i, pattern in enumerate(med_patterns):
                match = re.search(pattern, line, re.IGNORECASE)
                if match:
                    groups = match.groups()
                    
                    # Handle different pattern structures
                    if i == 0:  # Combination drug pattern
                        # Extract the full combination drug name with embedded strengths
                        full_drug_name = groups[2].strip()
                        serial_num = int(groups[0]) if groups[0].isdigit() else 0
                        route_val = groups[1].upper()
                        form_val = groups[8].upper().replace('CAP/TA', 'CAP/TAB')
                        frequency_val = groups[6] if len(groups) > 6 else ''
                        duration_val = int(groups[5]) if len(groups) > 5 and groups[5].isdigit() else 0
                        availability_val = groups[7] if len(groups) > 7 else 'Unknown'

                        combo_norm = re.sub(r'\s+', ' ', full_drug_name)
                        # Use dynamic DrugExtractor to parse the combination robustly
                        extractor = DrugExtractor()
                        extracted = extractor.extract_combination_drug(combo_norm)
                        cal_mg = None
                        vitd_iu = None
                        for d in extracted:
                            name = extractor.normalize_drug_name(d.get('name', ''))
                            amount = d.get('amount')
                            unit = (d.get('unit') or '').upper()
                            if name == 'CALCIUM' and amount is not None and unit:
                                # Normalize grams to MG for calcium
                                if unit in ('G', 'GM'):
                                    try:
                                        cal_mg = f"{float(amount)*1000:.0f}MG"
                                    except:
                                        cal_mg = f"{amount}MG"
                                elif unit in ('MG', 'MCG'):
                                    cal_mg = f"{amount}{unit}"
                                else:
                                    cal_mg = f"{amount}{unit}"
                            elif name == 'VITAMIN D' and amount is not None and unit:
                                # Keep IU/MCG/MG as extracted for Vitamin D
                                vitd_iu = f"{amount}{unit}"
                        # Fallback to previous heuristic if extractor didn't capture
                        if cal_mg is None or vitd_iu is None:
                            upper_combo = combo_norm.upper()
                            if cal_mg is None:
                                mg_match = re.search(r'(\d+(?:\.\d+)?)\s*MG\b', upper_combo)
                                if mg_match:
                                    cal_mg = f"{mg_match.group(1)}MG"
                            if vitd_iu is None:
                                iu_match = re.search(r'(\d+(?:\.\d+)?)\s*IU\b', upper_combo)
                                if iu_match:
                                    vitd_iu = f"{iu_match.group(1)}IU"

                            # Create two entries so they validate separately against CSV rows
                            cal_entry = {
                                'serial_number': serial_num,
                                'route': route_val,
                                'form': form_val,
                                'name': 'CALCIUM',
                                'strength': cal_mg or '',
                                'frequency': frequency_val,
                                'duration': duration_val,
                                'availability': availability_val,
                                'pattern_used': 'combination_split_A'
                            }

                            vitd_entry = {
                                'serial_number': serial_num,
                                'route': route_val,
                                'form': form_val,
                                'name': 'VITAMIN D',
                                'strength': vitd_iu or '',
                                'frequency': frequency_val,
                                'duration': duration_val,
                                'availability': availability_val,
                                'pattern_used': 'combination_split_B'
                            }

                            # Append both entries and move to next line
                            medications.append(cal_entry)
                            medications.append(vitd_entry)
                            break
                    elif i < 3:  # Patterns 2 and 3
                        med = {
                            'serial_number': int(groups[0]) if groups[0].isdigit() else 0,
                            'route': groups[1].upper(),
                            'form': groups[2].upper().replace('CAP/TA', 'CAP/TAB'),
                            'name': groups[3].strip(),
                            'strength': groups[4].strip(),
                            'frequency': groups[5] if len(groups) > 5 else '',
                            'duration': int(groups[6]) if len(groups) > 6 and groups[6].isdigit() else 0,
                            'availability': groups[7] if len(groups) > 7 else 'Unknown',
                            'pattern_used': i + 1
                        }
                    else:  # Pattern 4 (different order)
                        med = {
                            'serial_number': int(groups[0]) if groups[0].isdigit() else 0,
                            'route': groups[3].upper(),
                            'form': groups[7].upper().replace('CAP/TA', 'CAP/TAB'),
                            'name': groups[1].strip(),
                            'strength': groups[2].strip(),
                            'frequency': groups[5] if len(groups) > 5 else '',
                            'duration': int(groups[4]) if len(groups) > 4 and groups[4].isdigit() else 0,
                            'availability': groups[6] if len(groups) > 6 else 'Unknown',
                            'pattern_used': i + 1
                        }
                    
                    # Clean up medication name for non-combination drugs
                    if i != 0:  # Don't process combination drugs through this logic
                        drug_name = med['name']
                        
                        # Handle combination drugs with + (e.g., embedded in name but not matched by pattern 1)
                        if '+' in drug_name:
                            # Split by + to get individual components
                            parts = drug_name.split('+')
                            cleaned_parts = []
                            for part in parts:
                                part = part.strip()
                                # Remove strength numbers and units (e.g., "500MG", "250IU")
                                part = re.sub(r'\d+\s*(?:MG|GM|G|ML|MCG|IU)\s*', '', part, flags=re.IGNORECASE).strip()
                                # Remove leading numbers
                                part = re.sub(r'^\d+\s*', '', part).strip()
                                # Normalize vitamin D variations
                                part = re.sub(r'VIT\s*D3?', 'VITAMIN D', part, flags=re.IGNORECASE)
                                part = re.sub(r'VITAMIN\s*D3?', 'VITAMIN D', part, flags=re.IGNORECASE)
                                if part:
                                    cleaned_parts.append(part)
                            # Reconstruct combination drug name
                            drug_name = ' + '.join(cleaned_parts).strip()
                        
                        # Remove common prefixes that appear before drug names
                        prefixes_to_remove = ['TA ', 'CAP ', 'TAB ']
                        for prefix in prefixes_to_remove:
                            if drug_name.startswith(prefix):
                                drug_name = drug_name[len(prefix):].strip()
                        
                        # Clean up spacing
                        drug_name = re.sub(r'\s+', ' ', drug_name).strip()
                        # Normalize release modifiers like XL/XR/SR with or without hyphen
                        drug_name = _normalize_release_modifier(drug_name)
                        # Collapse multiple spaces and normalize general casing/plus spacing
                        drug_name = _collapse_spaces(drug_name)
                        med['name'] = _normalize_calcium_vitd(drug_name)
                    else:
                        # Normalize combination: map any CAL/CALCIUM + VIT/VITAMIN D/D3 to canonical name
                        combo = med['name']
                        combo_norm = re.sub(r'\s+', ' ', combo.upper())
                        if re.search(r'CAL(?:CIUM)?\b.*\+.*VIT(?:AMIN)?\s*D\s*3?', combo_norm) or \
                           re.search(r'VIT(?:AMIN)?\s*D\s*3?.*\+.*CAL(?:CIUM)?\b', combo_norm) or \
                           re.search(r'^CAL\s*\+\s*VIT\s*D\s*3?\b', combo_norm):
                            med['name'] = 'CALCIUM + VITAMIN D'
                            # Extract calcium mg from the whole combination string
                            # Prefer the first MG value as calcium strength
                            mg_match = re.search(r'(\d+(?:\.\d+)?)\s*MG\b', combo_norm)
                            if mg_match:
                                med['strength'] = f"{mg_match.group(1)}MG"
                        # Ensure spacing normalized
                        med['name'] = _normalize_calcium_vitd(med['name'])

                    # If non-combo patterns still contain a Calcium + Vitamin D combination in the name/line,
                    # emit two split entries with extracted strengths (calcium MG and vitamin D IU/MCG)
                    if i != 0:
                        combo_line_upper = _collapse_spaces(line).upper()
                        if re.search(r'CAL(?:CIUM)?\b.*\+.*VIT(?:AMIN)?\s*D\s*3?', combo_line_upper) or \
                           re.search(r'VIT(?:AMIN)?\s*D\s*3?.*\+.*CAL(?:CIUM)?\b', combo_line_upper):
                            # Extract calcium amount (prefer MG or convert G/GM to MG)
                            cal_amount = None
                            cal_unit = None
                            mg_match = re.search(r'(\d+(?:\.\d+)?)\s*MG\b', combo_line_upper)
                            if mg_match:
                                cal_amount = mg_match.group(1)
                                cal_unit = 'MG'
                            else:
                                g_match = re.search(r'(\d+(?:\.\d+)?)\s*(G|GM)\b', combo_line_upper)
                                if g_match:
                                    try:
                                        cal_amount = f"{float(g_match.group(1))*1000:.0f}"
                                    except:
                                        cal_amount = g_match.group(1)
                                    cal_unit = 'MG'
                            # Extract Vitamin D amount (prefer IU, fallback to MCG/MG as-is)
                            vit_amount = None
                            vit_unit = None
                            iu_match = re.search(r'(\d+(?:\.\d+)?)\s*IU\b', combo_line_upper)
                            if iu_match:
                                vit_amount = iu_match.group(1)
                                vit_unit = 'IU'
                            else:
                                mcg_match = re.search(r'(\d+(?:\.\d+)?)\s*MCG\b', combo_line_upper)
                                if mcg_match:
                                    vit_amount = mcg_match.group(1)
                                    vit_unit = 'MCG'
                                else:
                                    mg2_match = re.search(r'(\d+(?:\.\d+)?)\s*MG\b', combo_line_upper)
                                    if mg2_match and not cal_amount:
                                        vit_amount = mg2_match.group(1)
                                        vit_unit = 'MG'

                            # Build two entries mirroring current med's meta fields
                            cal_entry = dict(med)
                            cal_entry['name'] = 'CALCIUM'
                            if cal_amount and cal_unit:
                                cal_entry['strength'] = f"{cal_amount}{cal_unit}"
                            cal_entry['pattern_used'] = 'combination_split_A_fallback'

                            vit_entry = dict(med)
                            vit_entry['name'] = 'VITAMIN D'
                            if vit_amount and vit_unit:
                                vit_entry['strength'] = f"{vit_amount}{vit_unit}"
                            vit_entry['pattern_used'] = 'combination_split_B_fallback'

                            medications.append(cal_entry)
                            medications.append(vit_entry)
                            break
                    
                    # Validation - ensure we have a valid drug name
                    if (med['name'] and 
                        len(med['name']) >= 2 and
                        med['name'] not in ['MG', 'TAB', 'CAP', 'ORAL', 'GM', 'G'] and
                        not med['name'].startswith('MG') and
                        not re.match(r'^\d+$', med['name'])):  # Not just numbers
                        medications.append(med)
                        break
            
            # Additional fallback for cases that don't match standard patterns
            if not any(med for med in medications if line.startswith(str(med.get('serial_number', '')))):
                # Try a very simple pattern for lines that might contain drugs
                simple_match = re.match(r'^(\d+)\s+.*?([A-Z]{2,}(?:\s+[A-Z0-9]+)*)\s+([\d.]+(?:MG|GM|G))', line, re.IGNORECASE)
                if simple_match:
                    drug_name = simple_match.group(2).strip()
                    
                    # Remove TA prefix if present
                    if drug_name.startswith('TA '):
                        drug_name = drug_name[3:].strip()
                    
                    if len(drug_name) >= 2 and drug_name not in ['MG', 'TAB', 'CAP', 'ORAL']:
                        med = {
                            'serial_number': int(simple_match.group(1)),
                            'route': 'UNKNOWN',
                            'form': 'UNKNOWN', 
                            'name': drug_name,
                            'strength': simple_match.group(3),
                            'frequency': 'UNKNOWN',
                            'duration': 0,
                            'availability': 'Unknown',
                            'pattern_used': 'fallback'
                        }
                        medications.append(med)
        
        return medications
    
    def clean_text_content(self, text: str) -> str:
        """Clean text content by normalizing whitespace and removing unwanted characters"""
        if not text:
            return text
        
        # Replace multiple newlines with single space or period where appropriate
        text = re.sub(r'\n\s*\n+', '. ', text)
        
        # Replace single newlines with spaces (but preserve intentional line breaks)
        text = re.sub(r'\n+', ' ', text)
        
        # Clean up multiple spaces
        text = re.sub(r'\s+', ' ', text)
        
        # Remove backslashes that aren't part of meaningful content
        text = re.sub(r'\\+', '', text)
        
        # Clean up punctuation spacing
        text = re.sub(r'\s*\.\s*\.+', '.', text)  # Multiple periods
        text = re.sub(r'\s*;\s*;+', ';', text)   # Multiple semicolons
        text = re.sub(r'\s*,\s*,+', ',', text)   # Multiple commas
        
        # Fix spacing around punctuation
        text = re.sub(r'\s+([,.;:])', r'\1', text)
        text = re.sub(r'([,.;:])\s*([A-Za-z])', r'\1 \2', text)
        
        # Remove administrative content patterns
        admin_patterns = [
            r'Print Date & Time\s*:.*?(?=\n|$)',
            r'Page \d+ of \d+.*?(?=\n|$)',
            r'Login\s*:.*?(?=\n|$)',
            r'Voucher No\s*:.*?(?=\n|$)',
            r'Prescription Saved By.*?(?=\n|$)',
            r'MCI No\s*:.*?(?=\n|$)'
        ]
        
        for pattern in admin_patterns:
            text = re.sub(pattern, '', text, flags=re.IGNORECASE)
        
        return text.strip()
    
    def clean_extracted_data(self, data: Any) -> Any:
        """Recursively clean all text content in extracted data"""
        if isinstance(data, dict):
            cleaned_dict = {}
            for key, value in data.items():
                cleaned_dict[key] = self.clean_extracted_data(value)
            return cleaned_dict
        elif isinstance(data, list):
            return [self.clean_extracted_data(item) for item in data]
        elif isinstance(data, str):
            return self.clean_text_content(data)
        else:
            return data

    def convert_to_json(self, text: str) -> str:
        """Convert medical report to JSON - FIXED: removed investigation field"""
        # First, extract demographics before cleaning (to preserve original format)
        demographics = self.extract_patient_demographics(text)
        
        # Then clean the text by removing hospital headers and footers
        cleaned_text = self.remove_hospital_headers(text)
        
        # Extract all sections from cleaned text (REMOVED investigation)
        diagnosis = self.extract_diagnosis(cleaned_text)
        history = self.extract_patient_history(cleaned_text)
        examination = self.extract_examination(cleaned_text)
        procedure = self.extract_procedure_plan(cleaned_text)
        prescription = self.extract_prescription(cleaned_text)
        
        # Build final JSON - REMOVED investigation field
        report = {
            'document_type': 'medical_prescription',
            'patient_demographics': demographics,
            'diagnosis': diagnosis,
            'patient_history': history,
            'examination': examination,
            'procedure_plan': procedure,
            'prescription': prescription,
            'processed_date': datetime.now().isoformat()
        }
        
        # Clean all extracted text content
        report = self.clean_extracted_data(report)
        
        return json.dumps(report, indent=2, ensure_ascii=False)

def extract_text_from_pdf(pdf_path):
    """Extract text from PDF with error handling"""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            text = ""
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return text
    except Exception as e:
        print(f"Error extracting text from PDF: {e}")
        return ""

def process_medical_report(pdf_text: str) -> str:
    """Process medical report and return JSON - no debug info"""
    parser = MedicalReportParser()
    return parser.convert_to_json(pdf_text)


# ✅ Hardcode your PDF file name here (it must be in the same folder as this script)
PDF_FILENAME = "CHANDRA.pdf"

if __name__ == "__main__":
    print("=" * 70)
    print("JIPMER PRESCRIPTION PARSER - SINGLE FILE DISPLAY MODE")
    print("=" * 70)
    print(f"PDF file: {PDF_FILENAME}\n")
    
    # Construct full path to the file (same directory as script)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    pdf_path = os.path.join(script_dir, PDF_FILENAME)
    
    # Check if the file exists
    if not os.path.exists(pdf_path):
        print(f"❌ PDF file not found: {pdf_path}")
        print(f"Please ensure {PDF_FILENAME} is in the same folder as this script.")
        exit(1)
    
    try:
        # Extract text from PDF
        print(f"Extracting text from {PDF_FILENAME}...")
        pdf_text = extract_text_from_pdf(pdf_path)
        
        if not pdf_text:
            print("❌ Failed to extract text from PDF. The file might be corrupted or empty.")
            exit(1)
        
        # Process the medical report
        print("Processing medical report...")
        json_output = process_medical_report(pdf_text)
        
        # Display the JSON output
        print("\n" + "=" * 70)
        print("EXTRACTED DATA (JSON):")
        print("=" * 70)
        print(json_output)
        
        print("\n" + "=" * 70)
        print(f"✓ Successfully processed: {PDF_FILENAME}")
        print("=" * 70)
    
    except Exception as e:
        print(f"❌ Error processing file: {e}")
        import traceback
        traceback.print_exc()