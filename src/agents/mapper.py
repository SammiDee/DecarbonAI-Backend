import logging
import pickle
import re
import sys
import uuid
import os
from typing import List, Optional, Tuple, Any, Dict
from pathlib import Path
from datetime import datetime

import numpy as np
import scipy.spatial.distance as distance
from vertexai.language_models import TextEmbeddingModel

from src.core.state import AgentState
from src.core.graph import CarbonGraph
from src.domain.models import EmissionFactor
from src.domain.graph_schema import EmissionFactorNode, MappedEdge, ResourceNode

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
KB_PATH = Path("data/knowledge_base.pkl")
SIMILARITY_THRESHOLD = 0.70
MONETARY_THRESHOLD = 0.60  # Raised from 0.50 to avoid bad matches

# Current audit year (for selecting most recent factors)
AUDIT_YEAR = datetime.now().year

# =============================================================================
# PRIORITY MAPPINGS: Hardcoded rules for critical resources
# These bypass semantic search for guaranteed correct matching
# Format: { "keyword": { "factor_name": str, "unit_filter": str, "prefer_recent": bool } }
# =============================================================================
PRIORITY_MAPPINGS: Dict[str, Dict[str, Any]] = {
    # ENERGY - Direct physical units
    "électricité": {
        "factor_pattern": r"Électricité.*mix",  # Regex pattern
        "unit_filter": "kgCO2e/kWh",
        "prefer_recent": True,
        "geo_filter": "France",
    },
    "gaz naturel": {
        "factor_pattern": r"^Gaz naturel$",
        "unit_filter": "kgCO2e/kWh PCI",
        "prefer_recent": True,
    },
    
    # WATER - Critical: must use m³ factor, not monetary
    "eau": {
        "factor_pattern": r"Eau de reseau|Eau du réseau|Eau potable",
        "unit_filter": "kgCO2e/m³",
        "prefer_recent": True,
        "fallback_value": 0.132,  # Default if not found
    },
    
    # FUEL - Context-aware rules!
    # "gazole" is handled by CONTEXT_AWARE_MAPPINGS below (depends on process)
    "gnr": {
        "factor_pattern": r"Gazole non routier",
        "unit_filter": "kgCO2e/litre",
        "prefer_recent": True,
    },
    "carburant véhicule": {
        "factor_pattern": r"Gazole routier",
        "unit_filter": "kgCO2e/litre",
        "prefer_recent": True,
    },
    
    # PACKAGING
    "carton": {
        "factor_pattern": r"^Carton$",
        "unit_filter": "kgCO2e/tonne",
        "prefer_recent": True,
        "prefer_value": 670,  # Prefer virgin cardboard (conservative)
    },
    
    # SERVICES - Monetary, prefer most recent year
    "assurance": {
        "factor_pattern": r"Assurance.*retraite",
        "unit_filter": "kgCO2e/keuro",
        "prefer_recent": True,
    },
    "comptab": {
        "factor_pattern": r"Services juridiques et comptables",
        "unit_filter": "kgCO2e/keuro",
        "prefer_recent": True,
    },
    "location": {
        "factor_pattern": r"Location.*biens",
        "unit_filter": "kgCO2e/keuro",
        "prefer_recent": True,
    },
    
    # TRANSPORT
    "transport": {
        "factor_pattern": r"Transport.*marchandises|Articulé",
        "unit_filter": "kgCO2e/t.km",
        "prefer_recent": True,
    },
}

# =============================================================================
# CONTEXT-AWARE MAPPINGS: Rules that depend on the connected Process
# Format: { "resource_keyword": [ { "process_keywords": [...], "factor_config": {...} }, ... ] }
# The FIRST matching process context wins
# =============================================================================
CONTEXT_AWARE_MAPPINGS: Dict[str, List[Dict[str, Any]]] = {
    "gazole": [
        # CONTEXT 1: Logistique / Transport → Gazole ROUTIER (trucks)
        {
            "process_keywords": ["logistique", "transport", "expedition", "livraison", "aval"],
            "factor_config": {
                "factor_pattern": r"Gazole routier",
                "unit_filter": "kgCO2e/litre",
                "prefer_recent": True,
            },
            "rule_name": "Context: Transport → Gazole Routier"
        },
        # CONTEXT 2: Culture / Tracteur → Gazole NON ROUTIER (GNR)
        {
            "process_keywords": ["culture", "tracteur", "agricole", "champ", "amont", "structure"],
            "factor_config": {
                "factor_pattern": r"Gazole non routier",
                "unit_filter": "kgCO2e/litre",
                "prefer_recent": True,
            },
            "rule_name": "Context: Agriculture → GNR"
        },
        # DEFAULT: If no context match, use non-routier (conservative for agriculture)
        {
            "process_keywords": [],  # Empty = default fallback
            "factor_config": {
                "factor_pattern": r"Gazole non routier",
                "unit_filter": "kgCO2e/litre",
                "prefer_recent": True,
            },
            "rule_name": "Default: Gazole Non Routier"
        },
    ],
}

# Unit Groups for Normalization / Safety
UNIT_GROUPS = {
    "CURRENCY": {
        "resources": ["eur", "k€", "euro", "euros"],
        "factors": ["eur", "k€", "euro", "keuro"]
    },
    "MASS": {
        "resources": ["kg", "t", "tonne", "tonnes", "g"],
        "factors": ["kg", "t", "g", "tonne"]
    },
    "ENERGY": {
        "resources": ["kwh", "mwh", "gj", "gje"],
        "factors": ["kwh", "gj"]
    },
    "VOLUME": {
        "resources": ["l", "litre", "litres", "m3", "m³"],
        "factors": ["litre", "m3", "m³"]
    },
    "UNIT": {
        "resources": ["u", "unit", "pce", "piece", "pieces"],
        "factors": ["unité", "u", "pce"]
    }
}

class EmissionMapperAgent:
    """
    Agent 'Stratège' qui connecte les Flux Physiques (ResourceNodes)
    aux Facteurs d'Émission ADEME (EmissionFactorNodes).
    Applique des filtres scientifiques stricts (Unités, Seuil de similarité).
    """

    def __init__(self):
        # 1. Load Knowledge Base
        if not KB_PATH.exists():
            raise FileNotFoundError(f"Knowledge Base not found at {KB_PATH}. Run 'python scripts/ingest_ademe.py' first.")
        
        logger.info(f"Loading Knowledge Base from {KB_PATH}...")
        with open(KB_PATH, "rb") as f:
            self.kb_data: List[Tuple[EmissionFactor, List[float]]] = pickle.load(f)
        
        # Unzip for vectorized operations
        self.factors = [item[0] for item in self.kb_data]
        self.embeddings = np.array([item[1] for item in self.kb_data])
        
        logger.info(f"Loaded {len(self.factors)} Emission Factors. Matrix shape: {self.embeddings.shape}")

        # 1b. Pre-compute Unit Groups for Factors
        # This speeds up filtering in _find_best_factor
        self.factor_groups = []
        for f in self.factors:
            f_unit = f.unit.lower()
            # Determine group
            assigned_group = "OTHER"
            for g_name, patterns in UNIT_GROUPS.items():
                parts = f_unit.split("/")
                denominator = parts[1] if len(parts) > 1 else f_unit
                if any(pat in denominator for pat in patterns["factors"]):
                    assigned_group = g_name
                    break
            self.factor_groups.append(assigned_group)
            
        self.factor_groups = np.array(self.factor_groups) # For boolean masking

        # 2. Init Embedding Model
        project_id = os.getenv("GCP_PROJECT_ID")
        if project_id:
            pass
            
        self.embedding_model = TextEmbeddingModel.from_pretrained("text-embedding-004")

    def _get_unit_group(self, unit: str) -> str:
        """Determine group for a given unit string."""
        u = unit.lower().strip()
        for g_name, patterns in UNIT_GROUPS.items():
            if u in patterns["resources"]:
                return g_name
        return "OTHER"

    def _extract_year_from_factor(self, factor: EmissionFactor) -> Optional[int]:
        """Extract year from factor name or unit (e.g., 'keuro (2023) HT')."""
        # Check in name
        match = re.search(r'\b(20\d{2})\b', factor.name)
        if match:
            return int(match.group(1))
        # Check in unit
        match = re.search(r'\b(20\d{2})\b', factor.unit)
        if match:
            return int(match.group(1))
        return None

    def _apply_factor_config(self, resource_label: str, config: Dict[str, Any], rule_name: str) -> Optional[Tuple[EmissionFactor, float, str]]:
        """
        Apply a factor configuration to find matching emission factors.
        Shared logic for both PRIORITY_MAPPINGS and CONTEXT_AWARE_MAPPINGS.
        """
        pattern = config.get("factor_pattern", "")
        unit_filter = config.get("unit_filter", "")
        prefer_recent = config.get("prefer_recent", False)
        prefer_value = config.get("prefer_value", None)
        
        # Find matching factors
        candidates = []
        for factor in self.factors:
            if not re.search(pattern, factor.name, re.IGNORECASE):
                continue
            if unit_filter and unit_filter.lower() not in factor.unit.lower():
                continue
            candidates.append(factor)
        
        if not candidates:
            logger.warning(f"Config '{rule_name}' found no candidates for '{resource_label}'.")
            return None
        
        # Select best candidate
        best_factor = candidates[0]
        
        if prefer_recent:
            candidates_with_years = [(f, self._extract_year_from_factor(f) or 0) for f in candidates]
            candidates_with_years.sort(key=lambda x: x[1], reverse=True)
            
            if candidates_with_years:
                max_year = candidates_with_years[0][1]
                recent_candidates = [f for f, y in candidates_with_years if y == max_year]
                
                if prefer_value and recent_candidates:
                    for f in recent_candidates:
                        if abs(f.factor_value - prefer_value) < 1:
                            best_factor = f
                            break
                    else:
                        best_factor = recent_candidates[0]
                else:
                    best_factor = recent_candidates[0] if recent_candidates else candidates[0]
                
                if max_year > 0:
                    logger.info(f"   Selected factor from year {max_year}: {best_factor.name}")
        
        logger.info(f"✅ PRIORITY MATCH: '{resource_label}' -> '{best_factor.name}' ({best_factor.unit}, value={best_factor.factor_value})")
        return (best_factor, 1.0, rule_name)

    def _find_priority_match(self, resource_label: str, resource_unit: str, process_context: str = "") -> Optional[Tuple[EmissionFactor, float, str]]:
        """
        Check if resource matches a priority rule (hardcoded mappings).
        Now supports CONTEXT-AWARE mappings based on connected process.
        Returns (Factor, Score=1.0, RuleName) if found, None otherwise.
        """
        label_lower = resource_label.lower()
        process_lower = process_context.lower() if process_context else ""
        
        # STEP 1: Check CONTEXT-AWARE mappings first (more specific)
        for keyword, contexts in CONTEXT_AWARE_MAPPINGS.items():
            if keyword in label_lower:
                logger.info(f"🎯 Context-aware rule triggered for '{resource_label}' (keyword: '{keyword}', process: '{process_context}')")
                
                # Find matching context
                selected_config = None
                selected_rule = None
                
                for ctx in contexts:
                    ctx_keywords = ctx.get("process_keywords", [])
                    
                    # Empty keywords = default fallback
                    if not ctx_keywords:
                        if selected_config is None:  # Only use default if no other match
                            selected_config = ctx.get("factor_config")
                            selected_rule = ctx.get("rule_name", "Context Default")
                        continue
                    
                    # Check if any process keyword matches
                    if any(pk in process_lower for pk in ctx_keywords):
                        selected_config = ctx.get("factor_config")
                        selected_rule = ctx.get("rule_name", "Context Match")
                        logger.info(f"   📍 Process context matched: {ctx_keywords}")
                        break
                
                if selected_config:
                    # Apply the selected config (same logic as PRIORITY_MAPPINGS)
                    result = self._apply_factor_config(resource_label, selected_config, selected_rule)
                    if result:
                        return result
        
        # STEP 2: Check regular PRIORITY_MAPPINGS (no context needed)
        for keyword, config in PRIORITY_MAPPINGS.items():
            if keyword in label_lower:
                logger.info(f"🎯 Priority rule triggered for '{resource_label}' (keyword: '{keyword}')")
                rule_name = f"Priority Rule [{keyword}]"
                result = self._apply_factor_config(resource_label, config, rule_name)
                if result:
                    return result
        
        return None

    def _find_best_factor(self, resource_label: str, resource_unit: str, process_context: str = "") -> Optional[Tuple[EmissionFactor, float, str]]:
        """
        Trouve le meilleur Facteur d'Emission pour une ressource donnée.
        Strategy:
        1. Check CONTEXT_AWARE_MAPPINGS first (needs process context)
        2. Check PRIORITY_MAPPINGS (hardcoded rules for critical resources)
        3. Fall back to semantic search if no priority rule matches
        Retourne (Factor, Score, RuleName).
        """
        # 0. CHECK PRIORITY MAPPINGS FIRST (includes context-aware)
        priority_match = self._find_priority_match(resource_label, resource_unit, process_context)
        if priority_match:
            return priority_match
        
        # 1. Determine Resource Group
        res_group = self._get_unit_group(resource_unit)
        
        # Adaptive Threshold
        # Monetary matches need stricter threshold to avoid bad matches (Eau -> Urée)
        current_threshold = SIMILARITY_THRESHOLD
        if res_group == "CURRENCY":
            current_threshold = MONETARY_THRESHOLD
            logger.info(f"Using monetary threshold ({current_threshold}) for CURRENCY item: {resource_label}")
        
        # 1. Embed Query
        try:
            embeddings = self.embedding_model.get_embeddings([resource_label])
            query_vector = embeddings[0].values
        except Exception as e:
            logger.error(f"Embedding failed for '{resource_label}': {e}")
            return None

        # 2. Filter Candidates (Pre-Filter)
        # Instead of global top-k, we filter relevant factors FIRST.
        # EXCEPTION: If resource is CURRENCY (Monetary), we allow matching against Any/Physical factors
        # because we often only have the price but want to link to the physical concept (Auditor will handle conversion).
        if res_group != "OTHER" and res_group != "CURRENCY":
            # Mask of factors in the same group
            mask = (self.factor_groups == res_group)
            
            # If no candidates in this group (unlikely for broad groups like MASS), fallback to all?
            # Or strict reject? Let's check count.
            if np.sum(mask) == 0:
                logger.warning(f"No factors found in group {res_group}. Falling back to global search.")
                candidate_indices = np.arange(len(self.factors))
            else:
                candidate_indices = np.where(mask)[0]
        else:
            # Fallback: Search everything (includes CURRENCY case)
            candidate_indices = np.arange(len(self.factors))

        # 3. Compute Scores for Candidates Only
        # Subset embeddings
        relevant_embeddings = self.embeddings[candidate_indices]
        
        norm_query = np.linalg.norm(query_vector)
        norm_db = np.linalg.norm(relevant_embeddings, axis=1)
        
        # Dot product
        scores = np.dot(relevant_embeddings, query_vector) / (norm_db * norm_query)
        
        # 4. Sort Top-K within Candidates
        # Get top 10 indices relative to the SUBSET
        top_k_local = np.argsort(scores)[::-1][:10]
        
        for local_idx in top_k_local:
            score = scores[local_idx]
            global_idx = candidate_indices[local_idx] # Map back to global ID
            candidate_factor = self.factors[global_idx]
            
            # FILTER 1: Threshold
            # Lowered to 0.60 based on empirical testing (Electricity ~0.63)
            # Currency usually handled by relaxed 0.50 below, but if group filter skipped, we want to catch it.
            if score < current_threshold:
                # Sorted, so done
                logger.warning(f"Rejecting '{resource_label}' - Top score {score:.3f} < {current_threshold}. Best Candidate: {candidate_factor.name} ({candidate_factor.category_path})")
                return None
            
            rule_name = "Semantic Search (High)" if score > 0.85 else "Semantic Search (Medium)"
            if res_group == "CURRENCY":
                rule_name += " [Monetary]"

            logger.info(f"✅ MATCH: '{resource_label}' ({resource_unit}) mapped to '{candidate_factor.name}' (Score: {score:.3f}, Rule: {rule_name})")
            return (candidate_factor, float(score), rule_name)
            
        return None

    def map_resources(self, state: AgentState) -> AgentState:
        """
        Main entry point: Updates graph with mappings.
        """
        # 1. Recover Graph
        if not state.get("graph_snapshot"):
            logger.warning("No graph snapshot in state. Skipping mapping.")
            return state
        
        graph_wrapper = CarbonGraph()
        graph_wrapper._graph = state["graph_snapshot"]
        
        # 2. Find Orphan Resources (Unmapped)
        unmapped_resources = graph_wrapper.find_unmapped_resources() # Needs Graph implementation of this
        logger.info(f"Found {len(unmapped_resources)} unmapped resources.")
        
        for res_node in unmapped_resources:
            # Identify Unit (must be in flow OR node properties? Usually Flows imply unit, but ResourceNode conceptually represents the stuff).
            # But the unit is strictly on the Edge in the architecture.
            # However, for matching, we need the unit of the "stuff".
            # The architecture says "ResourceNode: Un objet physique (ex: 'Électricité')."
            # And FlowEdge has the quantity/unit.
            # Ideally the ResourceNode should know its "reference unit" or we assume the incoming flow defines it?
            # Problem: A ResourceNode matches 1 EF. 
            # If we have 2 flows with different units to the same ResourceNode, it's ambiguous.
            # Solution: We check incoming flows to discover the unit.
            
            # Find incoming flows (or assume property from Modeler creation if stored)
            # Modeler didn't verify consistency, but usually stored quantities/units in context?
            # Let's peek at Graph edges for this node.
            
            # Fallback: Assume the Modeler put useful descriptors in label or we look at edges.
            # Current Modeler doesn't store 'unit' in ResourceNode properties explicitly, only on Edges.
            # Let's get the first incoming flow unit.
            # Or pass it via properties in Modeler? 
            # In `modeler.py`: `graph_wrapper.add_flow(res_node, target_node, quantity, unit)`
            # We can retrieve in-edges.
            
            incoming_edges = graph_wrapper._graph.in_edges(res_node.id, data=True)
            # Wait, ResourceNodes are sources of flows (Resource -> Process).
            # So we check OUTGOING edges?
            # Architecture: "FLOWS_TO: Resource -> Process". Yes.
            
            outgoing_edges = list(graph_wrapper._graph.out_edges(res_node.id, data=True))
            candidate_units = set()
            process_context = ""  # Context from connected ProcessNode
            
            for u, v, data in outgoing_edges:
                if 'unit' in data:
                    candidate_units.add(data['unit'])
                
                # Extract process context from connected ProcessNode
                if not process_context:
                    target_node_data = graph_wrapper._graph.nodes.get(v, {})
                    if target_node_data.get("type") == "ProcessNode":
                        target_node = target_node_data.get("data")
                        if target_node and hasattr(target_node, "label"):
                            process_context = target_node.label
                            logger.debug(f"Resource '{res_node.label}' connected to process: '{process_context}'")
            
            if not candidate_units:
                logger.warning(f"Resource {res_node.label} has no flows with units. Skipping.")
                continue
                
            # Take the first unit found (Assume consistency for POC)
            res_unit = list(candidate_units)[0]
            
            # 3. Find Best Factor (with process context for context-aware mapping)
            match_result = self._find_best_factor(res_node.label, res_unit, process_context)
            
            if match_result:
                factor, score, rule = match_result
                
                # 4. Add EF Node
                # Deterministic ID based on ADEME ID
                ef_node_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"ademe.{factor.id}")
                
                ef_node = EmissionFactorNode(
                    id=ef_node_id,
                    label=factor.name,
                    ademe_id=factor.id,
                    factor_value=factor.factor_value,
                    properties={
                        "unit": factor.unit,
                        "category": factor.category_path,
                        "uncertainty": factor.uncertainty
                    }
                )
                graph_wrapper.add_node(ef_node)
                
                # 5. Connect (MappedEdge)
                # Resource -> MappedEdge -> EF (Wait, Schema says Resource -> EmissionFactorNode)
                # Yes, standard directed edge MappedEdge.
                
                # Handle Sparsity (Uncertainty Fallback)
                final_uncertainty = factor.uncertainty
                if final_uncertainty == 0.0:
                    final_uncertainty = 0.3 # Default fallback
                    
                mapped_edge = MappedEdge(
                    source=res_node.id, 
                    target=ef_node_id,
                    confidence_score=score,
                    matching_rule=rule,
                )
                
                # Use networkx add_edge directly with extra props
                logger.info(f"Linking {res_node.label} -> {ef_node.label}")
                graph_wrapper._graph.add_edge(
                    res_node.id, 
                    ef_node_id, 
                    **mapped_edge.model_dump(),
                    type="MappedEdge",
                    fallback_uncertainty=final_uncertainty
                )

            else:
                logger.warning(f"⚠️ Unmapped Resource: '{res_node.label}' ({res_unit}). No compatible factor found > {SIMILARITY_THRESHOLD}.")

        state["graph_snapshot"] = graph_wrapper._graph
        return state

if __name__ == "__main__":
    print("MapperAgent file ready.")
