import json
import logging
import os
from datetime import datetime
from typing import Dict, List, Any, Optional, Type

import pandas as pd
import vertexai
from vertexai.generative_models import GenerativeModel, GenerationConfig
from tenacity import retry, stop_after_attempt, wait_exponential

from src.domain.models import (
    LedgerTransaction,
    SalesFlow,
    PhysicalDocument,
    AgriculturalSurface,
    BaseIngestedData
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Vertex AI globally? 
# Better to do it lazily or assume env setup. 
# We'll rely on global init if possible or init locally.

class IngestionAgent:
    """
    Agent responsable de l'ingestion des fichiers bruts.
    Router -> Cleaner -> LLM Mapper -> Pydantic Models.
    """
    
    def __init__(self, project_id: str = None, location: str = "us-central1"):
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID")
        self.location = location
        if self.project_id:
            try:
                vertexai.init(project=self.project_id, location=self.location)
            except Exception as e:
                logger.warning(f"Vertex AI init failed: {e}")
        # Use confirmed working model
        self.llm = GenerativeModel("gemini-2.5-flash")

    def _clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Nettoie le DataFrame : trouve le header, vire colonnes/lignes vides.
        """
        # 1. Drop empty cols/rows completely
        df = df.dropna(how='all', axis=0).dropna(how='all', axis=1)

        # 2. Header Detection (Scan first 10 rows)
        # We look for the row with the most non-empty string values
        max_valid_cells = 0
        header_index = 0
        
        scan_limit = min(10, len(df))
        for i in range(scan_limit):
            row = df.iloc[i]
            # Count non-null string-like values
            valid_count = row.replace('', pd.NA).dropna().apply(lambda x: isinstance(x, str)).sum()
            if valid_count > max_valid_cells:
                max_valid_cells = valid_count
                header_index = i
        
        logger.info(f"Promoting row {header_index} to header.")
        
        # Reload/Slice
        if header_index > 0:
            # Re-set header
            new_header = df.iloc[header_index]
            df = df.iloc[header_index + 1:]
            df.columns = new_header

        # 3. Reset index and ensure messy footer/totals don't mess up types
        df = df.reset_index(drop=True)
        
        # Simple heuristic for Footer/Totals: Check if last row has "Total" in first col
        if not df.empty:
            first_val = str(df.iloc[-1, 0]).lower()
            if "total" in first_val:
                logger.info("Dropping potential Total row at the end.")
                df = df.iloc[:-1]

        return df

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
    def _map_columns_with_llm(self, df_sample_str: str, target_fields: List[str]) -> Dict[str, Optional[str]]:
        """
        Utilise Gemini pour mapper les colonnes CSV vers les champs Pydantic.
        """
        prompt = f"""
        Tu es un expert en data engineering. Analyse ce tableau CSV (échantillon).
        Mappe les colonnes brutes vers les champs cibles suivants : {target_fields}.
        
        Règles :
        1. Retourne un JSON strictement valide : {{"champ_cible": "nom_colonne_csv_brut"}}.
        2. Si une colonne est introuvable ou ambigüe pour un champ, mets null.
        3. Ne sois pas trop créatif, cherche la correspondance sémantique forte (ex: "Montant HT" -> amount, "Date comptable" -> date).
        
        Échantillon CSV :
        {df_sample_str}
        
        JSON Réponse :
        """
        
        response = self.llm.generate_content(
            prompt,
            generation_config=GenerationConfig(response_mime_type="application/json")
        )
        
        try:
            mapping = json.loads(response.text)
            return mapping
        except Exception as e:
            logger.error(f"Failed to parse LLM response: {response.text}")
            raise e

    def _process_spreadsheet(self, file_path: str) -> Dict[str, List[BaseIngestedData]]:
        """
        Traite un fichier tabulaire (CSV/Excel).
        """
        # Load
        if file_path.endswith('.csv'):
            df = pd.read_csv(file_path, low_memory=False)
        else:
            df = pd.read_excel(file_path)
            
        # Clean
        df = self._clean_dataframe(df)
        
        # Identify Type (Compta vs Sales) Heuristic
        # Simple keywords in columns
        col_text = " ".join([str(c).lower() for c in df.columns])
        
        is_ledger = any(k in col_text for k in ["debit", "credit", "montant", "solde", "compte", "libelle"])
        is_sales = any(k in col_text for k in ["produit", "quantité", "quantity", "tonnes", "poids", "destination"])
        
        results = {}
        
        target_model: Type[BaseIngestedData] = None
        target_fields = []
        result_key = ""
        
        if is_ledger:
            logger.info("Detected Ledger file.")
            target_model = LedgerTransaction
            target_fields = ["date", "label", "amount", "currency", "supplier_name", "account_code"]
            result_key = "ledger_transactions"
        elif is_sales:
            logger.info("Detected Sales file.")
            target_model = SalesFlow
            target_fields = ["product", "quantity_tonnes", "destination"]
            result_key = "sales"
        else:
            logger.warning("Unknown spreadsheet type. skipping.")
            return {}

        # LLM Mapping
        sample_str = df.head(5).to_markdown(index=False)
        mapping = self._map_columns_with_llm(sample_str, target_fields)
        logger.info(f"LLM Mapping determination: {mapping}")
        
        # Apply Mapping & Validate
        items = []
        for idx, row in df.iterrows():
            try:
                data_dict = {"origin_file_uri": file_path, "status": "PROCESSED"}
                
                # Special handling per type
                if target_model == LedgerTransaction:
                    data_dict["row_index"] = idx
                
                # Extract fields based on mapping
                for field, csv_col in mapping.items():
                    if csv_col and csv_col in row:
                        val = row[csv_col]
                        
                        # Conversions basiques
                        if "date" in field and isinstance(val, str):
                            data_dict[field] = pd.to_datetime(val, errors='coerce')
                        elif field == "account_code":
                            # Force string
                            data_dict[field] = str(val)
                        elif field in ["amount", "quantity_tonnes"] and isinstance(val, str):
                             # Clean currency symbols if any 
                             val_clean = str(val).replace('€', '').replace('$', '').replace(',', '.').strip()
                             data_dict[field] = pd.to_numeric(val_clean, errors='coerce')
                        else:
                            data_dict[field] = val
                    else:
                        # Field missing in CSV, rely on default or optional
                        pass
                
                # Instantiate Pydantic
                obj = target_model(**data_dict)
                items.append(obj)
                
            except Exception as e:
                logger.warning(f"Row {idx} validation failed: {e}")
                pass # Skip bad rows or log to error list
                
        results[result_key] = items
        return results

    def _process_pdf(self, file_path: str) -> Dict[str, List[BaseIngestedData]]:
        """
        Extracts structured data from PDF/Images using Gemini Multimodal.
        """
        logger.info(f"Processing PDF/Image: {file_path}")
        
        # 1. Read File
        with open(file_path, "rb") as f:
            file_data = f.read()
            
        from vertexai.generative_models import Part
        
        # Determine mime type
        ext = os.path.splitext(file_path)[1].lower()
        mime_type = "application/pdf" if ext == ".pdf" else "image/jpeg"
        
        file_part = Part.from_data(data=file_data, mime_type=mime_type)
        
        # 2. Prompt for Extraction
        prompt = """
        You are a highly accurate Document Extraction AI. 
        Extract relevant info from this invoice/delivery slip.
        
        Output a JSON object with these fields (if applicable):
        - document_type: "ENERGY_BILL" or "WATER_BILL" or "DELIVERY_NOTE" or "UNKNOWN"
        - supplier: Name of supplier (e.g. EDF, Total, Veolia, etc.)
        - date: Date of document (YYYY-MM-DD)
        - total_amount_ht: Total amount excluding tax (float)
        - currency: "EUR"
        - line_items: List of items. Each item:
             - description: text
             - quantity: number
             - unit: "kWh", "L", "kg", "Tonnes", "m³" (for water)
        
        JSON Response:
        """
        
        try:
            response = self.llm.generate_content(
                [file_part, prompt],
                generation_config=GenerationConfig(response_mime_type="application/json")
            )
            data = json.loads(response.text)
            logger.info(f"Extracted PDF Data: {data}")
            
            # 3. Convert to Domain Models
            results = {}
            doc_type = data.get("document_type")
            
            # Create PhysicalDocument(s) from extracted data
            # PhysicalDocument is generic and handles ENERGY_BILL, DELIVERY_NOTE, etc.
            physical_docs = []
            
            for item in data.get("line_items", []):
                # Normalize unit
                raw_unit = item.get("unit", "").lower()
                unit = raw_unit
                if raw_unit in ["kwh", "mwh"]:
                    unit = "kWh"
                elif raw_unit in ["l", "litres", "liters"]:
                    unit = "L"
                elif raw_unit in ["t", "tonnes", "tonne"]:
                    unit = "Tonnes"
                elif raw_unit in ["kg"]:
                    unit = "kg"
                elif raw_unit in ["m3", "m³", "m3 ", "mètres cubes"]:
                    unit = "m³"
                
                # Determine resource label
                resource_label = item.get("description", "Unknown Resource")
                
                # Infer from supplier if energy/utility type
                sup = data.get("supplier", "").lower()
                if doc_type == "ENERGY_BILL":
                    if "edf" in sup or "elec" in resource_label.lower():
                        resource_label = "Électricité"
                    elif "total" in sup or "fuel" in resource_label.lower() or "gnr" in resource_label.lower():
                        resource_label = "Gazole"
                    elif "gaz" in resource_label.lower():
                        resource_label = "Gaz naturel"
                
                # Water utility bills
                if "veolia" in sup or "eau" in resource_label.lower() or unit == "m³":
                    resource_label = "Eau"
                    doc_type = "WATER_BILL"
                
                # Safe amount extraction
                amt = data.get("total_amount_ht")
                if amt is None:
                    amt = 0.0
                
                doc = PhysicalDocument(
                    origin_file_uri=file_path,
                    document_type=doc_type,
                    site_name="Main Site",
                    supplier_name=data.get("supplier"),
                    resource_label=resource_label,
                    quantity=item.get("quantity", 0.0),
                    unit=unit,
                    amount_eur=amt,
                    period_start=datetime.now(),
                    period_end=datetime.now()
                )
                physical_docs.append(doc)
            
            if physical_docs:
                results["physical_documents"] = physical_docs

            return results
            
        except Exception as e:
            logger.error(f"PDF Processing failed: {e}")
            return {}

    def route_and_process(self, file_path: str) -> Dict[str, List[Any]]:
        """
        Main entry point. Dispatch selon l'extension.
        """
        ext = os.path.splitext(file_path)[1].lower()
        
        if ext in ['.csv', '.xlsx', '.xls']:
            return self._process_spreadsheet(file_path)
        
        elif ext in ['.pdf', '.jpg', '.png', '.jpeg']:
             return self._process_pdf(file_path)
            
        else:
            logger.warning(f"Unsupported file extension: {ext}")
            return {}

if __name__ == "__main__":
    # Petit test main si exécuté directement
    agent = IngestionAgent()
    print("IngestionAgent ready.")
