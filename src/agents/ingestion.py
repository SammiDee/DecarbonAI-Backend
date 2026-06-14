"""
IngestionAgent: MCP-based document ingestion with LLM schema mapping.

This agent processes heterogeneous input data via:
- MCP interface for data source abstraction
- LLM-based column mapping for tabular files
- Document AI / Vision for PDF/image processing

Updated to use MCP pattern for future Google Drive, GCS, ERP integration.
"""
import io
import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, BinaryIO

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
from src.core.mcp import (
    MCPProvider, 
    LocalFileMCPProvider, 
    MCPResource,
    get_mime_type,
    TABULAR_MIME_TYPES,
    DOCUMENT_MIME_TYPES
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class IngestionAgent:
    """
    Agent responsible for raw file ingestion via MCP interface.
    
    Pipeline: Route → Clean → LLM Map → Pydantic Models
    
    The agent uses the Model Context Protocol (MCP) for data source
    abstraction, enabling future integration with Google Drive, ERPs,
    GCS without code changes to the core ingestion logic.
    """
    
    def __init__(
        self, 
        project_id: str = None, 
        location: str = "us-central1",
        mcp_provider: MCPProvider = None
    ):
        """
        Initialize the IngestionAgent.
        
        Args:
            project_id: GCP project ID for Vertex AI.
            location: GCP region for Vertex AI.
            mcp_provider: MCP provider for data access. Defaults to LocalFileMCPProvider.
        """
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID")
        self.location = location
        
        # MCP data source abstraction
        self.mcp = mcp_provider or LocalFileMCPProvider()
        
        # Initialize Vertex AI
        if self.project_id:
            try:
                vertexai.init(project=self.project_id, location=self.location)
            except Exception as e:
                logger.warning(f"Vertex AI init failed: {e}")
        
        # LLM for schema mapping
        self.llm = GenerativeModel("gemini-2.5-flash")

    def _clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean DataFrame: detect header row, remove empty rows/columns."""
        df = df.dropna(how='all', axis=0).dropna(how='all', axis=1)
        
        # Find header row by string density
        max_valid_cells = 0
        header_index = 0
        scan_limit = min(10, len(df))
        
        for i in range(scan_limit):
            row = df.iloc[i]
            valid_count = row.replace('', pd.NA).dropna().apply(
                lambda x: isinstance(x, str)
            ).sum()
            if valid_count > max_valid_cells:
                max_valid_cells = valid_count
                header_index = i
        
        if header_index > 0:
            new_header = df.iloc[header_index]
            df = df.iloc[header_index + 1:]
            df.columns = new_header
        
        df = df.reset_index(drop=True)
        
        # Remove footer/total rows
        if not df.empty:
            first_val = str(df.iloc[-1, 0]).lower()
            if "total" in first_val:
                df = df.iloc[:-1]
        
        return df

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
    def _map_columns_with_llm(self, df_sample_str: str, target_fields: List[str]) -> Dict[str, Optional[str]]:
        """Use LLM to map CSV columns to target schema fields."""
        prompt = f"""Tu es un expert en data engineering. Analyse ce tableau CSV (échantillon).
        Mappe les colonnes brutes vers les champs cibles suivants : {target_fields}.
        Règles :
        1. Retourne UNIQUEMENT un JSON strictement valide, sans explication.
        2. Format: {{"champ_cible": "nom_colonne_csv_brut"}}
        3. Utilise les noms de colonnes EXACTS du CSV (attention aux accents).
        Échantillon CSV : 
        {df_sample_str}"""
        
        logger.info(f"LLM column mapping - target fields: {target_fields}")
        
        response = self.llm.generate_content(
            prompt, 
            generation_config=GenerationConfig(response_mime_type="application/json")
        )
        
        # Handle response (may have multiple parts)
        try:
            json_text = response.text
        except Exception as e:
            logger.warning(f"Could not get response.text: {e}")
            # Try to extract from parts
            if response.candidates and response.candidates[0].content.parts:
                json_text = "".join([p.text for p in response.candidates[0].content.parts if hasattr(p, 'text')])
            else:
                json_text = "{}"
        
        extracted = self._extract_json(json_text)
        mapping = json.loads(extracted)
        logger.info(f"LLM column mapping result: {mapping}")
        return mapping

    def _extract_json(self, text: str) -> str:
        """Extract the first valid JSON object from LLM response."""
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
            decoder = json.JSONDecoder()
            obj, index = decoder.raw_decode(text)
            return json.dumps(obj)
        except Exception as e:
            logger.warning(f"Raw decode failed, falling back to rfind. Error: {e}")
            end = text.rfind("}")
            if end != -1:
                return text[:end + 1]
        
        return text

    def _read_tabular_via_mcp(self, resource_uri: str) -> pd.DataFrame:
        """
        Read tabular data via MCP interface.
        
        Args:
            resource_uri: Resource identifier (file path, GCS URI, etc.)
            
        Returns:
            Pandas DataFrame with the data.
        """
        resource_info = self.mcp.get_resource_info(resource_uri)
        mime_type = resource_info.mime_type if resource_info else get_mime_type(resource_uri)
        
        # Read via MCP
        stream = self.mcp.read_resource(resource_uri)
        
        try:
            if mime_type == 'text/csv':
                header = stream.read(1024)
                if isinstance(header, bytes):
                    header = header.decode('utf-8', errors='ignore')
                stream.seek(0)
                sep = '|' if header.count('|') > header.count(',') and header.count('|') > header.count(';') else (';' if header.count(';') > header.count(',') else ',')
                df = pd.read_csv(stream, sep=sep, low_memory=False)
            else:
                # Excel formats
                df = pd.read_excel(stream)
        finally:
            stream.close()
        
        return df

    def _read_binary_via_mcp(self, resource_uri: str) -> bytes:
        """
        Read binary data (PDF/images) via MCP interface.
        
        Args:
            resource_uri: Resource identifier.
            
        Returns:
            Raw bytes of the file.
        """
        stream = self.mcp.read_resource(resource_uri)
        try:
            return stream.read()
        finally:
            stream.close()

    def _process_fec(self, df: pd.DataFrame, resource_uri: str) -> Dict[str, List[Any]]:
        """Process FEC (French accounting) format using exact column structures."""
        logger.info(f"Detected FEC format. Grouping rows by EcritureNum for {resource_uri}...")
        items_ledger = []
        items_sales = []
        
        # Lowercase columns for reliable access
        df.columns = [str(c).lower() for c in df.columns]
        
        # Parse Dates
        if 'ecrituredate' in df.columns:
            # Try parsing YYYYMMDD string or datetime
            df['ecrituredate_parsed'] = pd.to_datetime(df['ecrituredate'], format='%Y%m%d', errors='coerce')
        else:
            df['ecrituredate_parsed'] = pd.NaT

        # Clean amounts
        for col in ['debit', 'credit', 'quantite']:
            if col in df.columns:
                df[col] = df[col].astype(str).str.replace('€', '').str.replace('$', '').str.replace(' ', '').str.replace(',', '.')
                df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0.0)
                
        # Group by EcritureNum or PieceRef
        group_col = 'ecriturenum' if 'ecriturenum' in df.columns else 'pieceref'
        
        for name, group in df.groupby(group_col):
            try:
                group['comptenum_str'] = group['comptenum'].astype(str)
                
                # Class 6 (Expenses) and Class 7 (Revenues)
                expenses = group[group['comptenum_str'].str.startswith('6')]
                revenues = group[group['comptenum_str'].str.startswith('7')]
                
                # Class 401 (Suppliers) and Class 411 (Clients)
                suppliers = group[group['comptenum_str'].str.startswith('401')]
                clients = group[group['comptenum_str'].str.startswith('411')]
                
                # Extract date from first row of group
                date_val = group['ecrituredate_parsed'].iloc[0] if not pd.isna(group['ecrituredate_parsed'].iloc[0]) else datetime.now()
                
                # If there's an expense line
                for exp_idx, exp_row in expenses.iterrows():
                    amount = float(exp_row['debit'])
                    if amount <= 0: continue
                    label = exp_row['ecriturelib'] if 'ecriturelib' in exp_row and pd.notna(exp_row['ecriturelib']) else exp_row['comptelib']
                    supplier_name = None
                    if not suppliers.empty:
                        supplier_name = suppliers.iloc[0]['compauxlib'] if 'compauxlib' in suppliers.columns and pd.notna(suppliers.iloc[0]['compauxlib']) else suppliers.iloc[0]['comptelib']
                    
                    data_dict = {
                        "origin_file_uri": resource_uri,
                        "status": "PROCESSED",
                        "row_index": int(exp_idx),
                        "date": date_val.to_pydatetime() if hasattr(date_val, 'to_pydatetime') else date_val,
                        "label": label,
                        "amount": amount,
                        "account_code": str(exp_row['comptenum']),
                        "supplier_name": str(supplier_name) if supplier_name else None
                    }
                    items_ledger.append(LedgerTransaction(**data_dict))
                    
                # If there's a revenue line
                for _, rev_row in revenues.iterrows():
                    amount = float(rev_row['credit'])
                    if amount <= 0: continue
                    product_name = rev_row['ecriturelib'] if 'ecriturelib' in rev_row and pd.notna(rev_row['ecriturelib']) else rev_row['comptelib']
                    client_name = None
                    if not clients.empty:
                        client_name = clients.iloc[0]['compauxlib'] if 'compauxlib' in clients.columns and pd.notna(clients.iloc[0]['compauxlib']) else clients.iloc[0]['comptelib']
                        
                    quantity = float(rev_row['quantite']) if 'quantite' in rev_row and pd.notna(rev_row['quantite']) else 0.0
                    # For sales, we definitely want the actual quantity to compute intensity. 
                    # If it's missing or 0, we'll keep it as 0 so it doesn't artificially inflate intensity with 1s.
                    unit = str(rev_row['unite']) if 'unite' in rev_row and pd.notna(rev_row['unite']) else "unit"
                    if unit == 'nan': unit = "unit"

                    data_dict = {
                        "origin_file_uri": resource_uri,
                        "status": "PROCESSED",
                        "product_name": product_name,
                        "revenue": amount,
                        "quantity": quantity,
                        "unit": unit,
                        "destination": str(client_name) if client_name else None
                    }
                    items_sales.append(SalesFlow(**data_dict))
                    
            except Exception as e:
                logger.warning(f"Error processing FEC group {name}: {e}")
                
        logger.info(f"FEC Parsing Complete: Found {len(items_ledger)} Expenses and {len(items_sales)} Sales.")
        return {
            "ledger_transactions": items_ledger,
            "sales": items_sales
        }

    def _process_spreadsheet(self, resource_uri: str) -> Dict[str, List[BaseIngestedData]]:
        """Process tabular files (CSV/Excel) via MCP."""
        logger.info(f"Processing spreadsheet via MCP: {resource_uri}")
        
        # Read via MCP
        df = self._read_tabular_via_mcp(resource_uri)
        df = self._clean_dataframe(df)
        
        # Detect data type from columns
        col_text = " ".join([str(c).lower() for c in df.columns])
        is_fec = all(k in col_text for k in ["debit", "credit", "ecriturenum", "comptenum"])
        is_ledger = any(k in col_text for k in ["debit", "credit", "montant", "solde", "compte", "libelle"])
        is_sales = any(k in col_text for k in ["produit", "quantité", "quantity", "tonnes", "poids", "destination"])

        if is_fec:
            return self._process_fec(df, resource_uri)

        if is_ledger:
            target_fields = ["date", "label", "amount", "currency", "supplier_name", "account_code", "journal_code", "quantity", "unit"]
        elif is_sales:
            target_fields = ["product_name", "quantity", "unit", "revenue", "destination"]
        else:
            logger.warning(f"Unknown tabular type in {resource_uri}")
            return {}
        
        # LLM column mapping
        mapping = self._map_columns_with_llm(df.head(5).to_markdown(index=False), target_fields)
        
        items_ledger = []
        items_sales = []
        failed_rows = []
        
        logger.info(f"Processing {len(df)} rows with mapping: {mapping}")
        
        for idx, row in df.iterrows():
            try:
                data_dict = {"origin_file_uri": resource_uri, "status": "PROCESSED"}
                
                for field, csv_col in mapping.items():
                    if csv_col and csv_col in row.index:  # Use .index to check column names
                        val = row[csv_col]
                        
                        # Handle NaN values
                        if pd.isna(val):
                            continue
                            
                        if "date" in field:
                            # Handle both string and datetime types
                            if isinstance(val, str):
                                parsed_date = pd.to_datetime(val, errors='coerce')
                            else:
                                parsed_date = pd.to_datetime(val, errors='coerce')
                            
                            if pd.isna(parsed_date):
                                logger.warning(f"Row {idx}: Failed to parse date '{val}'")
                                continue
                            data_dict[field] = parsed_date.to_pydatetime()
                            
                        elif field in ["account_code", "journal_code", "destination", "product_name", "unit"]:
                            data_dict[field] = str(val) if val else None
                            
                        elif field in ["amount", "quantity", "revenue"]:
                            if isinstance(val, (int, float)):
                                data_dict[field] = float(val)
                            else:
                                val_clean = str(val).replace('€', '').replace('$', '').replace(',', '.').replace(' ', '').strip()
                                parsed_num = pd.to_numeric(val_clean, errors='coerce')
                                if pd.isna(parsed_num):
                                    logger.warning(f"Row {idx}: Failed to parse amount '{val}'")
                                    continue
                                data_dict[field] = float(parsed_num)
                        else:
                            data_dict[field] = val
                
                if is_ledger:
                    journal_code = data_dict.pop("journal_code", "")
                    if journal_code and "VEN" in journal_code.upper():
                        # Map to SalesFlow instead
                        sale_data = {
                            "origin_file_uri": data_dict["origin_file_uri"],
                            "status": data_dict["status"],
                            "product_name": data_dict.get("label", "Unknown Product"),
                            "revenue": data_dict.get("amount", 0.0),
                            "quantity": data_dict.get("quantity", 0.0) if data_dict.get("quantity") else 0.0,
                            "unit": data_dict.get("unit", "unit") if data_dict.get("unit") else "unit",
                            "destination": data_dict.get("supplier_name", None)
                        }
                        item = SalesFlow(**sale_data)
                        items_sales.append(item)
                    else:
                        data_dict["row_index"] = idx
                        required = ["date", "label", "amount"]
                        missing = [f for f in required if f not in data_dict or data_dict.get(f) is None]
                        if missing:
                            failed_rows.append((idx, f"Missing required ledger fields: {missing}"))
                            continue
                        item = LedgerTransaction(**data_dict)
                        items_ledger.append(item)
                elif is_sales:
                    # Pure sales table
                    required = ["product_name"] # quantity might be inferred later or missing
                    missing = [f for f in required if f not in data_dict or data_dict.get(f) is None]
                    if missing:
                        failed_rows.append((idx, f"Missing required sales fields: {missing}"))
                        continue
                        
                    # Ensure quantity defaults to 0.0 if not found, not 1.0, otherwise intensity breaks
                    if "quantity" not in data_dict or data_dict.get("quantity") is None:
                        data_dict["quantity"] = 0.0
                        
                    item = SalesFlow(**data_dict)
                    items_sales.append(item)
                
            except Exception as e:
                failed_rows.append((idx, str(e)))
                logger.warning(f"Row {idx} parsing failed: {e}")
        
        total_items = len(items_ledger) + len(items_sales)
        logger.info(f"Successfully parsed {total_items} out of {len(df)} rows")
        if failed_rows:
            logger.warning(f"Failed rows ({len(failed_rows)}): {failed_rows[:5]}...")
        
        results = {}
        if items_ledger:
            results["ledger_transactions"] = items_ledger
        if items_sales:
            results["sales"] = items_sales
            
        return results

    def _process_pdf(self, resource_uri: str) -> Dict[str, List[BaseIngestedData]]:
        """Process PDF/image documents via MCP and LLM vision."""
        logger.info(f"Processing document via MCP: {resource_uri}")

        # Deterministic demo override (no-op unless DECARBON_DEMO=bouttemy).
        from src.demo import bouttemy
        if bouttemy.enabled():
            demo_result = bouttemy.demo_pdf_extraction(resource_uri)
            if demo_result is not None:
                logger.info(f"[DEMO] Deterministic extraction for {resource_uri}")
                return demo_result

        # Read binary via MCP
        file_data = self._read_binary_via_mcp(resource_uri)
        
        # Determine MIME type
        from vertexai.generative_models import Part
        
        resource_info = self.mcp.get_resource_info(resource_uri)
        mime_type = resource_info.mime_type if resource_info else get_mime_type(resource_uri)
        
        # Map common MIME types
        if mime_type == 'application/pdf':
            part_mime_type = "application/pdf"
        elif mime_type == 'image/png':
            part_mime_type = "image/png"
        else:
            part_mime_type = "image/jpeg"
        
        file_part = Part.from_data(data=file_data, mime_type=part_mime_type)
        
        prompt = """You are a precise document parser. Analyze this invoice/delivery note and extract the following information.
        
        STRICT OUTPUT FORMAT:
        You must return ONLY a JSON object. No preamble, no markdown blocks.
        
        {
          "document_type": "ENERGY_BILL" | "WATER_BILL" | "DELIVERY_NOTE" | "SALES_INVOICE",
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
        - If this is a "Facture client" or Sales Invoice (revenue generated by the user's company), use "SALES_INVOICE".
        """
        
        try:
            response = self.llm.generate_content(
                [file_part, prompt], 
                generation_config=GenerationConfig(response_mime_type="application/json")
            )
            raw_text = response.text
            logger.info(f"Raw LLM Response: {raw_text}")
            
            json_text = self._extract_json(raw_text)
            data = json.loads(json_text)
            logger.info(f"Extracted PDF Data: {data}")
            
            results = {}
            physical_docs = []
            sales_docs = []
            doc_type = data.get("document_type")
            
            for item in data.get("line_items", []):
                raw_unit = item.get("unit", "").lower()
                
                # Normalize units
                if raw_unit in ["kwh", "mwh"]:
                    unit = "kWh"
                elif raw_unit in ["l", "litres"]:
                    unit = "L"
                elif raw_unit in ["t", "tonnes"]:
                    unit = "Tonnes"
                elif raw_unit == "kg":
                    unit = "kg"
                elif "m3" in raw_unit:
                    unit = "m³"
                else:
                    unit = raw_unit
                
                resource_label = item.get("description", "Unknown Resource")
                supplier = data.get("supplier", "")
                supplier_lower = supplier.lower() if supplier else ""
                
                if doc_type == "SALES_INVOICE":
                    sales_docs.append(SalesFlow(
                        origin_file_uri=resource_uri,
                        product_name=resource_label,
                        quantity=float(item.get("quantity", 1.0)),
                        unit=unit,
                        revenue=data.get("total_amount_ht", 0.0),
                        destination=supplier
                    ))
                else:
                    # Smart resource labeling
                    if doc_type == "ENERGY_BILL":
                        if "edf" in supplier_lower or "elec" in resource_label.lower():
                            resource_label = "Électricité"
                        elif "total" in supplier_lower or "fuel" in resource_label.lower():
                            resource_label = "Gazole"
                    
                    if "veolia" in supplier_lower or "eau" in resource_label.lower():
                        resource_label = "Eau"
                        doc_type = "WATER_BILL"
                    
                    physical_docs.append(PhysicalDocument(
                        origin_file_uri=resource_uri,
                        document_type=doc_type,
                        site_name="Main Site",
                        supplier_name=supplier,
                        resource_label=resource_label,
                        quantity=float(item.get("quantity", 0.0)),
                        unit=unit,
                        amount_eur=data.get("total_amount_ht", 0.0),
                        period_start=datetime.now(),
                        period_end=datetime.now()
                    ))
            
            if physical_docs:
                results["physical_documents"] = physical_docs
            if sales_docs:
                results["sales"] = sales_docs
            
            return results
            
        except Exception as e:
            logger.error(f"PDF Processing failed: {e}")
            return {}

    def route_and_process(self, resource_uri: str) -> Dict[str, List[Any]]:
        """
        Main entry point: route resource to appropriate processor.
        
        Uses MCP interface to determine resource type and process accordingly.
        
        Args:
            resource_uri: Resource identifier (file path, GCS URI, etc.)
            
        Returns:
            Dictionary with extracted data keyed by type.
        """
        # Get MIME type via MCP or fallback to extension
        resource_info = self.mcp.get_resource_info(resource_uri)
        mime_type = resource_info.mime_type if resource_info else get_mime_type(resource_uri)
        
        logger.info(f"Routing resource: {resource_uri} (MIME: {mime_type})")
        
        if mime_type in TABULAR_MIME_TYPES:
            return self._process_spreadsheet(resource_uri)
        elif mime_type in DOCUMENT_MIME_TYPES:
            return self._process_pdf(resource_uri)
        else:
            logger.warning(f"Unsupported resource type: {mime_type}")
            return {}

    def list_available_resources(self, path: str = ".") -> List[MCPResource]:
        """
        List available resources via MCP.
        
        This enables discovery of data sources without hardcoded paths.
        
        Args:
            path: Directory or container path to list.
            
        Returns:
            List of MCPResource objects.
        """
        return self.mcp.list_resources(path)


if __name__ == "__main__":
    agent = IngestionAgent()
    print("IngestionAgent ready with MCP support.")
