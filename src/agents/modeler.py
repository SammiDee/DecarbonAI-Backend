import logging
import uuid
import json
import os
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime

import networkx as nx
import vertexai
from vertexai.generative_models import GenerativeModel, GenerationConfig
from tenacity import retry, stop_after_attempt, wait_exponential

from src.core.state import AgentState
from src.core.graph import CarbonGraph
from src.domain.models import LedgerTransaction, PhysicalDocument, AgriculturalSurface, SalesFlow
from src.domain.graph_schema import ProcessNode, ResourceNode, FlowEdge

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- CONSTANTS & DETERMINISTIC IDs ---
NAMESPACE_PROCESS = uuid.uuid5(uuid.NAMESPACE_DNS, "decarbonai.process")

PROCESSES_CONFIG = {
    "CULTURE": {"label": "Culture Amont", "uuid": uuid.uuid5(NAMESPACE_PROCESS, "culture")},
    "FORCAGE": {"label": "Forçage Hydroponique", "uuid": uuid.uuid5(NAMESPACE_PROCESS, "forcage")},
    "CONDITIONNEMENT": {"label": "Conditionnement", "uuid": uuid.uuid5(NAMESPACE_PROCESS, "conditionnement")},
    "LOGISTIQUE": {"label": "Logistique Aval", "uuid": uuid.uuid5(NAMESPACE_PROCESS, "logistique")},
    "STRUCTURE": {"label": "Frais Généraux / Structure", "uuid": uuid.uuid5(NAMESPACE_PROCESS, "structure")},
}

class ModelerAgent:
    """
    Agent 'Enquêteur' qui transforme les données brutes (Transactions, Factures)
    en un Graphe de Flux Physiques (ResourceNodes -> ProcessNodes).
    """

    def __init__(self, project_id: str = None, location: str = "us-central1"):
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID")
        self.location = location
        
        # Init Vertex AI
        if self.project_id:
            try:
                vertexai.init(project=self.project_id, location=self.location)
            except Exception as e:
                logger.warning(f"Vertex AI init failed: {e}")
        
        # Use confirmed working model (Gemini 2.5 Flash)
        self.llm = GenerativeModel("gemini-2.5-flash")

    def _init_standard_processes(self, graph: CarbonGraph):
        """
        Assure que les processus standards de l'usine existent dans le graphe.
        """
        for key, config in PROCESSES_CONFIG.items():
            node = ProcessNode(
                id=config["uuid"],
                label=config["label"],
                properties={"type": "standard_process", "key": key}
            )
            graph.add_node(node)

    def _match_bill_to_transaction(self, tx: LedgerTransaction, docs: List[PhysicalDocument]) -> Optional[PhysicalDocument]:
        """
        Tente de réconcilier une transaction comptable avec une preuve physique (Facture, BL).
        Uses fuzzy supplier name matching (bidirectional substring check).
        """
        if not tx.supplier_name:
            return None
        
        tx_supplier = tx.supplier_name.lower().strip()
        
        for doc in docs:
            # 1. Check Supplier Match (Fuzzy - Bidirectional)
            if doc.supplier_name:
                doc_supplier = doc.supplier_name.lower().strip()
                
                # Match if either name contains the other (handles "SMURFIT KAPPA" vs "SMURFIT KAPPA SA")
                supplier_match = (doc_supplier in tx_supplier) or (tx_supplier in doc_supplier)
                
                if supplier_match:
                    # Match found by Supplier Name!
                    logger.info(f"Supplier match: '{tx.supplier_name}' <-> '{doc.supplier_name}'")
                    
                    # Check Amount if available (optional validation)
                    if doc.amount_eur and doc.amount_eur > 0 and tx.amount:
                        delta = abs(tx.amount - doc.amount_eur)
                        if delta / (doc.amount_eur + 0.01) > 0.10:
                            # Amount mismatch > 10%, might be different bill
                            # But for POC, if supplier matches, still return it
                            pass
                    
                    return doc
                
            # 2. Check Amount Match (Fallback if supplier name fuzzy/missing)
            if doc.amount_eur and doc.amount_eur > 0 and tx.amount:
                delta = abs(tx.amount - doc.amount_eur)
                if delta / (doc.amount_eur + 0.01) <= 0.05:
                    return doc

        return None

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def _classify_transaction(self, tx: LedgerTransaction) -> Dict[str, Any]:
        """
        Utilise Gemini pour classifier sémantiquement la dépense.
        Enable Google Search Grounding to identify suppliers.
        """
        from vertexai.generative_models import Tool
        from vertexai.generative_models import Tool, grounding
        
        # Helper for modern Google Search Grounding (API requires 'google_search' field)
        # Verify if GoogleSearchRetrieval exists to confirm we have grounding lib, but usage is via dict
        gs_tool = Tool.from_dict({
            "google_search": {} 
        })
        
        tools = [gs_tool]
        
        prompt = f"""
        Tu es un expert Bilan Carbone. Analyse cette dépense comptable.
        Utilise Google Search pour identifier l'activité réelle du fournisseur si tu ne le connais pas.
        
        Input :
        - Fournisseur : {tx.supplier_name}
        - Libellé : {tx.label}
        - Compte : {tx.account_code}
        - Montant : {tx.amount} {tx.currency}

        Tâche :
        1. Recherche sur le web qui est "{tx.supplier_name}" et ce qu'ils vendent.
        2. Identifie le flux physique précis. UTILISE DES TERMES STANDARDS (ex: 'Électricité', 'Gaz naturel', 'Gazole', 'Carton', 'Semences'). NE PAS METTRE DE SUFFIXE COMME "(Facturé)".
        3. Associe le Poste d'Émission Bilan Carbone (1 à 23).
        4. Estime le Scope (1, 2 ou 3).
        5. Suggère le Processus cible : ['Culture Amont', 'Forçage Hydroponique', 'Conditionnement', 'Logistique Aval', 'Frais Généraux / Structure'].

        Retourne un JSON strictement valide : 
        {{ 
            "physical_resource": "...", 
            "scope": int, 
            "abc_post": "...", 
            "target_process": "..." 
        }}
        """

        try:
            # We do NOT use response_mime_type='application/json' because it sometimes conflicts
            # with Tool Usage (Grounding) where the model adds citations or reasoning.
            response = self.llm.generate_content(
                prompt,
                tools=tools, # Enable search
            )
            
            # Debug logging
            logger.info(f"LLM Response Candidates: {len(response.candidates)}")
            if response.candidates:
                cand = response.candidates[0]
                logger.info(f"Finish Reason: {cand.finish_reason}")
                logger.info(f"Content Parts: {len(cand.content.parts)}")
                # Log first part for debug
                if cand.content.parts:
                    logger.info(f"Part 0 snippet: {cand.content.parts[0].text[:100]}...")
            
            try:
                # Vertex AI SDK returns all parts concatenated in .text, 
                # but sometimes citations breaks it? Usually it works.
                json_text = response.text
            except Exception as exc:
                logger.warning(f"Could not access response.text: {exc}")
                # Try manual part concatenation
                try:
                    json_text = "".join([p.text for p in response.candidates[0].content.parts])
                except:
                    json_text = ""

            # Robust Parsing Strategy
            # 1. Try to find JSON block in Markdown
            start_idx = json_text.find("```json")
            if start_idx != -1:
                end_idx = json_text.find("```", start_idx + 7)
                if end_idx != -1:
                    json_text = json_text[start_idx + 7 : end_idx].strip()
            
            # 2. If no "```json", look for generic "```"
            elif "```" in json_text:
                parts = json_text.split("```")
                # usually the code is in parts[1]
                if len(parts) > 1:
                    json_text = parts[1].strip()

            # 3. If still just text, try to find start/end brackets
            else:
                s = json_text.find("{")
                e = json_text.rfind("}")
                if s != -1 and e != -1:
                    json_text = json_text[s : e + 1]

            if not json_text:
                logger.error("Empty JSON text received from LLM.")
                # Log full text for deeper debug
                logger.error(f"Full response text was: {response.text}")
                raise ValueError("Empty JSON")
                
            return json.loads(json_text)
        except Exception as e:
            logger.error(f"LLM Classification failed for tx {tx.label}: {e}")
            return self._classify_transaction_fallback(tx)

    def _classify_transaction_fallback(self, tx: LedgerTransaction) -> Dict[str, Any]:
        """Fallback classification without Search."""
        return {
            "physical_resource": f"Unknown Service ({tx.supplier_name})",
            "scope": 3,
            "abc_post": "Achats de services",
            "target_process": "Frais Généraux / Structure"
        }

    def messages_to_uuid(self, *args) -> uuid.UUID:
        """Helper for deterministic UUIDs based on content."""
        content = "-".join([str(a) for a in args])
        return uuid.uuid5(uuid.NAMESPACE_DNS, content)

    def build_graph(self, state: AgentState) -> AgentState:
        """
        Construction du Knowledge Graph à partir de l'état (Transactions, Factures, etc.).
        """
        # 1. Recover or Init Graph
        graph_wrapper = CarbonGraph()
        if state.get("graph_snapshot"):
            # Load existing networkx graph
            graph_wrapper._graph = state["graph_snapshot"]
        
        # 2. Init Standard Processes
        self._init_standard_processes(graph_wrapper)
        
        # Support both root-level and nested 'ingested_data'
        ingested = state.get("ingested_data", {})
        
        transactions = ingested.get("ledger_transactions") or state.get("ledger_transactions", [])
        # We now use "physical_documents" instead of "energy_bills"
        if ingested.get("physical_documents"):
            docs = ingested.get("physical_documents")
        elif state.get("physical_documents"):
            docs = state.get("physical_documents")
        else:
             # Fallback for backward compatibility if ingestion returns "energy_bills"
             docs = ingested.get("energy_bills") or state.get("energy_bills", [])

        surfaces = ingested.get("surfaces") or state.get("surfaces", [])
        sales = ingested.get("sales") or state.get("sales", [])

        # 3. Process Ledger Transactions
        logger.info(f"Processing {len(transactions)} transactions...")
        matched_doc_indices = set()
        
        for tx in transactions:
            # Filter noise for POC
            if tx.amount < 100:
                continue

            # A. Reconciliation
            matched_doc = self._match_bill_to_transaction(tx, docs)
            
            resource_label = ""
            quantity = 0.0
            unit = ""
            quality = ""
            target_process_name = ""
            
            if matched_doc:
                # MATCH FOUND -> PHYSICAL DATA
                logger.info(f"Matched Tx {tx.label} with Doc {matched_doc.resource_label} ({matched_doc.quantity} {matched_doc.unit})")
                
                # Mark doc as matched (using its index if we had one, but we can't easily. 
                # Let's use a simpler approach: remember the object itself if we can, or just its label/qty pair for POC)
                # Actually, let's just use the doc's identity if possible.
                matched_doc_indices.add(id(matched_doc))
                
                # Use the clean label from the doc/ingestion
                resource_label = matched_doc.resource_label
                quantity = matched_doc.quantity
                unit = matched_doc.unit
                quality = "PHYSICAL_PROOF"
                
                # Classify for Process Target only
                classification = self._classify_transaction(tx)
                target_process_name = classification.get("target_process", "Frais Généraux / Structure")
                
            else:
                # NO MATCH -> MONETARY ESTIMATE
                classification = self._classify_transaction(tx)
                
                resource_label = classification.get("physical_resource", "Flux Inconnu")
                quantity = tx.amount
                unit = "EUR"
                quality = "MONETARY_ESTIMATE"
                target_process_name = classification.get("target_process", "Frais Généraux / Structure")

            # B. Create Resource Node
            # Deterministic ID based on TX source to allow re-runs
            res_id = self.messages_to_uuid("resource", tx.origin_file_uri, tx.row_index)
            
            res_node = ResourceNode(
                id=res_id,
                label=resource_label,
                properties={
                    "quality": quality,
                    "scope": classification.get("scope"),
                    "abc_post": classification.get("abc_post"),
                    "origin_tx_label": tx.label
                }
            )
            graph_wrapper.add_node(res_node)

            # C. Connect to Target Process
            # Find target UUID
            target_uuid = PROCESSES_CONFIG["STRUCTURE"]["uuid"] # Default
            
            # Map LLM string to UUID
            for key, config in PROCESSES_CONFIG.items():
                if config["label"] == target_process_name:
                    target_uuid = config["uuid"]
                    break
            
            # Add Flow Edge
            try:
                # We need the target node object to add flow? 
                # CarbonGraph.add_flow takes BaseGraphNode objects.
                # We can re-construct a minimal node object or fetch from graph if we had a getter.
                # Since we know the UUID and Label, we can just make a dummy object for the method signature
                # as add_flow only uses ID for edges, but passes ID to add_edge.
                # Wait, add_flow checks if node exists.
                
                # Fetch target node minimal info
                target_node = ProcessNode(id=target_uuid, label=target_process_name)
                
                graph_wrapper.add_flow(res_node, target_node, quantity, unit)
            except Exception as e:
                logger.error(f"Failed to wire {res_node.label} to {target_process_name}: {e}")

        # 3.5 Process Standalone Physical Documents (Unmatched)
        unmatched_docs = [d for d in docs if id(d) not in matched_doc_indices]
        if unmatched_docs:
            logger.info(f"Processing {len(unmatched_docs)} standalone physical documents...")
            for doc in unmatched_docs:
                # Basic classification for standalone docs
                # For now, default to STRUCTURE or simple keyword check
                target_process_name = "Frais Généraux / Structure"
                if any(k in doc.resource_label.lower() for k in ["culture", "engrais", "semence", "herbicide"]):
                    target_process_name = "Culture Amont"
                elif any(k in doc.resource_label.lower() for k in ["chauffage", "hydro", "serre"]):
                    target_process_name = "Forçage Hydroponique"

                res_id = self.messages_to_uuid("standalone_doc", doc.origin_file_uri, doc.resource_label, doc.quantity)
                res_node = ResourceNode(
                    id=res_id,
                    label=doc.resource_label,
                    properties={
                        "quality": "PHYSICAL_PROOF",
                        "scope": "3" if target_process_name == "Culture Amont" else "1", # Rough guess
                        "origin_doc_type": doc.document_type
                    }
                )
                graph_wrapper.add_node(res_node)
                
                target_uuid = PROCESSES_CONFIG["STRUCTURE"]["uuid"]
                for key, config in PROCESSES_CONFIG.items():
                    if config["label"] == target_process_name:
                        target_uuid = config["uuid"]
                        break
                
                target_node = ProcessNode(id=target_uuid, label=target_process_name)
                graph_wrapper.add_flow(res_node, target_node, doc.quantity, doc.unit)

        # 4. Process Surfaces (PAC)
        for surf in surfaces:
            # Create Surface Resource Node
            surf_id = self.messages_to_uuid("surface", surf.parcel_id or "unknown", surf.crop_type)
            surf_node = ResourceNode(
                id=surf_id,
                label=f"Parcelle {surf.crop_type}",
                properties={"quality": "PHYSICAL_PROOF", "type": "land_surface"}
            )
            graph_wrapper.add_node(surf_node)
            
            # Link to CULTURE
            target_culture = ProcessNode(id=PROCESSES_CONFIG["CULTURE"]["uuid"], label="Culture Amont")
            graph_wrapper.add_flow(surf_node, target_culture, surf.surface_ha, "Ha")

        # 5. Process Sales
        for sale in sales:
            # Create Product Resource Node
            prod_id = self.messages_to_uuid("product", sale.product, sale.destination or "any")
            prod_node = ResourceNode(
                id=prod_id,
                label=f"Vente {sale.product}",
                properties={"destination": sale.destination}
            )
            graph_wrapper.add_node(prod_node)
            
            # Link FROM Logistique (Outputs are usually creating flows? Or flows go TO sales?)
            # Architecture says: "flux physiques".
            # Sales are outputs OF the factory.
            # So Process Logistique -> Product Node.
            
            source_log = ProcessNode(id=PROCESSES_CONFIG["LOGISTIQUE"]["uuid"], label="Logistique Aval")
            graph_wrapper.add_flow(source_log, prod_node, sale.quantity_tonnes, "Tonnes")


        # Save back to state
        state["graph_snapshot"] = graph_wrapper._graph
        return state

if __name__ == "__main__":
    print("ModelerAgent file ready.")
