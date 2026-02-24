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
from src.core.graph_manager import GraphManager
from src.core.progress import get_progress_manager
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
    
    # AGRICULTURAL INPUTS - Critical fixes for incorrect mappings
    "terreau": {
        "factor_pattern": r"Substrat.*culture|Tourbe|Terreau",
        "unit_filter": "kgCO2e/tonne",
        "prefer_recent": True,
        "fallback_value": 100.0,  # Conservative estimate if not in ADEME
    },
    "substrat": {
        "factor_pattern": r"Substrat.*culture|Substrat horticole",
        "unit_filter": "kgCO2e/tonne",
        "prefer_recent": True,
    },
    "tourbe": {
        "factor_pattern": r"Tourbe|Substrat.*tourbe",
        "unit_filter": "kgCO2e/tonne",
        "prefer_recent": True,
    },
    "semence": {
        "factor_pattern": r"Semences|Graines",
        "unit_filter": "kgCO2e/kg",
        "prefer_recent": True,
    },
    "graine": {
        "factor_pattern": r"Semences|Graines",
        "unit_filter": "kgCO2e/kg",
        "prefer_recent": True,
    },
    "engrais npk": {
        "factor_pattern": r"Engrais ternaire",
        "unit_filter": "tonne",
        "prefer_recent": True,
        "prefer_value": 850, # Average NPK emission factor
    },
    "npk": {
        "factor_pattern": r"Engrais ternaire",
        "unit_filter": "tonne",
        "prefer_recent": True,
    },
    "ammonitrate": {
        "factor_pattern": r"Ammonitrate|Engrais azoté",
        "unit_filter": "tonne",
        "prefer_recent": True,
    },
    "engrais": {
        "factor_pattern": r"Engrais azoté|Engrais minéraux|Engrais ternaire",
        "unit_filter": "tonne",  # Removed 'kg' requirement since ADEME uses 'tonne de N/P/K'
        "prefer_recent": True,
        "exclude_patterns": ["épandage", "epandage", "organique"],
    },
    
    # INDUSTRIAL INPUTS - Critical fix for "huile hydraulique" → "huile d'avocat" bug
    "huile hydraulique": {
        "factor_pattern": r"Huiles.*lubrifiants|Huile minérale|Lubrifiant",
        "unit_filter": "kgCO2e/kg",
        "prefer_recent": True,
        "exclude_patterns": ["avocat", "olive", "alimentaire", "végétal", "colza"],
    },
    "lubrifiant": {
        "factor_pattern": r"Huiles.*lubrifiants|Lubrifiant",
        "unit_filter": "kgCO2e/kg",
        "prefer_recent": True,
    },
    "huile moteur": {
        "factor_pattern": r"Huiles.*lubrifiants|Huile moteur",
        "unit_filter": "kgCO2e/kg",
        "prefer_recent": True,
    },
    
    # REFRIGERANTS
    "fluide frigorigène": {
        "factor_pattern": r"R-.*|HFC-.*|Fluide frigorigène",
        "unit_filter": "kgCO2e/kg",
        "prefer_recent": True,
    },
    "r134a": {
        "factor_pattern": r"R-134a|HFC-134a",
        "unit_filter": "kgCO2e/kg",
        "prefer_recent": True,
    },
    
    # PACKAGING
    "emballage plastique": {
        "factor_pattern": r"Plastique.*emballage|Film plastique|Polypropylène|PET",
        "unit_filter": "kgCO2e/kg",
        "prefer_recent": True,
    },
    "palette": {
        "factor_pattern": r"Palette.*bois|Bois.*palette",
        "unit_filter": "kgCO2e/unité",
        "prefer_recent": True,
    },
    "film plastique": {
        "factor_pattern": r"Film plastique|Film.*étirable|Polyéthylène",
        "unit_filter": "kgCO2e/kg",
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

# =============================================================================
# DOMAIN-AWARE CLASSIFICATION: Maps process/resource contexts to factor domains.
# Used to filter ADEME factors BEFORE semantic search (reduces false positives).
# =============================================================================
DOMAIN_KEYWORDS: Dict[str, Dict[str, List[str]]] = {
    "AGRICULTURAL": {
        "resource_keywords": ["terreau", "substrat", "tourbe", "semence", "engrais", "culture", "récolte", "plante", "végétal"],
        "process_keywords": ["culture", "amont", "champ", "serre", "récolte", "agricole", "tracteur", "plantation"],
        "prefer_categories": ["Agribalyse", "Agriculture", "Intrants agricoles"],
        "exclude_factor_keywords": [],  # No exclusions for agricultural
    },
    "INDUSTRIAL": {
        "resource_keywords": ["hydraulique", "lubrifiant", "moteur", "machine", "mécanique", "huile industrielle"],
        "process_keywords": ["maintenance", "usine", "atelier", "machine", "équipement", "industriel"],
        "prefer_categories": ["Industrie", "Pétrochimie", "Lubrifiants"],
        "exclude_factor_keywords": ["avocat", "olive", "alimentaire", "comestible", "cuisine", "colza", "tournesol"],
    },
    "FOOD": {
        "resource_keywords": ["alimentaire", "comestible", "cuisine", "huile olive", "huile colza", "ingrédient"],
        "process_keywords": ["restauration", "cantine", "cuisine", "alimentation"],
        "prefer_categories": ["Alimentation", "Agroalimentaire"],
        "exclude_factor_keywords": ["industriel", "lubrifiant", "hydraulique"],
    },
    "PACKAGING": {
        "resource_keywords": ["emballage", "carton", "plastique", "film", "palette", "caisse"],
        "process_keywords": ["conditionnement", "packaging", "expedition", "logistique"],
        "prefer_categories": ["Emballages", "Plastiques"],
        "exclude_factor_keywords": [],
    },
}


def classify_resource_domain(resource_name: str, process_context: str) -> str:
    """
    Classify a resource into a domain based on its name and connected process context.
    
    Returns: "AGRICULTURAL", "INDUSTRIAL", "FOOD", "PACKAGING", or "GENERAL".
    
    This enables domain-specific factor filtering to avoid semantic mismatches
    like "huile hydraulique" -> "huile d'avocat".
    """
    resource_lower = resource_name.lower()
    process_lower = process_context.lower() if process_context else ""
    
    for domain, config in DOMAIN_KEYWORDS.items():
        # Check resource keywords
        resource_match = any(kw in resource_lower for kw in config["resource_keywords"])
        # Check process keywords  
        process_match = any(kw in process_lower for kw in config["process_keywords"])
        
        if resource_match or process_match:
            logger.debug(f"Domain classification: '{resource_name}' in '{process_context}' -> {domain}")
            return domain
    
    return "GENERAL"


def filter_factors_by_domain(
    factors: List[EmissionFactor], 
    target_domain: str,
    resource_name: str
) -> List[EmissionFactor]:
    """
    Filter emission factors by domain compatibility.
    
    For non-GENERAL domains:
    - Exclude factors containing keywords from incompatible domains
    - Boost factors matching preferred categories (via ordering, not filtering)
    
    This prevents mapping "huile hydraulique" (INDUSTRIAL) to "huile d'avocat" (FOOD).
    """
    if target_domain == "GENERAL":
        return factors  # No filtering for general domain
    
    domain_config = DOMAIN_KEYWORDS.get(target_domain, {})
    exclude_keywords = domain_config.get("exclude_factor_keywords", [])
    
    if not exclude_keywords:
        return factors  # No exclusions defined for this domain
    
    filtered = []
    excluded_count = 0
    
    for factor in factors:
        factor_name_lower = factor.name.lower()
        
        # Check if factor should be excluded
        should_exclude = any(kw in factor_name_lower for kw in exclude_keywords)
        
        if should_exclude:
            excluded_count += 1
            logger.debug(f"Domain filter excluded: '{factor.name}' for resource '{resource_name}' (domain: {target_domain})")
        else:
            filtered.append(factor)
    
    if excluded_count > 0:
        logger.info(f"Domain filter ({target_domain}): Excluded {excluded_count} factors for '{resource_name}'")
    
    return filtered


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

        # 3. Init Gemini Flash for LLM re-ranking (validates top candidates scientifically)
        try:
            from vertexai.generative_models import GenerativeModel
            self.llm = GenerativeModel("gemini-2.5-flash")
            logger.info("LLM reranker initialized (gemini-2.5-flash).")
        except Exception as exc:
            logger.warning("LLM reranker unavailable: %s. Semantic search only.", exc)
            self.llm = None  # Graceful degradation; reranker will be skipped if None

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


    def _build_enriched_query(
        self,
        resource_label: str,
        resource_unit: str,
        process_context: str,
    ) -> str:
        """
        Build a context-enriched embedding query string.

        Instead of embedding the bare resource label (e.g. ``"Barquette plastique"``),
        we embed a richer description incorporating the connected process, unit, and
        sector. This shifts the embedding vector towards the correct domain (food
        packaging) and away from semantically adjacent but domain-wrong concepts
        (e.g. plastic furniture).

        This is the scalable alternative to hardcoded exclusion rules: the LLM
        embedding model naturally discriminates when given sufficient context.

        Args:
            resource_label: Raw resource label (e.g. "Barquette plastique").
            resource_unit: Physical unit (e.g. "kg").
            process_context: Label of the connected ProcessNode (e.g. "Conditionnement & Emballage").

        Returns:
            A context-enriched string ready to be embedded.
        """
        parts = [resource_label]
        if process_context:
            parts.append(f"utilisé dans le processus '{process_context}'")
        if resource_unit and resource_unit.lower() not in ("eur", "euro", "euros", "€"):
            parts.append(f"unité physique : {resource_unit}")
        parts.append("facteur d'émission ADEME Base Carbone France")
        enriched = " — ".join(parts)
        logger.debug("Enriched query for '%s': %s", resource_label, enriched)
        return enriched

    def _rerank_candidates_with_llm(
        self,
        resource_label: str,
        process_context: str,
        resource_unit: str,
        candidates: List[Tuple["EmissionFactor", float]],
    ) -> Optional[int]:
        """
        Use Gemini Flash to validate and re-rank the top semantic candidates.

        This lightweight LLM call (< 150 tokens) resolves residual domain ambiguity
        that the enriched embedding query alone cannot eliminate. It acts as a fast
        scientific sanity-check: given the physical context, does this ADEME factor
        actually make sense?

        Args:
            resource_label: The resource being mapped.
            process_context: Connected process label.
            resource_unit: Physical unit.
            candidates: List of (EmissionFactor, score) tuples, ordered by similarity.

        Returns:
            The index of the best candidate (0-based), or None if all should be rejected.
        """
        if not candidates:
            return None

        # Graceful degradation: if LLM is not available, use top semantic result
        if self.llm is None:
            logger.debug("LLM reranker skipped (not available). Using top vector result.")
            return 0

        # Format candidates for the prompt
        candidates_text = "\n".join(
            f"  [{i}] {f.name} ({f.unit}) — catégorie: {f.category_path or 'N/A'}, valeur: {f.factor_value} kgCO2e"
            for i, (f, _) in enumerate(candidates)
        )

        prompt = (
            f"Tu es un expert Bilan Carbone® (méthodologie ABC v8, Base Carbone ADEME).\n\n"
            f"Ressource physique à cartographier : '{resource_label}'\n"
            f"Processus industriel connecté : '{process_context or 'inconnu'}'\n"
            f"Unité physique du flux : '{resource_unit}'\n\n"
            f"Candidats ADEME par similarité sémantique :\n{candidates_text}\n\n"
            f"Détermine le facteur d'émission le plus SCIENTIFIQUEMENT approprié.\n"
            f"Réponds UNIQUEMENT avec le numéro entre crochets (ex: 0, 1, 2) "
            f"ou le mot REJECT si aucun candidat n'est approprié.\n"
            f"Ne fournis aucune explication."
        )
        try:
            response = self.llm.generate_content(prompt)
            answer = response.text.strip().upper()
            if answer == "REJECT":
                logger.info(
                    "🔴 LLM reranker REJECTED all candidates for '%s' (process: '%s')",
                    resource_label, process_context,
                )
                return None
            # Parse integer response
            idx = int(answer)
            if 0 <= idx < len(candidates):
                logger.info(
                    "🎯 LLM reranker selected candidate [%d] '%s' for '%s' (process: '%s')",
                    idx, candidates[idx][0].name, resource_label, process_context,
                )
                return idx
            logger.warning("LLM reranker returned out-of-range index %d. Falling back to [0].", idx)
            return 0
        except Exception as exc:
            logger.warning(
                "LLM reranker failed for '%s': %s. Using top semantic result.",
                resource_label, exc,
            )
            return 0  # Graceful degradation: use top vector result

    def _apply_factor_config(self, resource_label: str, config: Dict[str, Any], rule_name: str) -> Optional[Tuple["EmissionFactor", float, str]]:
        """
        Apply a factor configuration to find matching emission factors.
        Shared logic for both PRIORITY_MAPPINGS and CONTEXT_AWARE_MAPPINGS.
        
        Supports:
        - factor_pattern: regex to match factor names
        - unit_filter: required unit substring
        - exclude_patterns: list of keywords to exclude (e.g., avoid food oils for industrial)
        - prefer_recent: select most recent year
        - prefer_value: prefer factor closest to this value
        """
        pattern = config.get("factor_pattern", "")
        unit_filter = config.get("unit_filter", "")
        exclude_patterns = config.get("exclude_patterns", [])
        prefer_recent = config.get("prefer_recent", False)
        prefer_value = config.get("prefer_value", None)
        
        # Find matching factors
        candidates = []
        for factor in self.factors:
            # Must match the pattern
            if not re.search(pattern, factor.name, re.IGNORECASE):
                continue
            
            # Must match unit filter if specified
            if unit_filter and unit_filter.lower() not in factor.unit.lower():
                continue
            
            # Must NOT match any exclude patterns (critical for domain-specific matching)
            excluded = False
            for exclude in exclude_patterns:
                if exclude.lower() in factor.name.lower():
                    logger.debug(f"   Excluding factor '{factor.name}' due to pattern '{exclude}'")
                    excluded = True
                    break
            if excluded:
                continue
                
            candidates.append(factor)
        
        if not candidates:
            # Bug fix: do NOT create synthetic factors with fake ADEME UUIDs.
            # A synthetic ID like 'synthetic_terreau' would mask a true data gap and
            # mislead auditors. Instead, return None so the caller can flag the resource
            # as MISSING and surface it in the Gap Report.
            fallback_value = config.get("fallback_value")
            if fallback_value is not None:
                logger.warning(
                    "⚠️ MISSING GAP: Rule '%s' found no ADEME factor for '%s'. "
                    "The emission_factor_id will be left BLANK. "
                    "This resource will appear in the Gap Report.",
                    rule_name, resource_label,
                )
            else:
                logger.warning("Config '%s' found no candidates for '%s'.", rule_name, resource_label)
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
        Uses WORD BOUNDARY matching to avoid false positives (e.g., 'terreau' != 'eau').
        Returns (Factor, Score=1.0, RuleName) if found, None otherwise.
        """
        label_lower = resource_label.lower()
        process_lower = process_context.lower() if process_context else ""
        
        def keyword_matches(keyword: str, text: str) -> bool:
            """Check if keyword matches as a whole word or multi-word phrase."""
            # Use word boundary regex to avoid substring false positives
            # e.g., "eau" should not match "terreau"
            pattern = r'\b' + re.escape(keyword) + r'\b'
            return bool(re.search(pattern, text))
        
        # STEP 1: Check CONTEXT-AWARE mappings first (more specific)
        for keyword, contexts in CONTEXT_AWARE_MAPPINGS.items():
            if keyword_matches(keyword, label_lower):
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
            if keyword_matches(keyword, label_lower):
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
        3. Fall back to semantic search with DOMAIN FILTERING if no priority rule matches
        Retourne (Factor, Score, RuleName).
        """
        # 0. CHECK PRIORITY MAPPINGS FIRST (includes context-aware)
        priority_match = self._find_priority_match(resource_label, resource_unit, process_context)
        if priority_match:
            return priority_match
        
        # 1. Determine Resource Group
        res_group = self._get_unit_group(resource_unit)
        
        # 1b. NEW: Classify resource domain for filtering
        resource_domain = classify_resource_domain(resource_label, process_context)
        if resource_domain != "GENERAL":
            logger.info(f"🔍 Domain classification: '{resource_label}' in '{process_context}' -> {resource_domain}")
        
        # Adaptive Threshold
        # Monetary matches need stricter threshold to avoid bad matches (Eau -> Urée)
        current_threshold = SIMILARITY_THRESHOLD
        if res_group == "CURRENCY":
            current_threshold = MONETARY_THRESHOLD
            logger.info(f"Using monetary threshold ({current_threshold}) for CURRENCY item: {resource_label}")
        
        # 2. Embed Query — use CONTEXT-ENRICHED query string instead of bare label.
        # Incorporating process context, unit, and sector shifts the embedding vector
        # towards the correct domain (e.g. food packaging vs furniture) without any
        # hardcoded exclusion rules.
        enriched_query = self._build_enriched_query(resource_label, resource_unit, process_context)
        try:
            embeddings = self.embedding_model.get_embeddings([enriched_query])
            query_vector = embeddings[0].values
        except Exception as e:
            logger.error(f"Embedding failed for '{resource_label}' (enriched query): {e}")
            return None

        # 3. Filter Candidates (Pre-Filter by Unit Group)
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

        # 4. Compute Scores for Candidates Only
        # Subset embeddings
        relevant_embeddings = self.embeddings[candidate_indices]
        
        norm_query = np.linalg.norm(query_vector)
        norm_db = np.linalg.norm(relevant_embeddings, axis=1)
        
        # Dot product
        scores = np.dot(relevant_embeddings, query_vector) / (norm_db * norm_query)
        
        # 5. Sort Top-K within Candidates
        # Take top 20 for domain filtering, but only top 3 for LLM reranking
        top_k_local = np.argsort(scores)[::-1][:20]

        # 6. Apply domain filtering to top candidates
        top_candidates = [(candidate_indices[local_idx], scores[local_idx]) for local_idx in top_k_local]
        top_factors = [self.factors[global_idx] for global_idx, _ in top_candidates]
        filtered_factors = filter_factors_by_domain(top_factors, resource_domain, resource_label)

        # 7. Threshold check on best candidate (after domain filter)
        best_score_after_filter = None
        for candidate_factor in filtered_factors:
            original_idx = top_factors.index(candidate_factor)
            score = top_candidates[original_idx][1]
            if score < current_threshold:
                logger.warning(
                    f"Rejecting '{resource_label}' — Top score {score:.3f} < {current_threshold}. "
                    f"Best: {candidate_factor.name}"
                )
                return None
            best_score_after_filter = score
            break

        if not filtered_factors or best_score_after_filter is None:
            return None

        # 8. LLM Re-ranker: for domain-ambiguous resources (not already handled by
        # PRIORITY_MAPPINGS), use Gemini Flash to validate the top-3 candidates.
        # This resolves residual semantic confusion that enriched embeddings alone
        # cannot eliminate (e.g. multiple valid food-packaging candidates).
        resource_domain = classify_resource_domain(resource_label, process_context)
        should_rerank = resource_domain not in ("GENERAL",) or len(filtered_factors) > 1

        top3_for_rerank = []
        for candidate_factor in filtered_factors[:3]:
            original_idx = top_factors.index(candidate_factor)
            score = top_candidates[original_idx][1]
            top3_for_rerank.append((candidate_factor, float(score)))

        if should_rerank and len(top3_for_rerank) > 1:
            chosen_idx = self._rerank_candidates_with_llm(
                resource_label, process_context, resource_unit, top3_for_rerank
            )
            if chosen_idx is None:
                logger.warning(
                    f"LLM reranker rejected all candidates for '{resource_label}'. Leaving unmapped."
                )
                return None
            best_factor, best_score = top3_for_rerank[chosen_idx]
        else:
            best_factor, best_score = top3_for_rerank[0]

        rule_name = "Semantic Search (High)" if best_score > 0.85 else "Semantic Search (Medium)"
        if res_group == "CURRENCY":
            rule_name = f"Monetary Fallback: {best_factor.category_path or 'General'}"
        elif resource_domain != "GENERAL":
            rule_name += f" [Domain: {resource_domain}]"
        
        if res_group != "CURRENCY" and should_rerank and len(top3_for_rerank) > 1:
            rule_name += " [LLM Reranked]"

        logger.info(
            f"✅ MATCH: '{resource_label}' ({resource_unit}) → '{best_factor.name}' "
            f"(Score: {best_score:.3f}, Rule: {rule_name})"
        )
        return (best_factor, best_score, rule_name)


    def map_resources(self, state: AgentState) -> dict:
        """
        Main entry point: Updates graph with emission factor mappings.
        Uses GraphManager singleton for graph access.
        """
        # 1. Recover Graph via GraphManager
        graph_id = state.get("graph_id")
        if not graph_id:
            logger.warning("No graph_id in state. Skipping mapping.")
            return {}
        
        tenant_id = state.get("tenant_id", "default")
        client_id = state.get("client_id", "default")
        gm = GraphManager.get_instance()
        if not gm.has_graph_for_tenant(tenant_id, client_id, graph_id):
            logger.warning(f"Graph {graph_id} not found for tenant {tenant_id}/{client_id}. Skipping mapping.")
            return {}
        
        graph_wrapper = gm.get_graph_for_tenant(tenant_id, client_id, graph_id)
        
        # 2. Find Orphan Resources (Unmapped)
        unmapped_resources = graph_wrapper.find_unmapped_resources() # Needs Graph implementation of this
        logger.info(f"Found {len(unmapped_resources)} unmapped resources.")
        
        pm = get_progress_manager()
        total_resources = len(unmapped_resources)
        matched_count = 0
        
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
            pm.progress(unmapped_resources.index(res_node) + 1, total_resources, f"Finding carbon data for {res_node.label[:25]}...")
            match_result = self._find_best_factor(res_node.label, res_unit, process_context)
            
            if match_result:
                factor, score, rule = match_result
                
                # 4. Add EF Node
                # Deterministic ID based on ADEME ID
                ef_node_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"ademe.{factor.id}")
                
                ef_node = EmissionFactorNode(
                    id=ef_node_id,
                    label=f"{factor.name} ({factor.factor_value} {factor.unit})",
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
                res_group = self._get_unit_group(res_unit)
                final_uncertainty = factor.uncertainty
                if res_group == "CURRENCY":
                    final_uncertainty = max(0.4, final_uncertainty)  # Force high uncertainty for monetary estimates
                elif final_uncertainty == 0.0:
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
                
                matched_count += 1
                # Friendly message about what was matched
                pm.think(f"Matched '{res_node.label}' with official French carbon data")

            else:
                # No ADEME factor found — flag this resource node as MISSING in the graph.
                # Bug fix: explicitly mark the node so the PDF Data Quality section shows
                # 'MISSING' instead of 'UNKNOWN', and the Gap Report surfaces it correctly.
                logger.warning(
                    f"⚠️ MISSING GAP: '{res_node.label}' ({res_unit}) — "
                    f"No compatible ADEME factor found (threshold: {SIMILARITY_THRESHOLD}). "
                    f"Resource node will be flagged as MISSING in the Knowledge Graph."
                )
                try:
                    node_in_graph = graph_wrapper._graph.nodes.get(res_node.id)
                    if node_in_graph and node_in_graph.get("data"):
                        node_data = node_in_graph["data"]
                        if hasattr(node_data, "properties") and isinstance(node_data.properties, dict):
                            node_data.properties["data_quality"] = "MISSING"
                            node_data.properties["quality"] = "MISSING"
                            node_data.properties["mapping_gap"] = True
                except Exception as flag_exc:
                    logger.warning("Could not update MISSING flag on node '%s': %s", res_node.label, flag_exc)

        # Return state update (graph stays in GraphManager)
        return {
            "active_node_ids": [str(n) for n in graph_wrapper._graph.nodes()]
        }

if __name__ == "__main__":
    print("MapperAgent file ready.")
