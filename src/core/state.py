from typing import List, TypedDict, Any

import networkx as nx

from src.domain.models import (
    LedgerTransaction, 
    PhysicalDocument, 
    AgriculturalSurface, 
    SalesFlow
)

class AgentState(TypedDict):
    """
    L'état global qui transite entre les agents LangGraph.
    Il contient les données brutes ingérées, le graphe en cours de construction,
    et les logs d'erreurs/audit.
    """
    gcs_file_uris: List[str]
    
    # Données structurées par type
    ledger_transactions: List[LedgerTransaction]
    physical_documents: List[PhysicalDocument] # Renamed from energy_bills
    surfaces: List[AgriculturalSurface]
    sales: List[SalesFlow]
    
    # Gestion des erreurs
    processing_errors: List[str]
    
    # Le Knowledge Graph
    # The Knowledge Graph
    graph_snapshot: Any  # En réalité: nx.DiGraph, mais Typé Any pour flexibilité init
    
    # Validation & Visualisation (Auditor Output)
    viz_ready_data: Any # Typé 'AuditorOutput' (Pydantic model) ou Dict
    
    # Gap Detection Results
    gap_reports: List[Any]  # List[GapReport] dicts
