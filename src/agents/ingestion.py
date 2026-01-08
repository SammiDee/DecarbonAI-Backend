import json
import logging
import os
import re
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
        """Nettoie le DataFrame : trouve le header, vire colonnes/lignes vides."""
        df = df.dropna(how='all', axis=0).dropna(how='all', axis=1)
        max_valid_cells = 0
        header_index = 0
        scan_limit = min(10, len(df))
        for i in range(scan_limit):
            row = df.iloc[i]
            valid_count = row.replace('', pd.NA).dropna().apply(lambda x: isinstance(x, str)).sum()
            if valid_count > max_valid_cells:
                max_valid_cells = valid_count
                header_index = i
        if header_index > 0:
            new_header = df.iloc[header_index]
            df = df.iloc[header_index + 1:]
            df.columns = new_header
        df = df.reset_index(drop=True)
        if not df.empty:
            first_val = str(df.iloc[-1, 0]).lower()
            if "total" in first_val:
                df = df.iloc[:-1]
        return df

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
    def _map_columns_with_llm(self, df_sample_str: str, target_fields: List[str]) -> Dict[str, Optional[str]]:
        prompt = f"""Tu es un expert en data engineering. Analyse ce tableau CSV (échantillon).
        Mappe les colonnes brutes vers les champs cibles suivants : {target_fields}.
        Règles :
        1. Retourne un JSON strictement valide : {{"champ_cible": "nom_colonne_csv_brut"}}.
        Échantillon CSV : {df_sample_str}"""
        response = self.llm.generate_content(prompt, generation_config=GenerationConfig(response_mime_type="application/json"))
        return json.loads(self._extract_json(response.text))

    def _extract_json(self, text: str) -> str:
        """Extracts the first valid JSON object from the text."""
        raw_input = text
        text = text.strip()
        
        # 1. Markdown stripping
        if "```" in text:
            match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
            if match:
                text = match.group(1).strip()
        
        # 2. Control characters removal
        text = re.sub(r'[\x00-\x1F\x7F]', '', text)
        
        # 3. Find first bracket
        start = text.find("{")
        if start == -1:
            logger.error(f"No JSON object found in response: {raw_input[:200]}...")
            return text
            
        text = text[start:]
        
        # 4. Use JSONDecoder to stop at the first complete object
        try:
            import json
            decoder = json.JSONDecoder()
            obj, index = decoder.raw_decode(text)
            return json.dumps(obj)
        except Exception as e:
            logger.warning(f"Raw decode failed, falling back to rfind. Error: {e}")
            end = text.rfind("}")
            if end != -1:
                return text[: end + 1]
        
        return text

    def _process_spreadsheet(self, file_path: str) -> Dict[str, List[BaseIngestedData]]:
        df = pd.read_csv(file_path, low_memory=False) if file_path.endswith('.csv') else pd.read_excel(file_path)
        df = self._clean_dataframe(df)
        col_text = " ".join([str(c).lower() for c in df.columns])
        is_ledger = any(k in col_text for k in ["debit", "credit", "montant", "solde", "compte", "libelle"])
        is_sales = any(k in col_text for k in ["produit", "quantité", "quantity", "tonnes", "poids", "destination"])
        if is_ledger:
            target_model, target_fields, result_key = LedgerTransaction, ["date", "label", "amount", "currency", "supplier_name", "account_code"], "ledger_transactions"
        elif is_sales:
            target_model, target_fields, result_key = SalesFlow, ["product", "quantity_tonnes", "destination"], "sales"
        else: return {}
        mapping = self._map_columns_with_llm(df.head(5).to_markdown(index=False), target_fields)
        items = []
        for idx, row in df.iterrows():
            try:
                data_dict = {"origin_file_uri": file_path, "status": "PROCESSED"}
                if target_model == LedgerTransaction: data_dict["row_index"] = idx
                for field, csv_col in mapping.items():
                    if csv_col and csv_col in row:
                        val = row[csv_col]
                        if "date" in field and isinstance(val, str): data_dict[field] = pd.to_datetime(val, errors='coerce')
                        elif field == "account_code": data_dict[field] = str(val)
                        elif field in ["amount", "quantity_tonnes"] and isinstance(val, str):
                             val_clean = str(val).replace('€', '').replace('$', '').replace(',', '.').strip()
                             data_dict[field] = pd.to_numeric(val_clean, errors='coerce')
                        else: data_dict[field] = val
                items.append(target_model(**data_dict))
            except Exception: pass
        return {result_key: items}

    def _process_pdf(self, file_path: str) -> Dict[str, List[BaseIngestedData]]:
        logger.info(f"Processing PDF/Image: {file_path}")
        with open(file_path, "rb") as f: file_data = f.read()
        from vertexai.generative_models import Part
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".pdf": mime_type = "application/pdf"
        elif ext == ".png": mime_type = "image/png"
        else: mime_type = "image/jpeg"
        file_part = Part.from_data(data=file_data, mime_type=mime_type)
        prompt = """You are a precise document parser. Analyze this invoice/delivery note and extract the following information.
        
        STRICT OUTPUT FORMAT:
        You must return ONLY a JSON object. No preamble, no markdown blocks.
        
        {
          "document_type": "ENERGY_BILL" | "WATER_BILL" | "DELIVERY_NOTE",
          "supplier": "Name of the company",
          "date": "YYYY-MM-DD",
          "total_amount_ht": float or null,
          "currency": "EUR" or "USD" or null,
          "line_items": [
            {
              "description": "Short description of the product/service",
              "quantity": float,
              "unit": "kWh", "L", "kg", "Tonnes", "m³", "unit"
            }
          ]
        }
        
        Rules:
        - quantity MUST be a number (float).
        - If prices/amounts are missing (Delivery Note), use null.
        """
        try:
            response = self.llm.generate_content([file_part, prompt], generation_config=GenerationConfig(response_mime_type="application/json"))
            raw_text = response.text
            logger.info(f"Raw LLM Response: {raw_text}")
            
            # Use the robust extraction helper
            json_text = self._extract_json(raw_text)
            data = json.loads(json_text)
            logger.info(f"Extracted PDF Data: {data}")
            results, physical_docs = {}, []
            doc_type = data.get("document_type")
            for item in data.get("line_items", []):
                raw_unit = item.get("unit", "").lower()
                unit = "kWh" if raw_unit in ["kwh", "mwh"] else "L" if raw_unit in ["l", "litres"] else "Tonnes" if raw_unit in ["t", "tonnes"] else "kg" if raw_unit == "kg" else "m³" if "m3" in raw_unit else raw_unit
                resource_label = item.get("description", "Unknown Resource")
                sup = data.get("supplier", "").lower()
                if doc_type == "ENERGY_BILL":
                    if "edf" in sup or "elec" in resource_label.lower(): resource_label = "Électricité"
                    elif "total" in sup or "fuel" in resource_label.lower(): resource_label = "Gazole"
                if "veolia" in sup or "eau" in resource_label.lower(): resource_label, doc_type = "Eau", "WATER_BILL"
                physical_docs.append(PhysicalDocument(
                    origin_file_uri=file_path, document_type=doc_type, site_name="Main Site", supplier_name=data.get("supplier"),
                    resource_label=resource_label, quantity=item.get("quantity", 0.0), unit=unit, amount_eur=data.get("total_amount_ht", 0.0),
                    period_start=datetime.now(), period_end=datetime.now()
                ))
            if physical_docs: results["physical_documents"] = physical_docs
            return results
        except Exception as e:
            logger.error(f"PDF Processing failed: {e}")
            return {}

    def route_and_process(self, file_path: str) -> Dict[str, List[Any]]:
        ext = os.path.splitext(file_path)[1].lower()
        if ext in ['.csv', '.xlsx', '.xls']: return self._process_spreadsheet(file_path)
        elif ext in ['.pdf', '.jpg', '.png', '.jpeg']: return self._process_pdf(file_path)
        return {}

if __name__ == "__main__":
    agent = IngestionAgent()
    print("IngestionAgent ready.")
