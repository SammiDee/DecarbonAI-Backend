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
from src.domain.graph_schema import ResourceNode, EmissionFactorNode, CarbonNode, EmitsEdge
from src.domain.viz_schemas import AuditorOutput, AuditStatus

# Setup Logger
logger = logging.getLogger(__name__)

# --- Configuration ---
MODEL_NAME = "gemini-2.5-flash"
LOCATION = "europe-west9"

# --- Unit Conversion Constants ---
# NPK Fertilizer nitrogen content (typical values)
NPK_NITROGEN_CONTENT = {
    "15-15-15": 0.15,  # 15% nitrogen
    "20-20-20": 0.20,
    "10-10-10": 0.10,
    "17-17-17": 0.17,
    "npk": 0.15,  # Default assumption
}


def _apply_unit_conversion(quantity: float, resource_unit: str, factor_unit: str, resource_label: str) -> float:
    """
    Apply unit conversions to ensure quantity matches factor unit.
    
    Handles:
    - EUR → k€ (keuro) conversion for monetary factors
    - kg → tonne conversion for mass factors  
    - Fertilizer NPK → N (nitrogen) conversion (special case)
    
    Returns adjusted quantity ready for multiplication with factor.
    """
    adjusted_qty = quantity
    resource_unit_lower = resource_unit.lower()
    factor_unit_lower = factor_unit.lower()
    resource_label_lower = resource_label.lower()
    
    # SPECIAL CASE: Fertilizer NPK → Nitrogen conversion
    # Must be checked FIRST as it overrides standard mass conversion
    # Factor unit contains "tonne de N" or "kg d'azote"
    if "tonne de n" in factor_unit_lower or "azote" in factor_unit_lower:
        # Detect NPK type from resource label
        n_content = 0.15  # Default 15% nitrogen
        
        for npk_pattern, content in NPK_NITROGEN_CONTENT.items():
            if npk_pattern in resource_label_lower:
                n_content = content
                break
        
        # Convert total fertilizer weight to nitrogen weight
        # Formula: kg_fertilizer × %N / 1000 = tonne de N
        if resource_unit_lower == "kg":
            nitrogen_tonnes = (quantity * n_content) / 1000.0
        elif resource_unit_lower in ["t", "tonne", "tonnes"]:
            nitrogen_tonnes = quantity * n_content
        else:
            nitrogen_tonnes = (quantity * n_content) / 1000.0  # Assume kg
        
        logger.info(f"   🌱 Fertilizer conversion: {quantity:.2f} {resource_unit} NPK (N={n_content*100:.0f}%) → {nitrogen_tonnes:.4f} tonne de N")
        return nitrogen_tonnes
    
    # 1. Monetary conversion: EUR → keuro
    # Factor unit: "kgCO2e/keuro (2023) HT" but resource is in EUR
    if "keuro" in factor_unit_lower and resource_unit_lower in ["eur", "euro", "euros", "€"]:
        adjusted_qty = quantity / 1000.0  # Convert EUR to k€
        logger.info(f"   💱 Currency conversion: {quantity:.2f} EUR → {adjusted_qty:.4f} k€")
        return adjusted_qty
    
    # 2. Mass conversion: kg → tonne (for non-fertilizer items)
    if "tonne" in factor_unit_lower and resource_unit_lower == "kg":
        adjusted_qty = quantity / 1000.0  # Convert kg to tonnes
        logger.info(f"   ⚖️ Mass conversion: {quantity:.2f} kg → {adjusted_qty:.4f} tonnes")
        return adjusted_qty
    
    return adjusted_qty


def calculate_carbon_and_traverse(graph_wrapper: CarbonGraph) -> List[Dict[str, Any]]:
    """
    Traverses the graph to find Resource -> MappedTo -> Factor.
    Computes Carbon value.
    Creates CarbonNode and EmitsEdge.
    Returns a flat list of flows for the LLM to process.
    """
    logger.info("📐 Auditor: Starting Graph Traversal & Calculation...")
    
    calculated_flows = []
    
    # 1. Get all ResourceNodes
    # We iterate over nodes and check type. 
    # Graph wrapper doesn't expose list_nodes easily by type, so we use helper or accessing internal graph.
    # Ideally CarbonGraph should have 'get_unmapped_resources' but here we need 'get_mapped_resources'.
    
    # Let's iterate efficiently.
    # Let's iterate efficiently.
    import networkx as nx
    if isinstance(graph_wrapper, nx.DiGraph):
        g = graph_wrapper
    else:
        g = graph_wrapper.graph
    
    # Store updates to avoid concurrent modification
    updates_to_apply = []
    
    for node_id, data in g.nodes(data=True):
        if data.get("type") == "ResourceNode":
            # Correctly extract the stored object
            res_node: ResourceNode = data.get("data")
            if not res_node: continue
            
            # Check mappings
            # Direction: Resource --MAPPED_TO--> EmissionFactor
            # We look for successors of type EmissionFactorNode
            successors = list(g.successors(node_id))
            mapped_factor: Optional[EmissionFactorNode] = None
            
            for succ_id in successors:
                succ_data = g.nodes[succ_id]
                if succ_data.get("type") == "EmissionFactorNode":
                    # Found it
                    mapped_factor = succ_data.get("data")
                    break
            
            if mapped_factor:
                # 2. Compute Carbon
                # Value = Quantity * Factor_Value
                # Note: ADEME factors are often unit-dependent. 
                # We assume Modeler/Mapper ensured units are roughly compatible or we rely on 'unit' string.
                # Ideally we need a unit conversion factor. For POC, we assume 1:1 if units names match roughly.
                
                # Check quantity
                # ResourceNode schema does not have 'quantity' field. It's stored in 'properties' or computed from flows.
                # For POC, Modeler stores quantity on the EDGE (FlowEdge) from Resource to Process.
                # We need to sum up all outgoing flows to get total consumption of this resource.
                
                # Initialize unit from node properties (default 'unit')
                unit = res_node.properties.get('unit', 'unit')
                qty = 0.0
                
                out_edges = g.out_edges(node_id, data=True)
                for u, v, edata in out_edges:
                    # Check if it's a flow edge (optional, but good practice)
                    # We assume any outgoing edge from Resource (except to EF) is a consumption flow
                    if v != succ_id: # Don't count the edge to the EmissionFactor!
                         qty += edata.get("quantity", 0.0)
                         # Also capture unit from edge if still default
                         if unit == 'unit' and 'unit' in edata:
                             unit = edata['unit']

                # Fallback to properties if no flows (unlikely for well-formed graph)
                if qty == 0.0:
                    qty = res_node.properties.get('quantity', 0.0) 

                
                # Factor value is tricky. ADEME gives a 'value' field implicitly? 
                # In EmissionFactorNode schema, we don't have 'value' explicitly stored in properties? 
                # Nope, we defined it as 'factor_value' explicitly in the schema.
                
                factor_val = getattr(mapped_factor, 'factor_value', 0.0)
                if factor_val is None: factor_val = 0.0 # Safety
                
                # Get factor unit for conversion logic
                factor_unit = getattr(mapped_factor, 'properties', {}).get('unit', '')
                
                # Apply unit conversions before calculation
                adjusted_qty = _apply_unit_conversion(qty, unit, factor_unit, res_node.label)
                
                carbon_val = adjusted_qty * float(factor_val)
                
                # 3. Create Carbon Node
                # "Carbon from {Resource}"
                c_node_id = str(uuid4())
                c_node = CarbonNode(
                    id=UUID(c_node_id), # Ensure UUID object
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
                # We need context: Where did this come from? (Process)
                # Resource should have predecessors (ProcessNode).
                predecessors = list(g.predecessors(node_id))
                process_label = "Unknown Process"
                for pred_id in predecessors:
                    pred_data = g.nodes[pred_id]
                    if pred_data.get("type") == "ProcessNode":
                        process_obj = pred_data.get("data")
                        process_label = process_obj.label if process_obj else "Unknown"
                        break
                
                flow_record = {
                    "process": process_label,
                    "resource_name": res_node.label,
                    "resource_qty": qty,
                    "resource_unit": unit,
                    "factor_name": mapped_factor.label,
                    "factor_value": factor_val,
                    "computed_co2": carbon_val,
                    "factor_category": getattr(mapped_factor, 'properties', {}).get('category_path', "Unknown")
                }
                calculated_flows.append(flow_record)
                
    logger.info(f"✅ Calculated {len(calculated_flows)} carbon flows.")
    return calculated_flows

def run_auditor_agent(state: AgentState) -> AgentState:
    """
    1. Reads Graph.
    2. Computes Emissions.
    3. Prompts LLM to structure data for UI.
    4. Updates State.
    """
    logger.info("🤖 calling Auditor Agent...")
    
    # 0. Load Graph
    graph_wrapper = state.get("graph_snapshot")
    if not graph_wrapper:
        logger.error("❌ No graph found in state!")
        return state

    # 1. Calculation Logic (Python side)
    carbon_flows = calculate_carbon_and_traverse(graph_wrapper)
    
    if not carbon_flows:
        logger.warning("⚠️ No mapped flows found. Skipping Audit.")
        return state

    # --- NEW: Generate Audit Pack CSV ---
    try:
        csv_path = "data/audit_pack.csv"
        # Ensure directory exists? (Assuming data/ exists as per context)
        # Write to CSV
        import csv
        with open(csv_path, 'w', newline='', encoding='utf-8') as f:
            if carbon_flows:
                writer = csv.DictWriter(f, fieldnames=carbon_flows[0].keys())
                writer.writeheader()
                writer.writerows(carbon_flows)
        logger.info(f"✅ Audit Pack saved to {csv_path}")
    except Exception as e:
        logger.error(f"❌ Failed to save audit pack: {e}")
    # ------------------------------------

    # 2. Prepare LLM Call
    llm = ChatVertexAI(model_name=MODEL_NAME, temperature=0, location=LOCATION)
    
    system_prompt = """You are the Auditor Agent. Your goal is to VALIDATE calculated carbon data and STRUCTURE it for the UI.
Input: List of calculated carbon flows.
Output: JSON object matching the `AuditorOutput` schema.

RULES FOR SANKEY GENERATION:
1. Create Nodes for every distinct Source, Process, and Scope.
2. Assign categories:
   - External resources/suppliers = "SOURCE"
   - Internal sites/vehicles/machines = "SITE"
   - Final Carbon Impact (Scope 1, 2, 3) = "EMISSION"
3. Create Links: Source -> Site -> Emission. Ensure flow conservation (mass balance).

RULES FOR VALIDATION:
- If a flow is missing units, flag as ERROR.
- If value is statistical outlier (>50% deviation), flag as WARNING.

JSON SCHEMA REFERENCE:
{{
  "audit_status": "OK" | "WARNING" | "ERROR",
  "sankey_data": {{ "nodes": [{{"id": "node_id", "label": "Label", "category": "SOURCE"|"SITE"|"EMISSION"}}], "links": [] }},
  "scope_breakdown": [{{"label": "Scope 1", "value": 100, "children": []}}],
  "anomalies": ["Error message 1", "Warning message 2"]
}}
Ensure strictly valid JSON.
The 'anomalies' field MUST be a list of strings, not objects.
"""

    user_message = f"""Here are the calculated flows:
{{json.dumps(carbon_flows, indent=2)}}

Please generate the AuditorOutput JSON.
"""
    # Note: user_message is an f-string, so {json.dumps...} is evaluated by Python.
    # The result string is passed to ChatPromptTemplate.
    # IF the result string contains braces (it does, JSON), do we need to escape them for LangChain?
    # Yes, if we pass it as a template string.
    # BUT here we are passing (("system", sys), ("user", user_message)).
    # If using `ChatPromptTemplate.from_messages`, it treats inputs as templates.
    # So the JSON content in `user_message` will be interpreted as variables if it has braces.
    # Safer: Use `("user", "{input_json}")` and pass json as variable.


    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("user", "Here are the calculated flows:\n{input_json}\n\nPlease generate the AuditorOutput JSON.")
    ])
    
    chain = prompt | llm | JsonOutputParser(pydantic_object=AuditorOutput)
    
    try:
        logger.info("⏳ Invoking LLM for Structure & Validation...")
        result = chain.invoke({"input_json": json.dumps(carbon_flows, indent=2)})
        
        # 3. Validate with Pydantic
        # JsonOutputParser returns a Dict. We validate it manually to be safe.
        auditor_output = AuditorOutput(**result)
        
        logger.info(f"✅ Audit Complete. Status: {auditor_output.audit_status}")
        
        # 4. Update State
        state["viz_ready_data"] = auditor_output.model_dump()
        
    except Exception as e:
        logger.error(f"❌ Auditor LLM Failed: {e}")
        # Build a fallback error output
        fallback = AuditorOutput(
            audit_status=AuditStatus.ERROR,
            sankey_data={"nodes": [], "links": []},
            scope_breakdown=[],
            anomalies=[str(e)]
        )
        state["viz_ready_data"] = fallback.model_dump()

    return state
