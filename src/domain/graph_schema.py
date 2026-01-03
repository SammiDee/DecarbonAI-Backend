from typing import Dict, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# --- NODES ---

class BaseGraphNode(BaseModel):
    """Classe de base pour tous les nœuds du Graphe."""
    model_config = ConfigDict(frozen=True)
    
    id: UUID = Field(description="Identifiant unique du nœud dans le graphe")
    label: str = Field(description="Label lisible du nœud")
    properties: Dict[str, Any] = Field(default_factory=dict, description="Métadonnées additionnelles")


class ProcessNode(BaseGraphNode):
    """Nœud représentant une activité ou un processus (ex: 'Forçage Endives')."""
    pass


class ResourceNode(BaseGraphNode):
    """Nœud représentant un flux physique (ex: 'Électricité', 'Intrant')."""
    pass


class EmissionFactorNode(BaseGraphNode):
    """
    Nœud de référence pointant vers un Facteur d'Émission ADEME.
    Ce nœud est 'immuable' au sens où il reflète une entrée externe.
    """
    ademe_id: str = Field(description="ID ADEME (Identifiant de l'élément)")
    factor_value: float = Field(description="Valeur du FE (kgCO2e/unité)")


class CarbonNode(BaseGraphNode):
    """Nœud résultat portant l'impact carbone final."""
    pass


# --- EDGES ---

class BaseEdge(BaseModel):
    """Classe de base pour les relations."""
    model_config = ConfigDict(frozen=True)
    
    source: UUID
    target: UUID


class FlowEdge(BaseEdge):
    """
    Relation représentant un flux physique.
    Source -> Target
    """
    quantity: float = Field(description="Quantité du flux")
    unit: str = Field(description="Unité normalisée du flux")


class MappedEdge(BaseEdge):
    """
    Relation de calcul entre une Ressource et un Facteur d'Émission.
    ResourceNode -> EmissionFactorNode
    """
    confidence_score: float = Field(description="Confiance du mapping (0-1)")
    matching_rule: str = Field(description="Règle utilisée (ex: 'Semantic Search', 'Exact Match')")


class EmitsEdge(BaseEdge):
    """
    Relation d'impact carbone.
    ResourceNode/ProcessNode -> CarbonNode
    """
    co2_value: float = Field(description="Quantité d'émissions (kgCO2e)")
