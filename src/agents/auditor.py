import logging
import json
from typing import List, Dict, Any, Optional
from uuid import uuid4, UUID

# LangChain / Vertex AI
from langchain_google_vertexai import ChatVertexAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

from src.core.state import AgentState
from src.core.graph import CarbonGraph
from src.core.graph_manager import GraphManager
from src.core.progress import get_progress_manager
from src.domain.graph_schema import ResourceNode, EmissionFactorNode, CarbonNode, EmitsEdge
from src.domain.viz_schemas import AuditorOutput, AuditStatus

# Setup Logger
logger = logging.getLogger(__name__)

# --- Configuration ---
from src.core.config import settings

MODEL_NAME = "gemini-2.5-flash"
LOCATION = settings.LOCATION

# =============================================================================
# UNIT CONVERSION SYSTEM (Merged: Our NPK + Their EUR→Physical)
# =============================================================================

# NPK Fertilizer nitrogen content (typical values)
NPK_NITROGEN_CONTENT = {
    "15-15-15": 0.15,  # 15% nitrogen
    "20-20-20": 0.20,
    "10-10-10": 0.10,
    "17-17-17": 0.17,
    "npk": 0.15,  # Default assumption
}

# Price estimates for EUR → Physical conversion (French market, POC)
CONVERSION_PRICES = {
    "gaz": 0.12,       # € / kWh
    "élec": 0.20,      # € / kWh
    "elec": 0.20,      # € / kWh
    "eau": 4.0,        # € / m³
    "gazole": 1.5,     # € / L
    "gnr": 1.5,        # € / L
    "carton": 1500.0,  # € / Tonne
    "film": 3000.0,    # € / Tonne
    "palettes": 20.0,  # € / unité
    "terreau": 50.0,   # € / m³
}


def get_conversion_price(resource_label: str) -> float:
    """
    Returns an estimated price per unit for common resources.
    Used to convert EUR values into physical units when the emission factor is physical.
    """
    label = resource_label.lower()
    for keyword, price in CONVERSION_PRICES.items():
        if keyword in label:
            return price
    return 1.0  # Default fallback (1 € = 1 Unit)


def _apply_unit_conversion(
    quantity: float, 
    resource_unit: str, 
    factor_unit: str, 
    resource_label: str
) -> float:
    """
    Apply unit conversions to ensure quantity matches factor unit.
    
    Handles (in order of priority):
    1. Fertilizer NPK → N (nitrogen) conversion (special case)
    2. EUR → Physical units (using price estimates)
    3. EUR → k€ (keuro) conversion for monetary factors
    4. kg → tonne conversion for mass factors
    
    Returns adjusted quantity ready for multiplication with factor.
    """
    adjusted_qty = quantity
    resource_unit_lower = resource_unit.lower()
    factor_unit_lower = factor_unit.lower()
    resource_label_lower = resource_label.lower()
    
    # PRIORITY 1: Fertilizer NPK → Nitrogen conversion
    # Factor unit contains "tonne de N" or "kg d'azote"
    if "tonne de n" in factor_unit_lower or "azote" in factor_unit_lower:
        n_content = 0.15  # Default 15% nitrogen
        
        for npk_pattern, content in NPK_NITROGEN_CONTENT.items():
            if npk_pattern in resource_label_lower:
                n_content = content
                break
        
        # Convert total fertilizer weight to nitrogen weight
        if resource_unit_lower == "kg":
            nitrogen_tonnes = (quantity * n_content) / 1000.0
        elif resource_unit_lower in ["t", "tonne", "tonnes"]:
            nitrogen_tonnes = quantity * n_content
        else:
            nitrogen_tonnes = (quantity * n_content) / 1000.0  # Assume kg
        
        logger.info(f"   🌱 Fertilizer conversion: {quantity:.2f} {resource_unit} NPK (N={n_content*100:.0f}%) → {nitrogen_tonnes:.4f} tonne de N")
        return nitrogen_tonnes
    
    # PRIORITY 2: EUR → Physical units (when factor is physical, not monetary)
    # Example: 3500 EUR Gazole with factor kgCO2e/L → convert to liters first
    if resource_unit_lower in ["eur", "euro", "euros", "€"]:
        # Check if factor is NOT monetary (doesn't contain eur/euro/keuro)
        if "eur" not in factor_unit_lower and "keuro" not in factor_unit_lower:
            price = get_conversion_price(resource_label)
            converted_qty = quantity / price
            logger.info(f"   🔄 EUR→Physical: {quantity:.2f} EUR ÷ {price} €/unit = {converted_qty:.2f} physical units for '{resource_label}'")
            return converted_qty
        
        # PRIORITY 3: EUR → keuro for monetary factors
        if "keuro" in factor_unit_lower or "k€" in factor_unit_lower:
            adjusted_qty = quantity / 1000.0
            logger.info(f"   💱 Currency conversion: {quantity:.2f} EUR → {adjusted_qty:.4f} k€")
            return adjusted_qty
    
    # PRIORITY 4: Mass conversion: kg → tonne
    if "tonne" in factor_unit_lower and resource_unit_lower == "kg":
        adjusted_qty = quantity / 1000.0
        logger.info(f"   ⚖️ Mass conversion: {quantity:.2f} kg → {adjusted_qty:.4f} tonnes")
        return adjusted_qty
    
    return adjusted_qty


# =============================================================================
# CARBON CALCULATION
# =============================================================================

def calculate_carbon_and_traverse(graph_wrapper: CarbonGraph) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Traverses the graph to find Resource -> MappedTo -> Factor.
    Computes Carbon value.
    Creates CarbonNode and EmitsEdge.
    Returns a flat list of flows for the LLM to process.
    """
    logger.info("📐 Auditor: Starting Graph Traversal & Calculation...")
    
    calculated_flows = []
    import networkx as nx
    if isinstance(graph_wrapper, nx.DiGraph):
        g = graph_wrapper
    else:
        g = graph_wrapper.graph
        
    # --- IDEMPOTENCY FIX ---
    # Delete existing CarbonNodes and EmitsEdges before recalculating
    nodes_to_remove = [n for n, d in g.nodes(data=True) if d.get("type") == "CarbonNode"]
    edges_to_remove = [(u, v) for u, v, d in g.edges(data=True) if d.get("type") == "EmitsEdge" or d.get("label") == "EMITS"]
    
    if edges_to_remove:
        g.remove_edges_from(edges_to_remove)
    if nodes_to_remove:
        g.remove_nodes_from(nodes_to_remove)
        logger.info(f"🧹 Cleared {len(nodes_to_remove)} existing CarbonNodes from graph for clean recalculation.")
    # -----------------------
    
    updates_to_apply = []
    trace_entries = []
    
    for node_id, data in g.nodes(data=True):
        if data.get("type") == "ResourceNode":
            res_node: ResourceNode = data.get("data")
            if not res_node: continue
            
            successors = list(g.successors(node_id))
            mapped_factor: Optional[EmissionFactorNode] = None
            
            for succ_id in successors:
                succ_data = g.nodes[succ_id]
                if succ_data.get("type") == "EmissionFactorNode":
                    mapped_factor = succ_data.get("data")
                    break
            
            if mapped_factor:
                # 2. Compute Carbon
                
                # Check directly on the node properties (ex: Gaps injected from UI)
                qty = float(res_node.properties.get('quantity', 0.0) or 0.0)
                unit = res_node.properties.get('unit', 'unit')
                if not unit:
                    unit = 'unit'

                # If missing on node, sum up out-edges (standard ingestion)
                if qty == 0.0:
                    out_edges = g.out_edges(node_id, data=True)
                    for u, v, edata in out_edges:
                        if v != succ_id: 
                             qty += float(edata.get("quantity", 0.0))
                             if unit == 'unit' and 'unit' in edata:
                                 unit = edata['unit']
                
                # --- UNIT CONVERSION LOGIC ---
                factor_unit = mapped_factor.properties.get("unit", "")
                factor_val = getattr(mapped_factor, 'factor_value', 0.0)
                if factor_val is None: factor_val = 0.0
                
                # Apply unit conversions before calculation (MERGED LOGIC)
                adjusted_qty = _apply_unit_conversion(qty, unit, factor_unit, res_node.label)
                carbon_val = adjusted_qty * float(factor_val)
                
                # 3. Create Carbon Node
                c_node_id = str(uuid4())
                c_node = CarbonNode(
                    id=UUID(c_node_id),
                    label=f"CO2 from {res_node.label}",
                    properties={
                        "total_co2": carbon_val,
                        "uncertainty": getattr(mapped_factor, 'properties', {}).get('uncertainty', 0.3)
                    }
                )
                
                # Link: Resource --EMITS--> CarbonNode
                emits_edge = EmitsEdge(source=res_node.id, target=c_node.id, co2_value=carbon_val)
                
                # Store update
                updates_to_apply.append({
                    "node": c_node,
                    "edge": emits_edge,
                    "source_id": res_node.id,
                    "target_id": c_node.id
                })
                
                # 4. Prepare data for LLM
                process_label = "Unknown Process"
                
                # Check neighbors (both directions)
                neighbors = list(g.predecessors(node_id)) + list(g.successors(node_id))
                for neighbor_id in neighbors:
                    if neighbor_id == succ_id: continue 
                    
                    neighbor_data = g.nodes[neighbor_id]
                    if neighbor_data.get("type") == "ProcessNode":
                        process_obj = neighbor_data.get("data")
                        process_label = process_obj.label if process_obj else "Unknown"
                        break
                
                flow_record = {
                    "process": process_label,
                    "resource_name": res_node.label,
                    "scope": res_node.properties.get("scope", 3),
                    "category": res_node.properties.get("abc_post", "Unknown"),
                    "resource_carbon_impact": carbon_val,
                    "resource_unit": "kgCO2e",
                    "factor_name": mapped_factor.label,
                    "computed_co2": carbon_val,
                    "factor_category": getattr(mapped_factor, 'properties', {}).get('category', "Unknown"),
                    "consumed_ledger_id": res_node.properties.get("consumed_ledger_id", ""),
                    "data_quality": res_node.properties.get("data_quality", "VERIFIED")
                }
                calculated_flows.append(flow_record)
                
                # Validation Queue: check the incoming edge to the mapped factor for low confidence
                edge_data = g.get_edge_data(node_id, succ_id)
                if edge_data:
                    conf_score = edge_data.get("confidence_score", 1.0)
                    if conf_score < 0.85 and not edge_data.get("validated"):
                        trace_entries.append({
                            "node_id": str(node_id),
                            "resource_label": res_node.label,
                            "ef_label": mapped_factor.label,
                            "confidence_score": conf_score,
                            "validated": False
                        })
                
    logger.info(f"✅ Calculated {len(calculated_flows)} carbon flows. Found {len(trace_entries)} entries for validation.")
    
    # Apply updates to the graph
    for update in updates_to_apply:
        g.add_node(update["node"].id, type="CarbonNode", data=update["node"])
        g.add_edge(update["source_id"], update["target_id"], **update["edge"].model_dump(), type="EmitsEdge")
        
    return calculated_flows, trace_entries


def _build_sankey_data(flows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Constructs Sankey nodes and links from flat flow records.
    Flow: Resource (Source) -> Process (Site) -> Scope (Emission)
    Returns a dict compatible with SankeyData schema.
    """
    nodes = []
    links = []
    
    node_indices = {}  # label -> node_id
    
    def get_or_create_node(label: str, category: str) -> str:
        if label not in node_indices:
            node_id = str(uuid4())
            nodes.append({
                "id": node_id,
                "label": label,
                "category": category,  # Will be coerced to SankeyCategory enum
                "color": None
            })
            node_indices[label] = node_id
        return node_indices[label]

    # Aggregating links to avoid duplicates
    link_map = {}  # (source_id, target_id) -> value

    for flow in flows:
        resource = flow.get("resource_name", "Unknown Resource")
        process = flow.get("process", "Unknown Process")
        scope = f"Scope {flow.get('scope', 3)}"
        value = flow.get("computed_co2", 0.0)
        
        if value <= 0:
            continue
            
        # 1. Resource -> Process
        res_id = get_or_create_node(resource, "SOURCE")
        proc_id = get_or_create_node(process, "SITE")
        
        k1 = (res_id, proc_id)
        link_map[k1] = link_map.get(k1, 0.0) + value
        
        # 2. Process -> Scope
        scope_id = get_or_create_node(scope, "EMISSION")
        
        k2 = (proc_id, scope_id)
        link_map[k2] = link_map.get(k2, 0.0) + value

    # Convert link_map to list
    for (src, tgt), val in link_map.items():
        links.append({
            "source": src,
            "target": tgt,
            "value": round(val, 2),
            "unit": "kgCO2e",
            "tooltip": None
        })
        
    return {"nodes": nodes, "links": links}

def _build_scope_breakdown(flows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Aggregates flows hierarchically: Scope -> Category (abc_post) -> Process -> Resource.
    Returns a list compatible with ScopeItem schema.
    """
    from collections import defaultdict
    
    # scope -> category -> process -> List[Resource]
    hierarchy = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    scope_sums = defaultdict(float)
    
    for flow in flows:
        scope = flow.get("scope", 3)
        try:
            s_int = int(str(scope).replace("Scope ", ""))
        except:
            s_int = 3
            
        cat = flow.get("category", "Unknown") # abc_post
        proc = flow.get("process", "Unknown Process")
        res_name = flow.get("resource_name", "Unknown Resource")
        co2 = flow.get("computed_co2", 0.0)
        
        if co2 <= 0:
            continue
            
        hierarchy[s_int][cat][proc].append({
            "label": res_name,
            "value": co2,
            "children": []
        })
        scope_sums[s_int] += co2
        
    result = []
    scope_descriptions = {
        1: "Émissions directes (combustion, véhicules)",
        2: "Émissions indirectes liées à l'énergie",
        3: "Autres émissions indirectes (achats, transport)"
    }
    
    for s in sorted(hierarchy.keys()):
        scope_children = []
        
        for cat, procs in hierarchy[s].items():
            cat_sum = 0.0
            cat_children = []
            
            for proc, resources in procs.items():
                proc_sum = sum(r["value"] for r in resources)
                
                # Combine identical resources if any
                merged_resources = {}
                for r in resources:
                    if r["label"] in merged_resources:
                        merged_resources[r["label"]]["value"] += r["value"]
                    else:
                        merged_resources[r["label"]] = r.copy()
                        
                final_res = [
                    {"label": label, "value": round(r_data["value"], 2), "children": []}
                    for label, r_data in merged_resources.items()
                ]
                
                cat_children.append({
                    "label": proc,
                    "value": round(proc_sum, 2),
                    "children": sorted(final_res, key=lambda x: x["value"], reverse=True)
                })
                cat_sum += proc_sum
                
            scope_children.append({
                "label": cat,
                "value": round(cat_sum, 2),
                "children": sorted(cat_children, key=lambda x: x["value"], reverse=True)
            })
            
        result.append({
            "label": f"Scope {s}",
            "value": round(scope_sums[s], 2),
            "description": scope_descriptions.get(s, ""),
            "children": sorted(scope_children, key=lambda x: x["value"], reverse=True)
        })
        
    return result


def run_auditor_agent(state: AgentState) -> dict:
    """
    1. Reads Graph via GraphManager.
    2. Computes Emissions.
    3. Prompts LLM to structure data for UI.
    4. Returns state update.
    """
    logger.info("🤖 calling Auditor Agent...")
    
    # Get graph from GraphManager
    graph_id = state.get("graph_id")
    if not graph_id:
        logger.warning("No graph_id in state. Skipping auditor.")
        return {}
    
    tenant_id = state.get("tenant_id", "default")
    client_id = state.get("client_id", "default")
    gm = GraphManager.get_instance()
    if not gm.has_graph_for_tenant(tenant_id, client_id, graph_id):
        logger.warning(f"Graph {graph_id} not found for tenant {tenant_id}/{client_id}. Skipping auditor.")
        return {}
    
    graph_wrapper = gm.get_graph_for_tenant(tenant_id, client_id, graph_id)
    
    pm = get_progress_manager()
    pm.think("Calculating carbon emissions...")
    
    calculated_flows, trace_entries = calculate_carbon_and_traverse(graph_wrapper)
    
    total_co2 = sum(f.get("computed_co2", 0) for f in calculated_flows)
    pm.think(f"Total carbon footprint: {total_co2:.1f} kgCO2e")
    
    # ----------------------------------------------------------
    # Resolve FunctionalUnitNode (Production Volume)
    # ----------------------------------------------------------
    production_volume = None
    carbon_intensity = None
    
    import networkx as nx
    if isinstance(graph_wrapper, nx.DiGraph):
        g = graph_wrapper
    else:
        g = getattr(graph_wrapper, "graph", graph_wrapper)
        
    for node_id, data in g.nodes(data=True):
        # We handle cases where data may be a dict with "type" or the node itself
        node_type = data.get("type") if isinstance(data, dict) else None
        if node_type == "FunctionalUnitNode":
            node_data = data.get("data")
            if node_data:
                production_volume = node_data.get("quantity") if isinstance(node_data, dict) else getattr(node_data, "quantity", None)
                break
                
    if production_volume and production_volume > 0:
        carbon_intensity = total_co2 / production_volume
        pm.think(f"Calculated Carbon Intensity: {carbon_intensity:.2f} kgCO2e / unit")
        
    # Save audit pack CSV
    import pandas as pd
    df = pd.DataFrame(calculated_flows)
    csv_path = "data/audit_pack.csv"
    df.to_csv(csv_path, index=False)
    logger.info(f"✅ Audit Pack saved to {csv_path}")
    
    # Use LLM for validation & structuring
    llm = ChatVertexAI(model_name=MODEL_NAME, temperature=0, location=LOCATION)
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", """Tu es un expert Bilan Carbone. Analyse ces flux de données carbone et réponds en JSON.
Structure attendue:
{{
  "status": "OK" ou "WARNING" ou "ERROR",
  "total_scope1": <number>,
  "total_scope2": <number>,
  "total_scope3": <number>,
  "anomalies": ["<description d'anomalie>", ...],
  "recommendations": ["<recommendation>", ...]
}}
Détecte les anomalies: valeurs absurdes (>10000 kgCO2e pour un poste), données manquantes, incohérences."""),
        ("human", "Données à analyser:\n{data}")
    ])
    
    chain = prompt | llm | JsonOutputParser()
    
    logger.info("⏳ Invoking LLM for Structure & Validation...")
    pm.think("Verifying data quality and consistency...")
    
    try:
        llm_output = chain.invoke({"data": json.dumps(calculated_flows, indent=2, ensure_ascii=False)})
    except Exception as e:
        logger.error(f"LLM invocation failed: {e}")
        llm_output = {
            "status": "ERROR",
            "total_scope1": 0,
            "total_scope2": 0,
            "total_scope3": 0,
            "anomalies": [f"LLM analysis failed: {str(e)}"],
            "recommendations": []
        }
    
    # Build AuditorOutput
    status_map = {
        "OK": AuditStatus.OK,
        "WARNING": AuditStatus.WARNING,
        "ERROR": AuditStatus.ERROR
    }
    
    # Transform data for schema
    sankey_data = _build_sankey_data(calculated_flows)
    scope_breakdown = _build_scope_breakdown(calculated_flows)
    
    audit_output = AuditorOutput(
        audit_status=status_map.get(llm_output.get("status", "WARNING"), AuditStatus.WARNING),
        sankey_data=sankey_data,
        scope_breakdown=scope_breakdown,
        production_volume=production_volume,
        carbon_intensity=carbon_intensity,
        anomalies=llm_output.get("anomalies", []),
        trace_entries=trace_entries,
        raw_calculated_flows=calculated_flows,
    )
    
    logger.info(f"✅ Audit Complete. Status: {audit_output.audit_status}")
    
    return {
        "viz_ready_data": audit_output.model_dump()
    }
