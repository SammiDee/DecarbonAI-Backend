import logging
from typing import List, Dict, Any, Set
from uuid import UUID

import networkx as nx

from src.domain.graph_schema import (
    BaseGraphNode,
    ResourceNode,
    EmissionFactorNode,
    FlowEdge,
    MappedEdge
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CarbonGraph:
    """
    Wrapper autour de NetworkX pour gérer le Graphe Carbone.
    """
    def __init__(self):
        self._graph = nx.DiGraph()

    @property
    def graph(self) -> nx.DiGraph:
        """Expose the underlying NetworkX graph (read-only usage preferred)."""
        return self._graph

    def add_node(self, node: BaseGraphNode):
        """
        Ajoute un nœud au graphe.
        Idempotent : Si le nœud existe déjà (par ID), il est mis à jour.
        """
        if self._graph.has_node(node.id):
            logger.info(f"Node {node.id} ({node.label}) already exists. Updating.")
        else:
            logger.info(f"Adding new node {node.id} ({node.label})")
        
        # On stocke l'objet Pydantic complet dans l'attribut 'data' du nœud NetworkX
        self._graph.add_node(node.id, data=node, type=node.__class__.__name__)

    def add_flow(self, source: BaseGraphNode, target: BaseGraphNode, quantity: float, unit: str, consumed_ledger_id: str = None):
        """
        Crée une arête de flux (FlowEdge) entre deux nœuds.
        """
        # Vérification d'existence
        if not self._graph.has_node(source.id):
            raise ValueError(f"Source node {source.id} not in graph. Add it first.")
        if not self._graph.has_node(target.id):
            raise ValueError(f"Target node {target.id} not in graph. Add it first.")

        edge_data = FlowEdge(source=source.id, target=target.id, quantity=quantity, unit=unit, consumed_ledger_id=consumed_ledger_id)
        
        logger.info(f"Adding flow {quantity} {unit} from {source.label} to {target.label}")
        
        # On ajoute l'arête avec les données de l'objet FlowEdge
        self._graph.add_edge(
            source.id, 
            target.id, 
            **edge_data.model_dump()
        )

    def add_edge(self, edge: FlowEdge):
        """
        Ajoute une arête FlowEdge directement au graphe.
        Crée les nœuds source/target s'ils n'existent pas encore.
        """
        # Convert to string to handle UUID vs string inconsistencies
        # (graph loaded from JSON has string IDs, Pydantic converts to UUID)
        source_id = str(edge.source)
        target_id = str(edge.target)
        
        # Also check for UUID objects in case the graph has UUID keys
        source_exists = self._graph.has_node(source_id) or self._graph.has_node(edge.source)
        target_exists = self._graph.has_node(target_id) or self._graph.has_node(edge.target)
        
        # Determine which key format the graph is using
        if self._graph.has_node(edge.source):
            source_key = edge.source
        else:
            source_key = source_id
            
        if self._graph.has_node(edge.target):
            target_key = edge.target
        else:
            target_key = target_id
        
        # Vérification d'existence
        if not source_exists:
            raise ValueError(f"Source node {source_id} not in graph. Add it first.")
        if not target_exists:
            raise ValueError(f"Target node {target_id} not in graph. Add it first.")
        
        logger.info(f"Adding edge from {source_id} to {target_id} ({edge.quantity} {edge.unit})")
        
        # On ajoute l'arête avec les données de l'objet FlowEdge
        self._graph.add_edge(
            source_key,
            target_key,
            **edge.model_dump(),
            type=edge.__class__.__name__
        )

    def get_orphans(self) -> List[BaseGraphNode]:
        """
        Retourne la liste des nœuds isolés (sans arêtes entrantes ni sortantes).
        """
        orphans = []
        for node_id in self._graph.nodes():
            in_degree = self._graph.in_degree(node_id)
            out_degree = self._graph.out_degree(node_id)
            
            if in_degree == 0 and out_degree == 0:
                node_data = self._graph.nodes[node_id].get("data")
                if node_data:
                    orphans.append(node_data)
        
        return orphans

    def find_unmapped_resources(self) -> List[ResourceNode]:
        """
        Retourne tous les ResourceNode qui ne sont pas connectés à un EmissionFactorNode.
        C'est-à-dire qui n'ont pas d'arête sortante vers un EmissionFactorNode.
        """
        unmapped = []
        
        for node_id, attrs in self._graph.nodes(data=True):
            node_data = attrs.get("data")
            
            # On ne s'intéresse qu'aux ResourceNodes
            if isinstance(node_data, ResourceNode):
                is_mapped = False
                # Vérifier les voisins sortants
                for successor_id in self._graph.successors(node_id):
                    successor_data = self._graph.nodes[successor_id].get("data")
                    if isinstance(successor_data, EmissionFactorNode):
                        is_mapped = True
                        break
                
                if not is_mapped:
                    unmapped.append(node_data)
                    
        return unmapped

    def serialize(self) -> Dict[str, List[Dict[str, Any]]]:
        """
        Retourne une représentation JSON-compatible du graphe (Nodes + Edges).
        """
        serialized_nodes = []
        for node_id, attrs in self._graph.nodes(data=True):
            node_obj = attrs.get("data")
            if node_obj:
                if hasattr(node_obj, "model_dump"):
                    node_dict = node_obj.model_dump(mode='json')
                elif isinstance(node_obj, dict):
                    node_dict = node_obj.copy()
                else:
                    # Fallback for unexpected types
                    node_dict = {"label": str(node_obj)}
                
                node_dict["type"] = attrs.get("type", "Unknown")
                # Ensure ID is string for JSON
                node_dict["id"] = str(node_id)
                serialized_nodes.append(node_dict)

        serialized_edges = []
        for u, v, attrs in self._graph.edges(data=True):
            # attrs contient les champs de l'Edge Pydantic flatten
            edge_dict = attrs.copy()
            edge_dict['source'] = str(u)
            edge_dict['target'] = str(v)
            serialized_edges.append(edge_dict)

        return {
            "nodes": serialized_nodes,
            "edges": serialized_edges,
            "metadata": {
                "node_count": len(serialized_nodes),
                "edge_count": len(serialized_edges)
            }
        }
