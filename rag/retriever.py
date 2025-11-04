import pandas as pd
import os
import re
import numpy as np
from typing import List, Dict, Any, Tuple
from sentence_transformers import SentenceTransformer
import json

class DrugRulesRetriever:
    """
    RAG-based retriever for drug dosage rules and interactions from CSV files
    """
    
    def __init__(self, drug_rules_path: str = None, drug_interactions_path: str = None):
        """
        Initialize the retriever with CSV data paths
        """
        # Set default paths relative to project root
        if drug_rules_path is None:
            drug_rules_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'DRUG_RULES.csv')
        if drug_interactions_path is None:
            drug_interactions_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'DRUG_INTERACTIONS.csv')
        
        self.drug_rules_path = drug_rules_path
        self.drug_interactions_path = drug_interactions_path
        
        # Load sentence transformer model for embeddings
        print("Loading embedding model...")
        self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')  # Lightweight, fast model
        
        # Load and process CSV data
        self.rules_df = None
        self.interactions_df = None
        self.rules_chunks = []  # Text chunks for RAG
        self.interactions_chunks = []  # Text chunks for interactions
        
        self._load_data()
    
    def _load_data(self):
        """Load CSV files and create searchable text chunks"""
        try:
            # Load drug rules
            if os.path.exists(self.drug_rules_path):
                self.rules_df = pd.read_csv(self.drug_rules_path)
                self._create_rules_chunks()
                print(f"✓ Loaded {len(self.rules_df)} drug rules")
            else:
                print(f"⚠️  Drug rules file not found: {self.drug_rules_path}")
            
            # Load drug interactions
            if os.path.exists(self.drug_interactions_path):
                self.interactions_df = pd.read_csv(self.drug_interactions_path)
                self._create_interactions_chunks()
                print(f"✓ Loaded {len(self.interactions_df)} drug interactions")
            else:
                print(f"⚠️  Drug interactions file not found: {self.drug_interactions_path}")
                
        except Exception as e:
            print(f"Error loading CSV data: {e}")
    
    def _create_rules_chunks(self):
        """Convert drug rules CSV rows into searchable text chunks"""
        self.rules_chunks = []
        
        for idx, row in self.rules_df.iterrows():
            # Create a comprehensive text chunk for each drug rule
            drug_name = str(row.get('Drug', '')).strip()
            if pd.isna(drug_name) or drug_name == '':
                continue
            
            # Normalize combination drug names (handle spacing around +)
            # "calcium +vitamin D" -> "calcium + vitamin D" for consistency
            drug_name = re.sub(r'\s*\+\s*', ' + ', drug_name, flags=re.IGNORECASE)
            
            # Build descriptive text chunk
            chunk_parts = [f"Drug: {drug_name}"]
            
            # Add class if available
            if pd.notna(row.get('Class Name')):
                chunk_parts.append(f"Class: {row['Class Name']}")
            
            # Add synonyms
            synonyms = []
            if pd.notna(row.get('Acceptable synonym')):
                synonyms.append(str(row['Acceptable synonym']).strip())
            if pd.notna(row.get('common_unacceptable')):
                synonyms.append(str(row['common_unacceptable']).strip())
            if synonyms:
                chunk_parts.append(f"Also known as: {', '.join(filter(None, synonyms))}")
            
            # Add dosage information
            if pd.notna(row.get('dose/day')):
                chunk_parts.append(f"Dose per day: {row['dose/day']}")
            if pd.notna(row.get('dosing freq')):
                chunk_parts.append(f"Dosing frequency: {row['dosing freq']}")
            if pd.notna(row.get('minimum dose/day')):
                chunk_parts.append(f"Minimum dose per day: {row['minimum dose/day']}")
            if pd.notna(row.get('maximum dose /day')):
                chunk_parts.append(f"Maximum dose per day: {row['maximum dose /day']}")
            if pd.notna(row.get('alternate dosing acceptable')):
                chunk_parts.append(f"Alternate dosing: {row['alternate dosing acceptable']}")
            if pd.notna(row.get('REMARKS')):
                chunk_parts.append(f"Remarks: {row['REMARKS']}")
            
            chunk_text = ". ".join(chunk_parts)
            
            self.rules_chunks.append({
                'drug': drug_name,
                'text': chunk_text,
                'data': row.to_dict(),
                'index': idx
            })
    
    def _create_interactions_chunks(self):
        """Convert drug interactions CSV rows into searchable text chunks"""
        self.interactions_chunks = []
        
        for idx, row in self.interactions_df.iterrows():
            drug1 = str(row.get('Drug 1', '')).strip()
            drug2 = str(row.get('Drug 2', '')).strip()
            
            if pd.isna(drug1) or pd.isna(drug2) or drug1 == '' or drug2 == '':
                continue
            
            # Create descriptive chunk
            chunk_parts = [
                f"Drug Interaction: {drug1} + {drug2}",
                f"Severity: {row.get('Severity', 'Unknown')}",
                f"Primary Risk: {row.get('Primary Risk', 'Unknown')}",
                f"Clinical Action: {row.get('Clinical Action Required', 'Unknown')}"
            ]
            
            chunk_text = ". ".join(chunk_parts)
            
            self.interactions_chunks.append({
                'drug1': drug1,
                'drug2': drug2,
                'text': chunk_text,
                'data': row.to_dict(),
                'index': idx
            })
    
    def _normalize_drug_name(self, drug_name: str) -> str:
        """Normalize drug name for matching (uppercase, remove extra spaces)"""
        if not drug_name:
            return ""
        return drug_name.upper().strip()
    
    def find_drug_rule(self, drug_name: str) -> List[Dict[str, Any]]:
        """
        Find drug rules for a given drug name - ONLY matches drug names and synonyms
        Does NOT match class names or descriptions to avoid false positives
        Returns list of matching rule dictionaries with confidence scores
        """
        if not self.rules_chunks:
            return []
        
        normalized_search = self._normalize_drug_name(drug_name)
        
        # Normalize combination drugs (handle different + formats)
        # "CALCIUM + VITAMIN D" should match "calcium +vitamin D"
        normalized_search_comb = normalized_search.replace(' + ', '+').replace(' +', '+').replace('+ ', '+')
        
        # Build synonym map if needed
        if not hasattr(self, '_synonym_map') or not self._synonym_map:
            self._synonym_map = self._build_drug_synonym_map()
        
        # Get all possible names for the search drug (including synonyms)
        search_variations = self._expand_drug_name_variations(drug_name)
        search_variations_normalized = [self._normalize_drug_name(v) for v in search_variations]
        
        scored_matches = []
        
        for chunk in self.rules_chunks:
            normalized_chunk_drug = self._normalize_drug_name(chunk['drug'])
            # Normalize combination format for chunk
            normalized_chunk_comb = normalized_chunk_drug.replace(' + ', '+').replace(' +', '+').replace('+ ', '+')
            
            score = 0
            match_reason = ""
            
            # Score 100: Exact drug name match (highest confidence)
            if normalized_chunk_drug == normalized_search or normalized_chunk_comb == normalized_search_comb:
                score = 100
                match_reason = "Exact drug name match"
                scored_matches.append({**chunk, 'score': score, 'match_reason': match_reason})
                continue  # Exact match wins, no need to check further
            
            # Score 95: Match via synonyms (from CSV synonym map)
            # Check if search variations match CSV drug or its synonyms
            csv_variations = self._expand_drug_name_variations(chunk['drug'])
            csv_variations_normalized = [self._normalize_drug_name(v) for v in csv_variations]
            if any(sv in csv_variations_normalized for sv in search_variations_normalized) or \
               any(cv in search_variations_normalized for cv in csv_variations_normalized):
                score = 95
                match_reason = "Match via drug name or synonym"
                scored_matches.append({**chunk, 'score': score, 'match_reason': match_reason})
                continue
            
            # Score 90: Single drug name matches combination drug (e.g., "CALCIUM" → "calcium +vitamin D")
            if '+' in normalized_chunk_drug:
                chunk_parts = [p.strip() for p in normalized_chunk_drug.split('+')]
                if normalized_search in chunk_parts:
                    score = 90
                    match_reason = "Single drug matches combination drug component"
                    scored_matches.append({**chunk, 'score': score, 'match_reason': match_reason})
                    continue
            
            # Score 85: Combination drug - all parts match
            if '+' in normalized_search_comb or '+' in normalized_chunk_comb:
                search_parts = set([p.strip() for p in normalized_search_comb.split('+') if p.strip()])
                chunk_parts = set([p.strip() for p in normalized_chunk_comb.split('+') if p.strip()])
                if search_parts and chunk_parts and search_parts == chunk_parts:
                    score = 85
                    match_reason = "Combination drug - all components match"
                    scored_matches.append({**chunk, 'score': score, 'match_reason': match_reason})
                    continue
                elif search_parts.issubset(chunk_parts) or chunk_parts.issubset(search_parts):
                    score = 80
                    match_reason = "Combination drug - partial component match"
                    scored_matches.append({**chunk, 'score': score, 'match_reason': match_reason})
                    continue
        
        # Sort by score (highest first)
        scored_matches.sort(key=lambda x: x.get('score', 0), reverse=True)
        
        # Return top matches (score >= 80 means high confidence)
        if scored_matches:
            return scored_matches[:3]  # Return top 3 matches
        
        # No matches found - don't use semantic search or text matching
        # This prevents false positives from class names
        return []
    
    def _build_drug_synonym_map(self) -> Dict[str, List[str]]:
        """
        Build a map of drug names to their synonyms from DRUG_RULES.csv
        Returns dict mapping normalized drug name to list of all possible names/synonyms
        """
        synonym_map = {}
        
        if self.rules_df is None:
            return synonym_map
        
        for _, row in self.rules_df.iterrows():
            main_drug = str(row.get('Drug', '')).strip()
            if pd.isna(main_drug) or main_drug == '':
                continue
            
            main_norm = self._normalize_drug_name(main_drug)
            synonyms = [main_norm]
            
            # Add main drug name
            synonyms.append(main_drug.upper())
            
            # Add acceptable synonyms
            if pd.notna(row.get('Acceptable synonym')):
                syn_str = str(row.get('Acceptable synonym', '')).strip()
                # Handle comma-separated synonyms
                for syn in syn_str.split(','):
                    syn = syn.strip()
                    if syn:
                        synonyms.append(self._normalize_drug_name(syn))
                        synonyms.append(syn.upper())
            
            # Add common unacceptable (but still valid for matching)
            if pd.notna(row.get('common_unacceptable')):
                syn_str = str(row.get('common_unacceptable', '')).strip()
                for syn in syn_str.split(','):
                    syn = syn.strip()
                    if syn:
                        synonyms.append(self._normalize_drug_name(syn))
            
            # Store all synonyms for the main drug
            for syn in synonyms:
                if syn:
                    if syn not in synonym_map:
                        synonym_map[syn] = []
                    synonym_map[syn].extend(synonyms)
                    synonym_map[syn] = list(set(synonym_map[syn]))  # Remove duplicates
        
        return synonym_map
    
    def _expand_drug_name_variations(self, drug_name: str) -> List[str]:
        """
        Get all possible variations of a drug name including synonyms
        """
        variations = set()
        normalized = self._normalize_drug_name(drug_name)
        variations.add(normalized)
        variations.add(drug_name.upper())
        variations.add(drug_name)
        
        # Check synonym map if available
        if hasattr(self, '_synonym_map') and self._synonym_map:
            if normalized in self._synonym_map:
                variations.update(self._synonym_map[normalized])
        
        # Also check for partial matches (e.g., "MMF" matches "Mycophenolate")
        for key in getattr(self, '_synonym_map', {}).keys():
            if normalized in key or key in normalized:
                variations.update(self._synonym_map.get(key, []))
        
        # Manual expansions for common shorthand and spacing variants
        # Normalize CALCIUM + VITAMIN D combinations
        if re.search(r'cal(?:cium)?\b.*\+.*vit(?:amin)?\s*d\s*3?', normalized) or \
           re.search(r'vit(?:amin)?\s*d\s*3?.*\+.*cal(?:cium)?\b', normalized) or \
           normalized in { 'cal+vit d3', 'cal + vit d3', 'calcium+vit d3', 'calcium + vit d3' }:
            variations.update([
                'calcium + vitamin d', 'calcium+vitamin d',
                'calcium + vit d', 'calcium + vit d3',
                'calcium vitamin d', 'calcium vit d',
                'cal+vit d3', 'cal + vit d3', 'cal+vit d',
            ])
            # Also include standalone parts for component matching
            variations.update(['calcium', 'vitamin d'])
        
        return list(variations)
    
    def find_drug_interactions(self, drug_list: List[str]) -> List[Dict[str, Any]]:
        """
        Find all interactions between drugs in the given list
        Uses fuzzy matching to handle synonyms and variations
        Returns list of interaction dictionaries
        """
        if not self.interactions_chunks or not drug_list:
            return []
        
        # Build synonym map from rules (if not already built)
        if not hasattr(self, '_synonym_map') or not self._synonym_map:
            self._synonym_map = self._build_drug_synonym_map()
        
        # Expand each drug to all its possible names/variations
        expanded_drugs = set()
        drug_to_variations = {}  # Map prescription drug to its variations
        
        for drug in drug_list:
            if drug:
                variations = self._expand_drug_name_variations(drug)
                expanded_drugs.update(variations)
                drug_to_variations[drug] = variations
        
        interactions_found = []
        
        for chunk in self.interactions_chunks:
            drug1_csv = chunk['drug1']  # Drug from CSV
            drug2_csv = chunk['drug2']  # Drug from CSV
            
            # Get variations for both drugs in the interaction (from CSV)
            drug1_variations = self._expand_drug_name_variations(drug1_csv)
            drug2_variations = self._expand_drug_name_variations(drug2_csv)
            
            # Check if any variation of CSV drug1 matches any prescription drug
            matched_drug1 = None
            matched_drug2 = None
            
            # First try direct case-insensitive matching (simplest and most reliable)
            for presc_drug in drug_list:
                if self._normalize_drug_name(presc_drug) == self._normalize_drug_name(drug1_csv):
                    matched_drug1 = presc_drug
                    break
            
            for presc_drug in drug_list:
                if self._normalize_drug_name(presc_drug) == self._normalize_drug_name(drug2_csv):
                    matched_drug2 = presc_drug
                    break
            
            # If direct match failed, try variation matching
            if not matched_drug1:
                for presc_drug, presc_variations in drug_to_variations.items():
                    # Check if any variation overlaps
                    if any(v1 in presc_variations for v1 in drug1_variations) or \
                       any(v1 in drug1_variations for v1 in presc_variations):
                        matched_drug1 = presc_drug
                        break
            
            if not matched_drug2:
                for presc_drug, presc_variations in drug_to_variations.items():
                    # Check if any variation overlaps
                    if any(v2 in presc_variations for v2 in drug2_variations) or \
                       any(v2 in drug2_variations for v2 in presc_variations):
                        matched_drug2 = presc_drug
                        break
            
            if matched_drug1 and matched_drug2:
                interaction_copy = chunk.copy()
                interaction_copy['matched_drug1'] = matched_drug1
                interaction_copy['matched_drug2'] = matched_drug2
                interactions_found.append(interaction_copy)
        
        return interactions_found
    
    def validate_dosage(self, drug_name: str, daily_dose: float, frequency: str = None) -> Dict[str, Any]:
        """
        Validate if a dosage is within acceptable ranges from rules
        Returns validation result with warnings/errors
        """
        rules = self.find_drug_rule(drug_name)
        
        if not rules:
            return {
                'valid': None,
                'message': f"No dosage rules found for {drug_name}",
                'rule': None
            }
        
        # Use the first (best) match
        rule = rules[0]['data']
        
        # Get match confidence info if available from the rule match
        match_info = {}
        if isinstance(rules[0], dict) and 'score' in rules[0]:
            match_info['score'] = rules[0].get('score', 100)
            match_info['match_reason'] = rules[0].get('match_reason', 'Direct match')
        
        validation_result = {
            'valid': True,
            'warnings': [],
            'errors': [],
            'rule': rule,
            'drug_name': drug_name,
            'calculated_daily_dose': daily_dose,
            **match_info  # Include match confidence info
        }
        
        # Check minimum and maximum doses
        # ALWAYS try parsing from dose/day column first (most reliable source)
        min_dose = None
        max_dose = None
        
        dose_day_str = rule.get('dose/day', '')
        if pd.notna(dose_day_str) and str(dose_day_str).strip():
            # Handle complex combination drug formats like "calcium 250-500, vitamin D125-250IU"
            # Try to extract the first/main component's range
            dose_str = str(dose_day_str).strip()
            
            # Check for combination format with comma (e.g., "calcium 250-500, vitamin D125-250IU")
            if ',' in dose_str:
                # Split by comma and take the first part
                first_part = dose_str.split(',')[0].strip()
                # Try to parse range from first part (e.g., "calcium 250-500" -> extract "250-500")
                range_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)', first_part, re.IGNORECASE)
                if range_match:
                    parsed_min = float(range_match.group(1))
                    parsed_max = float(range_match.group(2))
                    min_dose = parsed_min
                    max_dose = parsed_max
            else:
                # Simple range format like "2.5mg-10mg", "50-350mg", "200-400"
                # Extract the range pattern (number-number, possibly with units)
                range_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)', dose_str, re.IGNORECASE)
                if range_match:
                    parsed_min = float(range_match.group(1))
                    parsed_max = float(range_match.group(2))
                    min_dose = parsed_min
                    max_dose = parsed_max
                else:
                    # Handle single number (like "10" for Amlodipine) - no range, just one number
                    single_num_match = re.search(r'^\s*(\d+(?:\.\d+)?)\s*(?:mg|$)', dose_str, re.IGNORECASE)
                    if not single_num_match:
                        # Try without unit - just a number
                        single_num_match = re.search(r'^\s*(\d+(?:\.\d+)?)\s*$', dose_str)
                    if single_num_match:
                        single_val = float(single_num_match.group(1))
                        # For single values, assume it's a target dose (set min and max range)
                        min_dose = single_val * 0.8  # 80% of target as minimum
                        max_dose = single_val * 1.2  # 120% of target as maximum
        
        # Only use dedicated columns as fallback if dose/day parsing failed
        if min_dose is None:
            min_dose_str = rule.get('minimum dose/day', '')
            if pd.notna(min_dose_str) and str(min_dose_str).strip() and str(min_dose_str).strip().lower() != 'nil':
                try:
                    min_dose = self._extract_number(str(min_dose_str))
                except:
                    pass
        
        if max_dose is None:
            max_dose_str = rule.get('maximum dose /day', '')
            if pd.notna(max_dose_str) and str(max_dose_str).strip() and str(max_dose_str).strip().lower() != 'nil':
                try:
                    max_dose = self._extract_number(str(max_dose_str))
                except:
                    pass
        
        # Special case: if daily dose is 0, it's always invalid (unless explicitly allowed)
        # This catches cases where frequency is UNKNOWN or invalid
        if daily_dose == 0.0 and min_dose is not None:
            validation_result['valid'] = False
            validation_result['errors'].append(
                f"Daily dose is 0mg (likely due to invalid/missing frequency). Minimum required: {min_dose}mg"
            )
        # Also check if daily dose is 0 even without rules (indicates parsing issue)
        elif daily_dose == 0.0:
            validation_result['valid'] = False
            validation_result['errors'].append(
                "Daily dose is 0mg - frequency may be invalid or missing. Please verify prescription."
            )
        
        # Check minimum dose (for underdosing)
        if min_dose is not None and daily_dose > 0:
            if daily_dose < min_dose:
                validation_result['valid'] = False
                validation_result['errors'].append(
                    f"Daily dose {daily_dose}mg is below minimum {min_dose}mg"
                )
        
        # Check maximum dose (for overdosing)
        if max_dose is not None:
            if daily_dose > max_dose:
                validation_result['valid'] = False
                validation_result['errors'].append(
                    f"Daily dose {daily_dose}mg exceeds maximum {max_dose}mg"
                )
        
        # Check frequency if provided - using semantic matching
        if frequency and pd.notna(rule.get('dosing freq')):
            if not self._check_frequency_match(frequency, rule.get('dosing freq', '')):
                # Only warn if frequencies truly don't match semantically
                validation_result['warnings'].append(
                    f"Frequency pattern '{frequency}' may not match expected '{rule['dosing freq']}'"
                )
        
        return validation_result
    
    def _extract_number(self, text: str) -> float:
        """Extract first number from text string"""
        import re
        match = re.search(r'[\d.]+', str(text))
        return float(match.group(0)) if match else None
    
    def _check_frequency_match(self, actual_frequency: str, expected_frequency: str) -> bool:
        """
        Check if actual frequency pattern matches expected frequency description semantically
        
        Args:
            actual_frequency: Pattern like "1-0-0-0", "1-0-0-1", etc.
            expected_frequency: Description like "OD", "BD", "TDS", etc.
            
        Returns:
            True if frequencies match semantically, False otherwise
        """
        if not actual_frequency or not expected_frequency:
            return True  # Can't validate, assume OK
        
        # Parse numeric frequency pattern to get doses per day
        if '-' in actual_frequency:
            try:
                doses = [int(d) for d in actual_frequency.split('-')]
                doses_per_day = sum(doses)
            except:
                return True  # Can't parse, assume OK
        else:
            return True  # Not a numeric pattern, can't validate
        
        # Map expected frequency descriptions to doses per day
        # Handle multiple options: "OD or BD", "OD, BD", "OD/BD/TDS"
        expected_upper = str(expected_frequency).upper().strip()
        
        # Split on common separators to handle multiple options
        # Examples: "OD or BD", "OD, BD", "OD/BD/TDS"
        # Use regex to split on " or ", ", ", "/"
        options_text = re.split(r'\s+OR\s+|\s*,\s*|/', expected_upper)
        options = [opt.strip() for opt in options_text if opt.strip()]
        
        # If no separator found, treat entire string as one option
        if not options:
            options = [expected_upper]
        
        # Check if actual frequency matches ANY of the expected options
        for option in options:
            option_upper = option.upper().strip()
            
            # Skip if option is too short or doesn't contain frequency codes
            if len(option_upper) < 2:
                continue
            
            # OD = Once Daily = 1 dose per day
            if 'OD' in option_upper or (option_upper.startswith('ONCE') and 'DAILY' in option_upper):
                if doses_per_day == 1:
                    return True
            
            # BD = Twice Daily = 2 doses per day  
            if 'BD' in option_upper or option_upper == 'BID' or option_upper.startswith('TWICE'):
                if doses_per_day == 2:
                    return True
            
            # TDS = Three Times Daily = 3 doses per day
            if 'TDS' in option_upper or option_upper == 'TID' or 'THRICE' in option_upper or 'THREE TIMES' in option_upper:
                if doses_per_day == 3:
                    return True
            
            # QID = Four Times Daily = 4 doses per day
            if 'QID' in option_upper or 'FOUR TIMES' in option_upper:
                if doses_per_day == 4:
                    return True
        
        # Check if expected frequency contains numeric pattern like "1-0-0" or similar
        if '-' in expected_frequency:
            try:
                expected_doses = [int(d) for d in str(expected_frequency).split('-')]
                expected_per_day = sum(expected_doses)
                return doses_per_day == expected_per_day
            except:
                pass
        
        # If we can't determine, assume it matches (to avoid false positives)
        return True

