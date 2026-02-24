"""
Gap Detector Agent - Version 2.0 (Smart Context-Aware)

Principe: L'IA fait 95% du travail. L'utilisateur ne fait que valider.
"""

import logging
import uuid
from dataclasses import dataclass, field
from typing import List, Literal, Optional, Dict, Any, Set, Tuple
from datetime import datetime

from src.core.state import AgentState
from src.core.graph import CarbonGraph
from src.core.graph_manager import GraphManager
from src.domain.graph_schema import ProcessNode, ResourceNode, FlowEdge, FunctionalUnitNode
logger = logging.getLogger(__name__)

# =============================================================================
# SECTOR BENCHMARKS (ADEME / Agribalyse based)
# =============================================================================

@dataclass
class EnergyBenchmark:
    """Benchmark de consommation énergétique par process."""
    process_key: str
    energy_type: str  # electricity, gas, fuel
    unit: str  # kWh/m², kWh/t, L/ha
    reference_unit: str  # m², t, ha
    min_value: float
    max_value: float
    typical_value: float
    source: str
    year: int = 2023

# Benchmarks réels issus de l'ADEME et guides sectoriels
AGRICULTURE_BENCHMARKS = {
    "FORCAGE": {
        "electricity": EnergyBenchmark(
            process_key="FORCAGE",
            energy_type="electricity",
            unit="kWh/m²/an",
            reference_unit="m²",
            min_value=80,
            max_value=150,
            typical_value=110,
            source="ADEME - Guide Maraîchage sous serre 2023",
            year=2023
        ),
        "gas": EnergyBenchmark(
            process_key="FORCAGE",
            energy_type="gas",
            unit="kWh/m²/an",
            reference_unit="m²",
            min_value=120,
            max_value=200,
            typical_value=160,
            source="ADEME - Chauffage serres Nord France 2023",
            year=2023
        ),
        "water": EnergyBenchmark(
            process_key="FORCAGE",
            energy_type="water",
            unit="m³/t production",
            reference_unit="t",
            min_value=3,
            max_value=8,
            typical_value=5,
            source="Agribalyse - Légumes hydroponiques",
            year=2023
        )
    },
    "CULTURE": {
        "fuel": EnergyBenchmark(
            process_key="CULTURE",
            energy_type="fuel",
            unit="L/ha/an",
            reference_unit="ha",
            min_value=80,
            max_value=150,
            typical_value=110,
            source="ADEME - Consommation tracteurs grandes cultures",
            year=2023
        )
    },
    "CONDITIONNEMENT": {
        "electricity": EnergyBenchmark(
            process_key="CONDITIONNEMENT",
            energy_type="electricity",
            unit="kWh/t produit",
            reference_unit="t",
            min_value=15,
            max_value=40,
            typical_value=25,
            source="ADEME - Conditionnement fruits et légumes",
            year=2023
        )
    },
    "LOGISTIQUE": {
        "fuel": EnergyBenchmark(
            process_key="LOGISTIQUE",
            energy_type="fuel",
            unit="L/100km",
            reference_unit="100km",
            min_value=25,
            max_value=35,
            typical_value=30,
            source="ADEME - Fret routier poids lourds",
            year=2023
        )
    }
}

# Ratios d'inférence pour déduire des valeurs manquantes
INFERENCE_RATIOS = {
    # Production d'endives: rendement par m² de forçage
    "endive_yield_per_m2": 160,  # kg/m²/cycle
    "endive_cycles_per_year": 4,  # cycles de forçage par an
    
    # Surface de forçage typique par tonne de production annuelle
    "forcage_m2_per_ton_annual": 1.56,  # 1t / (160kg/m² * 4 cycles) ≈ 1.56 m²
    
    # Distance moyenne livraison régionale
    "avg_delivery_distance_km": 150,  # km aller-retour
}

# =============================================================================
# DATA STRUCTURES (Enhanced)
# =============================================================================

@dataclass
class InferredContext:
    """Contexte inféré à partir du graphe existant."""
    production_volume_t: Optional[float] = None  # Tonnes produites
    surface_forcage_m2: Optional[float] = None
    surface_culture_ha: Optional[float] = None
    location: str = "Nord France"
    existing_resources: List[str] = field(default_factory=list)
    data_sources: List[str] = field(default_factory=list)

@dataclass
class EnergyProposal:
    """Proposition d'estimation énergétique pré-calculée."""
    resource_type: str  # Électricité, Gaz naturel, Eau, Gazole
    estimated_quantity: float
    unit: str
    uncertainty_percent: float
    benchmark_source: str
    calculation_basis: str  # ex: "500m² × 110 kWh/m²/an"

@dataclass
class SmartProposal:
    """Proposition intelligente avec contexte complet."""
    id: str
    process_name: str
    process_key: str
    
    # Contexte analysé (ce que l'IA a trouvé)
    context_summary: str
    inferred_context: InferredContext
    
    # Propositions pré-calculées
    proposals: List[EnergyProposal]
    
    # Question de confirmation (pas vague!)
    confirmation_text: str
    
    # Options de réponse
    response_options: List[Dict[str, str]]
    
    severity: Literal["CRITICAL", "MEDIUM", "LOW"]
    coverage_score: float

@dataclass
class GapReport:
    """Rapport de gap avec propositions intelligentes."""
    process_id: str
    process_name: str
    process_key: str
    severity: Literal["CRITICAL", "MEDIUM", "LOW"]
    coverage_score: float
    missing_data_types: List[str]
    
    # NEW: Contexte inféré
    inferred_context: Dict[str, Any]
    
    # NEW: Propositions pré-calculées (remplace suggested_questions)
    smart_proposal: Dict[str, Any]

# =============================================================================
# SECTOR CONFIGURATION
# =============================================================================

@dataclass
class ExpectedInput:
    category: str
    keywords: List[str]
    severity: Literal["CRITICAL", "MEDIUM", "LOW"] = "MEDIUM"
    description: str = ""
    # NEW: Types d'énergie attendus pour ce process
    expected_energy_types: List[str] = field(default_factory=list)

@dataclass
class SectorConfig:
    sector_name: str
    process_expectations: Dict[str, List[ExpectedInput]]

ENDIVE_SECTOR_CONFIG = SectorConfig(
    sector_name="AGRICULTURE_ENDIVE",
    process_expectations={
        "CULTURE": [
            ExpectedInput(
                category="MATERIALS", 
                keywords=["Semence", "Engrais", "Intrant", "Plant"], 
                severity="CRITICAL", 
                description="Semences et fertilisants"
            ),
            ExpectedInput(
                category="ENERGY", 
                keywords=["Gazole", "GNR", "Fioul"], 
                severity="MEDIUM", 
                description="Carburant tracteurs",
                expected_energy_types=["fuel"]
            )
        ],
        "FORCAGE": [
            ExpectedInput(
                category="ELECTRICITY", 
                keywords=["Électricité", "Elec"], 
                severity="CRITICAL", 
                description="Électricité pour éclairage et pompage",
                expected_energy_types=["electricity"]
            ),
            ExpectedInput(
                category="HEATING", 
                keywords=["Gaz naturel", "Chaleur", "Gaz", "Fioul"], 
                severity="CRITICAL", 
                description="Énergie thermique pour chauffage des caves",
                expected_energy_types=["gas"]
            ),
            ExpectedInput(
                category="WATER", 
                keywords=["Eau"], 
                severity="MEDIUM", 
                description="Eau de réseau",
                expected_energy_types=["water"]
            )
        ],
        "CONDITIONNEMENT": [
            ExpectedInput(
                category="MATERIALS", 
                keywords=["Carton", "Film", "Plastique", "Emballage"], 
                severity="CRITICAL", 
                description="Matériaux d'emballage"
            ),
            ExpectedInput(
                category="ENERGY", 
                keywords=["Électricité"], 
                severity="MEDIUM", 
                description="Énergie machines",
                expected_energy_types=["electricity"]
            )
        ],
        "LOGISTIQUE": [
            ExpectedInput(
                category="TRANSPORT", 
                keywords=["Transport", "Fret", "Livraison", "Gazole"], 
                severity="CRITICAL", 
                description="Fret aval",
                expected_energy_types=["fuel"]
            )
        ],
        "STRUCTURE": [
            ExpectedInput(
                category="SERVICES", 
                keywords=["Assurance", "Comptabilité", "Location", "Conseil"], 
                severity="LOW", 
                description="Frais de structure"
            )
        ]
    }
)

SECTOR_REGISTRY = {
    "AGRICULTURE_ENDIVE": ENDIVE_SECTOR_CONFIG
}

# =============================================================================
# GAP DETECTOR AGENT V2 (Smart Context-Aware)
# =============================================================================

class GapDetectorAgent:
    """
    Agent intelligent qui:
    1. Analyse le contexte du graphe AVANT de poser des questions
    2. Infère des valeurs probables à partir des données existantes
    3. Propose des estimations pré-calculées basées sur des benchmarks réels
    4. Demande simplement une VALIDATION plutôt qu'une saisie
    """

    def __init__(self, sector: str = "AGRICULTURE_ENDIVE"):
        self.config = SECTOR_REGISTRY.get(sector, ENDIVE_SECTOR_CONFIG)
        self.benchmarks = AGRICULTURE_BENCHMARKS

    # =========================================================================
    # PHASE 1: Context Gathering (Analyse du graphe)
    # =========================================================================
    
    def _gather_context(self, graph: CarbonGraph, process_id: str) -> InferredContext:
        """
        Analyse le graphe pour extraire tout le contexte disponible.
        Objectif: Déduire le maximum d'informations AVANT de poser une question.
        """
        context = InferredContext()
        
        # 1. Chercher d'abord un nœud Functional Unit (Volume de production métier)
        for node_id, attrs in graph.graph.nodes(data=True):
            node_data = attrs.get("data")
            if isinstance(node_data, FunctionalUnitNode):
                qty = getattr(node_data, "quantity", 0.0)
                unit = getattr(node_data, "unit", "").lower()
                
                if unit in ["t", "tonnes", "tonne"]:
                    if context.production_volume_t is None: context.production_volume_t = 0
                    context.production_volume_t += qty
                    context.data_sources.append(f"Volume production unifié: {qty}t")
                elif unit == "kg":
                    if context.production_volume_t is None: context.production_volume_t = 0
                    context.production_volume_t += (qty / 1000)
                    context.data_sources.append(f"Volume production unifié: {qty/1000}t")
        
        # 1bis. Sinon, Chercher le volume de production dans les Sales (Fallback)
        # Et collecter les ressources de toute façon
        for node_id, attrs in graph.graph.nodes(data=True):
            node_data = attrs.get("data")
            if isinstance(node_data, ResourceNode):
                label_lower = node_data.label.lower()
                
                # Seulement si on n'a pas trouvé de FunctionalUnit
                if context.production_volume_t is None and ("endive" in label_lower or "chicon" in label_lower):
                    for u, v, edge_data in graph.graph.edges(data=True):
                        if u == node_id or v == node_id:
                            quantity = edge_data.get("quantity", 0)
                            unit = edge_data.get("unit", "").lower()
                            if unit in ["t", "tonnes", "tonne"]:
                                context.production_volume_t = (context.production_volume_t or 0) + quantity
                                context.data_sources.append(f"Production: {quantity}t (ventes)")
                            elif unit == "kg":
                                context.production_volume_t = (context.production_volume_t or 0) + (quantity / 1000)
                                context.data_sources.append(f"Production: {quantity/1000}t (ventes)")
                
                # Collecter les ressources existantes
                context.existing_resources.append(node_data.label)
        
        # 2. Inférer la surface de forçage si on a la production
        if context.production_volume_t:
            # Surface = Production / (Rendement * Cycles)
            yield_per_m2 = INFERENCE_RATIOS["endive_yield_per_m2"]  # kg/m²
            cycles = INFERENCE_RATIOS["endive_cycles_per_year"]
            annual_yield_per_m2 = yield_per_m2 * cycles  # kg/m²/an
            
            context.surface_forcage_m2 = (context.production_volume_t * 1000) / annual_yield_per_m2
            context.data_sources.append(
                f"Surface forçage estimée: {context.surface_forcage_m2:.0f}m² "
                f"(basé sur {context.production_volume_t}t ÷ {annual_yield_per_m2}kg/m²/an)"
            )
        
        # 3. Valeurs par défaut si rien trouvé (benchmark)
        if not context.production_volume_t:
            # Estimation typique exploitation endivière: 50-150t/an
            context.production_volume_t = 80  # Valeur typique PME
            context.data_sources.append("Production estimée: 80t/an (benchmark PME endivière)")
            context.surface_forcage_m2 = 80 * 1000 / (160 * 4)  # ≈ 125 m²
            context.data_sources.append("Surface forçage estimée: ~125m² (ratio standard)")
        
        return context

    # =========================================================================
    # PHASE 2: Proposal Generation (Calcul des estimations)
    # =========================================================================
    
    def _generate_energy_proposals(
        self, 
        process_key: str, 
        context: InferredContext,
        missing_energy_types: List[str]
    ) -> List[EnergyProposal]:
        """
        Génère des propositions d'estimation basées sur:
        1. Le contexte inféré (surfaces, production)
        2. Les benchmarks sectoriels ADEME
        """
        proposals = []
        
        benchmarks = self.benchmarks.get(process_key, {})
        
        for energy_type in missing_energy_types:
            benchmark = benchmarks.get(energy_type)
            if not benchmark:
                continue
            
            # Déterminer la valeur de référence
            reference_value = None
            if benchmark.reference_unit == "m²":
                reference_value = context.surface_forcage_m2
            elif benchmark.reference_unit == "t":
                reference_value = context.production_volume_t
            elif benchmark.reference_unit == "ha":
                reference_value = context.surface_culture_ha or 10  # Default 10ha
            elif benchmark.reference_unit == "100km":
                # Estimer le transport basé sur la production
                deliveries_per_year = (context.production_volume_t or 80) / 5  # 5t par livraison
                reference_value = deliveries_per_year * INFERENCE_RATIOS["avg_delivery_distance_km"] / 100
            
            if reference_value is None or reference_value <= 0:
                continue
            
            # Calculer l'estimation
            estimated_quantity = reference_value * benchmark.typical_value
            
            # Déterminer l'unité finale
            final_unit = self._get_display_unit(energy_type, estimated_quantity)
            display_quantity, display_unit = self._normalize_for_display(estimated_quantity, energy_type)
            
            # Calculer l'incertitude
            range_width = (benchmark.max_value - benchmark.min_value) / benchmark.typical_value
            uncertainty = min(range_width * 50, 40)  # Cap at 40%
            
            # Construire la base de calcul (pour transparence)
            calculation_basis = (
                f"{reference_value:.0f} {benchmark.reference_unit} × "
                f"{benchmark.typical_value} {benchmark.unit}"
            )
            
            proposals.append(EnergyProposal(
                resource_type=self._get_resource_label(energy_type),
                estimated_quantity=display_quantity,
                unit=display_unit,
                uncertainty_percent=uncertainty,
                benchmark_source=benchmark.source,
                calculation_basis=calculation_basis
            ))
        
        return proposals
    
    def _get_resource_label(self, energy_type: str) -> str:
        """Convertit le type technique en label lisible."""
        mapping = {
            "electricity": "Électricité",
            "gas": "Gaz naturel",
            "fuel": "Gazole (GNR)",
            "water": "Eau de réseau"
        }
        return mapping.get(energy_type, energy_type.capitalize())
    
    def _get_display_unit(self, energy_type: str, value: float) -> str:
        """Choisit l'unité d'affichage appropriée."""
        if energy_type in ["electricity", "gas"]:
            return "MWh/an" if value > 10000 else "kWh/an"
        elif energy_type == "fuel":
            return "L/an"
        elif energy_type == "water":
            return "m³/an"
        return "unités/an"
    
    def _normalize_for_display(self, value: float, energy_type: str) -> Tuple[float, str]:
        """Normalise la valeur pour un affichage lisible."""
        if energy_type in ["electricity", "gas"]:
            if value > 10000:
                return round(value / 1000, 1), "MWh/an"
            return round(value, 0), "kWh/an"
        elif energy_type == "fuel":
            return round(value, 0), "L/an"
        elif energy_type == "water":
            return round(value, 0), "m³/an"
        return round(value, 0), "unités/an"

    # =========================================================================
    # PHASE 3: Smart Proposal Construction
    # =========================================================================
    
    def _build_smart_proposal(
        self,
        process_name: str,
        process_key: str,
        context: InferredContext,
        proposals: List[EnergyProposal],
        missing_types: List[str]
    ) -> Dict[str, Any]:
        """
        Construit une proposition intelligente avec:
        - Résumé du contexte analysé
        - Estimations pré-calculées
        - Question de confirmation claire
        """
        # Construire le résumé du contexte
        context_lines = [
            f"• Production annuelle: ~{context.production_volume_t:.0f} tonnes d'endives",
            f"• Surface de forçage estimée: ~{context.surface_forcage_m2:.0f} m²",
            f"• Localisation: {context.location}",
        ]
        if context.existing_resources:
            context_lines.append(f"• Ressources déjà identifiées: {', '.join(context.existing_resources[:5])}")
        
        context_summary = "\n".join(context_lines)
        
        # Construire le tableau des propositions
        proposals_table = []
        for p in proposals:
            proposals_table.append({
                "resource": p.resource_type,
                "quantity": p.estimated_quantity,
                "unit": p.unit,
                "uncertainty": f"±{p.uncertainty_percent:.0f}%",
                "source": p.benchmark_source,
                "calculation": p.calculation_basis
            })
        
        # Texte de confirmation
        if proposals:
            confirmation_text = (
                f"🔍 **Analyse effectuée pour '{process_name}'**\n\n"
                f"📊 **Contexte détecté:**\n{context_summary}\n\n"
                f"💡 **Estimation basée sur les benchmarks ADEME:**\n"
            )
            for p in proposals:
                confirmation_text += (
                    f"  • {p.resource_type}: **{p.estimated_quantity:,.0f} {p.unit}** "
                    f"(±{p.uncertainty_percent:.0f}%)\n"
                    f"    _Calcul: {p.calculation_basis}_\n"
                )
            confirmation_text += "\n❓ **Ces estimations correspondent-elles à votre situation ?**"
        else:
            confirmation_text = (
                f"⚠️ Données manquantes pour '{process_name}'\n"
                f"Types manquants: {', '.join(missing_types)}\n"
                f"Nous n'avons pas de benchmark disponible pour générer une estimation."
            )
        
        # Options de réponse (simples et claires)
        response_options = [
            {"type": "confirm", "label": "✓ Oui, ces estimations sont correctes", "action": "validate"},
            {"type": "adjust", "label": "✎ Non, je veux ajuster les valeurs", "action": "edit"},
            {"type": "upload", "label": "📎 J'ai des factures exactes à fournir", "action": "upload"},
            {"type": "not_applicable", "label": "✗ Ce process n'utilise pas ces ressources", "action": "skip"}
        ]
        
        return {
            "context_summary": context_summary,
            "context_details": {
                "production_t": context.production_volume_t,
                "surface_m2": context.surface_forcage_m2,
                "location": context.location,
                "data_sources": context.data_sources
            },
            "proposals": proposals_table,
            "confirmation_text": confirmation_text,
            "response_options": response_options
        }

    # =========================================================================
    # MAIN: Gap Detection with Smart Context
    # =========================================================================

    def _get_input_category(self, label: str) -> Optional[str]:
        """Identifie la catégorie d'un flux à partir de son label."""
        label_lower = label.lower()
        for expectations in self.config.process_expectations.values():
            for exp in expectations:
                if any(kw.lower() in label_lower for kw in exp.keywords):
                    return exp.category
        return None

    def _get_missing_energy_types(
        self, 
        process_key: str, 
        present_categories: Set[str]
    ) -> List[str]:
        """Détermine les types d'énergie manquants pour ce process."""
        missing_types = []
        
        expectations = self.config.process_expectations.get(process_key, [])
        for exp in expectations:
            if exp.category not in present_categories:
                missing_types.extend(exp.expected_energy_types)
        
        return list(set(missing_types))  # Deduplicate

    def run_gap_detector(self, state: AgentState) -> dict:
        """
        Pipeline de détection intelligente:
        1. Scanner le graphe pour les gaps
        2. Analyser le contexte pour chaque gap
        3. Générer des propositions pré-calculées
        4. Retourner des rapports avec estimations prêtes à valider
        """
        # Get graph from GraphManager
        graph_id = state.get("graph_id")
        if not graph_id:
            logger.warning("No graph_id in state. Skipping gap detector.")
            return {}
        
        tenant_id = state.get("tenant_id", "default")
        client_id = state.get("client_id", "default")
        gm = GraphManager.get_instance()
        if not gm.has_graph_for_tenant(tenant_id, client_id, graph_id):
            logger.warning(f"Graph {graph_id} not found for tenant {tenant_id}/{client_id}. Skipping gap detector.")
            return {}
        
        graph = gm.get_graph_for_tenant(tenant_id, client_id, graph_id)

        gap_reports: List[GapReport] = []

        # 1. Parcourir tous les ProcessNodes
        for node_id, attrs in graph.graph.nodes(data=True):
            node_data = attrs.get("data")
            if not isinstance(node_data, ProcessNode):
                continue
            
            process_key = node_data.properties.get("process_id") or node_data.properties.get("key")
            if not process_key or process_key not in self.config.process_expectations:
                continue

            expected_inputs = self.config.process_expectations[process_key]
            
            # 2. Identifier les catégories présentes et les ressources manquantes (MISSING)
            present_categories: Set[str] = set()
            missing_resources: List[ResourceNode] = []
            for u, v, data in graph.graph.in_edges(node_id, data=True):
                source_node_attrs = graph.graph.nodes[u]
                source_node_data = source_node_attrs.get("data")
                if isinstance(source_node_data, ResourceNode):
                    cat = self._get_input_category(source_node_data.label)
                    if cat:
                        present_categories.add(cat)
                    qual = source_node_data.properties.get("data_quality")
                    if qual in ("MISSING", "MONETARY_ESTIMATE", "BENCHMARK"):
                        missing_resources.append(source_node_data)

            # 3. Calculer le coverage
            total_expected = len(expected_inputs)
            missing_inputs = [exp for exp in expected_inputs if exp.category not in present_categories]
            
            coverage_score = (total_expected - len(missing_inputs)) / total_expected if total_expected > 0 else 1.0
            
            if missing_resources:
                coverage_score = max(0.0, coverage_score - (0.5 * len(missing_resources)))
            
            # 4. Si gap détecté, faire l'analyse intelligente
            if missing_inputs or missing_resources:
                severity = "LOW"
                if any(m.severity == "CRITICAL" for m in missing_inputs):
                    severity = "CRITICAL"
                elif any(m.severity == "MEDIUM" for m in missing_inputs):
                    severity = "MEDIUM"
                if missing_resources:
                    severity = "CRITICAL"

                missing_types = list(set(m.category for m in missing_inputs))
                for res in missing_resources:
                    qual = res.properties.get("data_quality")
                    if qual in ("MONETARY_ESTIMATE", "BENCHMARK"):
                        missing_types.append(f"Estimation Monétaire (à préciser): {res.label}")
                    else:
                        missing_types.append(f"Erreur Mapping / Donnée Manquante: {res.label}")
                
                # ===== NOUVEAU: Analyse contextuelle =====
                context = self._gather_context(graph, str(node_id))
                
                # Déterminer les types d'énergie manquants
                missing_energy_types = self._get_missing_energy_types(process_key, present_categories)
                
                # Générer les propositions d'estimation
                proposals = self._generate_energy_proposals(
                    process_key, 
                    context, 
                    missing_energy_types
                )
                
                # Construire la proposition intelligente
                smart_proposal = self._build_smart_proposal(
                    node_data.label,
                    process_key,
                    context,
                    proposals,
                    missing_types
                )

                report = GapReport(
                    process_id=str(node_id),
                    process_name=node_data.label,
                    process_key=process_key,
                    severity=severity,
                    coverage_score=coverage_score,
                    missing_data_types=missing_types,
                    inferred_context={
                        "production_t": context.production_volume_t,
                        "surface_m2": context.surface_forcage_m2,
                        "location": context.location,
                        "data_sources": context.data_sources,
                        "existing_resources": context.existing_resources
                    },
                    smart_proposal=smart_proposal
                )
                gap_reports.append(report)
                
                logger.info(
                    f"Gap detected for {node_data.label}: "
                    f"Score={coverage_score:.2f}, Missing={missing_types}, "
                    f"Proposals={len(proposals)}"
                )

        # Sérialisation pour l'API
        def serialize_report(r: GapReport) -> dict:
            return {
                "process_id": r.process_id,
                "process_name": r.process_name,
                "process_key": r.process_key,
                "severity": r.severity,
                "coverage_score": r.coverage_score,
                "missing_data_types": r.missing_data_types,
                "inferred_context": r.inferred_context,
                "smart_proposal": r.smart_proposal
            }
        
        return {
            "gap_reports": [serialize_report(r) for r in gap_reports]
        }


def run_gap_detector_agent(state: AgentState) -> dict:
    """Wrapper pour LangGraph."""
    agent = GapDetectorAgent()
    return agent.run_gap_detector(state)


if __name__ == "__main__":
    print("GapDetectorAgent V2 (Smart Context-Aware) ready.")
