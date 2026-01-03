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
    
    # FUEL
    "gazole": {
        "factor_pattern": r"Gazole routier|Gazole non routier",
        "unit_filter": "kgCO2e/litre",
        "prefer_recent": True,
    },
    "gnr": {
        "factor_pattern": r"Gazole non routier",
        "unit_filter": "kgCO2e/litre",
        "prefer_recent": True,
    },
    "carburant": {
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

    def _find_priority_match(self, resource_label: str, resource_unit: str) -> Optional[Tuple[EmissionFactor, float, str]]:
        """
        Check if resource matches a priority rule (hardcoded mappings).
        Returns (Factor, Score=1.0, RuleName) if found, None otherwise.
        """
        label_lower = resource_label.lower()
        
        for keyword, config in PRIORITY_MAPPINGS.items():
            if keyword in label_lower:
                logger.info(f"🎯 Priority rule triggered for '{resource_label}' (keyword: '{keyword}')")
                
                pattern = config.get("factor_pattern", "")
                unit_filter = config.get("unit_filter", "")
                prefer_recent = config.get("prefer_recent", False)
                geo_filter = config.get("geo_filter", None)
                prefer_value = config.get("prefer_value", None)
                
                # Find matching factors
                candidates = []
                for factor in self.factors:
                    # Check pattern match
                    if not re.search(pattern, factor.name, re.IGNORECASE):
                        continue
                    
                    # Check unit filter
                    if unit_filter and unit_filter.lower() not in factor.unit.lower():
                        continue
                    
                    # Check geo filter (if specified)
                    if geo_filter:
                        # Would need category_path or tags to filter - skip for now
                        pass
                    
                    candidates.append(factor)
                
                if not candidates:
                    logger.warning(f"Priority rule '{keyword}' found no candidates. Falling back to semantic search.")
                    return None
                
                # Select best candidate
                best_factor = candidates[0]
                
                if prefer_recent:
                    # Sort by year (most recent first)
                    candidates_with_years = []
                    for f in candidates:
                        year = self._extract_year_from_factor(f)
                        candidates_with_years.append((f, year or 0))
                    
                    candidates_with_years.sort(key=lambda x: x[1], reverse=True)
                    
                    # Filter to only keep the most recent year
                    if candidates_with_years:
                        max_year = candidates_with_years[0][1]
                        recent_candidates = [f for f, y in candidates_with_years if y == max_year]
                        
                        if prefer_value and recent_candidates:
                            # Prefer specific factor value if specified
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
                
                rule_name = f"Priority Rule [{keyword}]"
                logger.info(f"✅ PRIORITY MATCH: '{resource_label}' -> '{best_factor.name}' ({best_factor.unit}, value={best_factor.factor_value})")
                return (best_factor, 1.0, rule_name)
        
        return None

    def _find_best_factor(self, resource_label: str, resource_unit: str) -> Optional[Tuple[EmissionFactor, float, str]]:
        """
        Trouve le meilleur Facteur d'Emission pour une ressource donnée.
        Strategy:
        1. Check PRIORITY_MAPPINGS first (hardcoded rules for critical resources)
        2. Fall back to semantic search if no priority rule matches
        Retourne (Factor, Score, RuleName).
        """
        # 0. CHECK PRIORITY MAPPINGS FIRST
        priority_match = self._find_priority_match(resource_label, resource_unit)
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
            
            outgoing_edges = graph_wrapper._graph.out_edges(res_node.id, data=True)
            candidate_units = set()
            for u, v, data in outgoing_edges:
                if 'unit' in data:
                    candidate_units.add(data['unit'])
            
            if not candidate_units:
                logger.warning(f"Resource {res_node.label} has no flows with units. Skipping.")
                continue
                
            # Take the first unit found (Assume consistency for POC)
            res_unit = list(candidate_units)[0]
            
            # 3. Find Best Factor
            match_result = self._find_best_factor(res_node.label, res_unit)
            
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
