import logging
import json
import os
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


def get_conversion_price(resource_label: str) -> Optional[float]:
    """
    Returns an estimated price per unit for common resources, or ``None`` when
    no reliable price is known.

    Matches the most specific (longest) keyword first so that, e.g., ``gazole``
    wins over its substring ``gaz`` (a 0.12 €/kWh gas price was previously being
    applied to diesel, inflating litres ~12x). Returning ``None`` instead of a
    1.0 fallback is deliberate: the caller must refuse to fabricate a physical
    quantity from money when no price is known, rather than silently treating
    "1 € = 1 physical unit".
    """
    label = resource_label.lower()
    for keyword in sorted(CONVERSION_PRICES, key=len, reverse=True):
        if keyword in label:
            return CONVERSION_PRICES[keyword]
    return None


def _apply_unit_conversion(
    quantity: float,
    resource_unit: str,
    factor_unit: str,
    resource_label: str,
) -> tuple[float, str]:
    """
    Convert a resource quantity so it matches the emission factor's unit.

    Returns ``(adjusted_quantity, status)`` where ``status`` is:
      - ``"OK"``        : physical-to-physical conversion (verifiable).
      - ``"ESTIMATE"``  : derived from a monetary amount (spend-based estimate).
      - ``"UNRESOLVED"``: cannot be traced to a real quantity — the caller must
                          NOT compute an emission and should flag it instead.

    Integrity rule: a monetary amount (€) is never silently turned into a large
    physical quantity. It is converted only when (a) the factor is itself
    monetary, or (b) a reliable €→physical price exists. Otherwise the input is
    left UNRESOLVED so it surfaces as missing data rather than a fabricated number.
    """
    resource_unit_lower = (resource_unit or "").lower()
    factor_unit_lower = (factor_unit or "").lower()
    resource_label_lower = (resource_label or "").lower()
    is_monetary_resource = resource_unit_lower in ["eur", "euro", "euros", "€"]

    # PRIORITY 1: Fertilizer NPK → Nitrogen conversion (needs a real mass input).
    if "tonne de n" in factor_unit_lower or "azote" in factor_unit_lower:
        if is_monetary_resource:
            # Cannot derive nitrogen mass from a euro amount.
            logger.warning(
                "   ⚠️ '%s': euro amount cannot be converted to nitrogen mass — UNRESOLVED.",
                resource_label,
            )
            return 0.0, "UNRESOLVED"
        n_content = 0.15  # Default 15% nitrogen
        for npk_pattern, content in NPK_NITROGEN_CONTENT.items():
            if npk_pattern in resource_label_lower:
                n_content = content
                break
        if resource_unit_lower == "kg":
            nitrogen_tonnes = (quantity * n_content) / 1000.0
        elif resource_unit_lower in ["t", "tonne", "tonnes"]:
            nitrogen_tonnes = quantity * n_content
        else:
            nitrogen_tonnes = (quantity * n_content) / 1000.0  # Assume kg
        logger.info(
            f"   🌱 Fertilizer conversion: {quantity:.2f} {resource_unit} NPK "
            f"(N={n_content*100:.0f}%) → {nitrogen_tonnes:.4f} tonne de N"
        )
        return nitrogen_tonnes, "OK"

    # Monetary resource paths.
    if is_monetary_resource:
        # PRIORITY 2: monetary factor → legitimate spend-based estimate.
        if "keuro" in factor_unit_lower or "k€" in factor_unit_lower:
            adjusted_qty = quantity / 1000.0
            logger.info(f"   💱 Currency conversion: {quantity:.2f} EUR → {adjusted_qty:.4f} k€")
            return adjusted_qty, "ESTIMATE"
        if "eur" in factor_unit_lower or "euro" in factor_unit_lower or "€" in factor_unit_lower:
            return quantity, "ESTIMATE"

        # PRIORITY 3: physical factor → convert via a known price, else refuse.
        price = get_conversion_price(resource_label)
        if price is None:
            logger.warning(
                "   ⚠️ No reliable €→physical price for '%s' (factor unit '%s'); "
                "refusing to fabricate a quantity — UNRESOLVED.",
                resource_label, factor_unit,
            )
            return 0.0, "UNRESOLVED"
        converted_qty = quantity / price
        logger.info(
            f"   🔄 EUR→Physical (estimate): {quantity:.2f} EUR ÷ {price} €/unit "
            f"= {converted_qty:.2f} units for '{resource_label}'"
        )
        return converted_qty, "ESTIMATE"

    # PRIORITY 4: Mass conversion: kg → tonne.
    if "tonne" in factor_unit_lower and resource_unit_lower == "kg":
        adjusted_qty = quantity / 1000.0
        logger.info(f"   ⚖️ Mass conversion: {quantity:.2f} kg → {adjusted_qty:.4f} tonnes")
        return adjusted_qty, "OK"

    return quantity, "OK"


# =============================================================================
# CARBON CALCULATION
# =============================================================================

def _ledger_ref(consumed_ledger_id: str) -> str:
    """Reduce a ledger id to a portable basename (drops absolute local paths so
    the committed audit pack does not leak machine-specific file paths)."""
    if not consumed_ledger_id:
        return ""
    return os.path.basename(str(consumed_ledger_id))


def _resolve_process_label(g, node_id, skip_id) -> str:
    """Find the ProcessNode label attached to a resource node (best effort)."""
    neighbors = list(g.predecessors(node_id)) + list(g.successors(node_id))
    for neighbor_id in neighbors:
        if neighbor_id == skip_id:
            continue
        neighbor_data = g.nodes[neighbor_id]
        if neighbor_data.get("type") == "ProcessNode":
            process_obj = neighbor_data.get("data")
            return process_obj.label if process_obj else "Unknown"
    return "Unknown Process"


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
                adjusted_qty, conv_status = _apply_unit_conversion(qty, unit, factor_unit, res_node.label)

                # Provenance quality recorded by the modeler/ingestion on the resource.
                res_quality = (
                    res_node.properties.get("data_quality")
                    or res_node.properties.get("quality")
                    or "VERIFIED"
                )

                # A documented expense with no measured physical quantity, or one
                # whose euro amount cannot be converted, is NOT fabricated into an
                # emission. It is recorded with zero impact and flagged MISSING so
                # it surfaces in the Validation Queue / missing-data bucket.
                if res_quality == "MISSING_PHYSICAL_QUANTITY" or conv_status == "UNRESOLVED":
                    is_monetary = (unit or "").lower() in ["eur", "euro", "euros", "€"]
                    logger.warning(
                        "No traceable quantity for '%s' (unit=%s, factor=%s, spend=%.2f) "
                        "-> flagged MISSING, no emission computed.",
                        res_node.label, unit, factor_unit, qty,
                    )
                    process_label_missing = _resolve_process_label(g, node_id, succ_id)
                    calculated_flows.append({
                        "process": process_label_missing,
                        "resource_name": res_node.label,
                        "scope": res_node.properties.get("scope", 3),
                        "category": res_node.properties.get("abc_post", "Unknown"),
                        "resource_carbon_impact": 0.0,
                        "resource_unit": "kgCO2e",
                        "input_quantity": qty if is_monetary else 0.0,
                        "input_unit": "EUR (montant, non converti)" if is_monetary else (unit or ""),
                        "factor_name": mapped_factor.label,
                        "factor_value": float(factor_val),
                        "computed_co2": 0.0,
                        "factor_category": getattr(mapped_factor, 'properties', {}).get('category', "Unknown"),
                        "consumed_ledger_id": _ledger_ref(res_node.properties.get("consumed_ledger_id", "")),
                        "data_quality": "MISSING",
                    })
                    trace_entries.append({
                        "node_id": str(node_id),
                        "resource_label": res_node.label,
                        "ef_label": mapped_factor.label,
                        "reason": "MISSING_PHYSICAL_QUANTITY",
                        "monetary_amount": qty if is_monetary else None,
                        "confidence_score": 0.0,
                        "validated": False,
                    })
                    continue

                carbon_val = adjusted_qty * float(factor_val)

                # Honest data quality: only physical proof is VERIFIED; anything
                # derived from a monetary amount is a MONETARY_ESTIMATE.
                if conv_status == "ESTIMATE" or res_quality == "MONETARY_ESTIMATE":
                    data_quality = "MONETARY_ESTIMATE"
                elif res_quality == "PHYSICAL_PROOF":
                    data_quality = "VERIFIED"
                else:
                    data_quality = res_quality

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
                process_label = _resolve_process_label(g, node_id, succ_id)

                flow_record = {
                    "process": process_label,
                    "resource_name": res_node.label,
                    "scope": res_node.properties.get("scope", 3),
                    "category": res_node.properties.get("abc_post", "Unknown"),
                    "resource_carbon_impact": carbon_val,
                    "resource_unit": "kgCO2e",
                    "input_quantity": adjusted_qty,
                    "input_unit": factor_unit,
                    "factor_name": mapped_factor.label,
                    "factor_value": float(factor_val),
                    "computed_co2": carbon_val,
                    "factor_category": getattr(mapped_factor, 'properties', {}).get('category', "Unknown"),
                    "consumed_ledger_id": _ledger_ref(res_node.properties.get("consumed_ledger_id", "")),
                    "data_quality": data_quality,
                }
                calculated_flows.append(flow_record)

                # Validation Queue: spend-based estimates and low-confidence
                # mappings must be reviewed before being treated as certified.
                if data_quality == "MONETARY_ESTIMATE":
                    trace_entries.append({
                        "node_id": str(node_id),
                        "resource_label": res_node.label,
                        "ef_label": mapped_factor.label,
                        "reason": "MONETARY_ESTIMATE",
                        "computed_co2": carbon_val,
                        "confidence_score": 0.5,
                        "validated": False,
                    })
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
                
    # ----------------------------------------------------------
    # Second pass: surface detected-but-unmapped inputs as MISSING.
    # ----------------------------------------------------------
    # The mapper leaves resources with no compatible factor / no measured
    # quantity unmapped and flags them ``mapping_gap``/quality "MISSING". They
    # have no emission (zero impact, never in the certified total) but must
    # appear in the audit pack and Validation Queue. Resources already handled
    # above (mapped to a factor) or sales/products are skipped.
    already_seen = {f["resource_name"] for f in calculated_flows}
    for node_id, data in g.nodes(data=True):
        if data.get("type") != "ResourceNode":
            continue
        res_node = data.get("data")
        if not res_node:
            continue
        props = getattr(res_node, "properties", {}) or {}
        is_missing = (
            bool(props.get("mapping_gap"))
            or props.get("quality") == "MISSING"
            or props.get("data_quality") == "MISSING"
            or props.get("quality") == "MISSING_PHYSICAL_QUANTITY"
        )
        if not is_missing:
            continue
        # Skip sale/product outputs and anything already recorded.
        if props.get("destination") is not None or str(res_node.label).lower().startswith("vente"):
            continue
        if any(g.nodes[s].get("type") == "EmissionFactorNode" for s in g.successors(node_id)):
            continue
        if res_node.label in already_seen:
            continue
        already_seen.add(res_node.label)
        calculated_flows.append({
            "process": _resolve_process_label(g, node_id, None),
            "resource_name": res_node.label,
            "scope": props.get("scope", 3),
            "category": props.get("abc_post", "Donnée manquante"),
            "resource_carbon_impact": 0.0,
            "resource_unit": "kgCO2e",
            "input_quantity": 0.0,
            "input_unit": "—",
            "factor_name": "—",
            "factor_value": 0.0,
            "computed_co2": 0.0,
            "factor_category": "Donnée manquante",
            "consumed_ledger_id": _ledger_ref(props.get("consumed_ledger_id", "")),
            "data_quality": "MISSING",
        })
        trace_entries.append({
            "node_id": str(node_id),
            "resource_label": res_node.label,
            "ef_label": "—",
            "reason": "MISSING_PHYSICAL_QUANTITY",
            "confidence_score": 0.0,
            "validated": False,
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
    # Buckets: only physical-proof lines are certified; monetary estimates are
    # reported separately and missing lines carry zero impact.
    certified_co2 = sum(f.get("computed_co2", 0) for f in calculated_flows
                        if f.get("data_quality") == "VERIFIED")
    estimate_co2 = sum(f.get("computed_co2", 0) for f in calculated_flows
                       if f.get("data_quality") == "MONETARY_ESTIMATE")
    missing_count = sum(1 for f in calculated_flows if f.get("data_quality") == "MISSING")
    pm.think(f"Total carbon footprint: {total_co2:.1f} kgCO2e")
    logger.info(
        "Buckets — certified(VERIFIED)=%.1f kgCO2e | estimate(MONETARY)=%.1f kgCO2e | missing items=%d",
        certified_co2, estimate_co2, missing_count,
    )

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
                
    # Carbon intensity is computed on the CERTIFIED bilan (physical proofs only),
    # so it is not inflated by spend-based estimates.
    if production_volume and production_volume > 0:
        carbon_intensity = certified_co2 / production_volume
        pm.think(f"Calculated Carbon Intensity (certified): {carbon_intensity:.2f} kgCO2e / tonne")

    # Save audit pack CSV. Intensity and production volume are written in clear
    # on every row (denormalised, constant per run) so the figure is directly
    # readable from the CSV without parsing the JSON output.
    import pandas as pd
    df = pd.DataFrame(calculated_flows)
    df["production_volume_tonnes"] = production_volume if production_volume else ""
    df["carbon_intensity_kgco2e_per_tonne"] = (
        round(carbon_intensity, 4) if carbon_intensity is not None else ""
    )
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
