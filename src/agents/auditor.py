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

def get_conversion_price(resource_label: str) -> float:
    """
    Returns an estimated price per unit for common resources.
    Used to convert EUR values into physical units when the emission factor is physical.
    Values are estimated for the French market (POC context).
    """
    label = resource_label.lower()
    if "gaz" in label: return 0.12 # € / kWh
    if "élec" in label or "elec" in label: return 0.20 # € / kWh
    if "eau" in label: return 4.0 # € / m3
    if "gazole" in label or "gnr" in label: return 1.5 # € / L
    if "carton" in label: return 1500.0 # € / Tonne
    if "film" in label: return 3000.0 # € / Tonne
    if "palettes" in label: return 20.0 # € / unité
    if "terreau" in label: return 50.0 # € / m3
    return 1.0 # Default fallback (1 € = 1 Unit)

def calculate_carbon_and_traverse(graph_wrapper: CarbonGraph) -> List[Dict[str, Any]]:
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
    
    updates_to_apply = []
    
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
                unit = res_node.properties.get('unit', 'unit')
                qty = 0.0
                
                out_edges = g.out_edges(node_id, data=True)
                for u, v, edata in out_edges:
                    if v != succ_id: 
                         qty += edata.get("quantity", 0.0)
                         if unit == 'unit' and 'unit' in edata:
                             unit = edata['unit']

                if qty == 0.0:
                    qty = res_node.properties.get('quantity', 0.0) 
                
                # --- UNIT CONVERSION LOGIC ---
                factor_unit = mapped_factor.properties.get("unit", "").lower()
                factor_val = getattr(mapped_factor, 'factor_value', 0.0)
                if factor_val is None: factor_val = 0.0
                
                # Case: Input is EUR, but EF is physical (e.g., kgCO2e/kWh)
                if unit.lower() in ["eur", "€", "euro"] and "eur" not in factor_unit:
                    price = get_conversion_price(res_node.label)
                    converted_qty = qty / price
                    logger.info(f"🔄 Converting {qty} EUR to {converted_qty:.2f} {factor_unit} for '{res_node.label}' (Price: {price})")
                    carbon_val = converted_qty * float(factor_val)
                else:
                    # Direct multiplication
                    carbon_val = qty * float(factor_val)
                # -----------------------------
                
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
                # A Resource can have neighbors:
                # - Predecessor (ProcessNode -> ResourceNode): Logistique -> Product
                # - Successor (ResourceNode -> ProcessNode): Fertilizer -> Culture
                process_label = "Unknown Process"
                
                # Check neighbors (both directions)
                neighbors = list(g.predecessors(node_id)) + list(g.successors(node_id))
                for neighbor_id in neighbors:
                    # Skip the emission factor itself
                    if neighbor_id == succ_id: continue 
                    
                    neighbor_data = g.nodes[neighbor_id]
                    if neighbor_data.get("type") == "ProcessNode":
                        process_obj = neighbor_data.get("data")
                        process_label = process_obj.label if process_obj else "Unknown"
                        break
                
                flow_record = {
                    "process": process_label,
                    "resource_name": res_node.label,
                    "scope": res_node.properties.get("scope", 3), # Explicitly pass scope
                    "category": res_node.properties.get("abc_post", "Unknown"),
                    "resource_carbon_impact": carbon_val,
                    "resource_unit": "kgCO2e",
                    "factor_name": mapped_factor.label,
                    "computed_co2": carbon_val,
                    "factor_category": getattr(mapped_factor, 'properties', {}).get('category_path', "Unknown")
                }
                calculated_flows.append(flow_record)
                
    logger.info(f"✅ Calculated {len(calculated_flows)} carbon flows.")
    
    # NEW: Apply updates to the graph!
    for update in updates_to_apply:
        g.add_node(update["node"].id, type="CarbonNode", data=update["node"])
        g.add_edge(update["source_id"], update["target_id"], **update["edge"].model_dump(), type="EmitsEdge")
        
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
        import csv
        with open(csv_path, 'w', newline='', encoding='utf-8') as f:
            if carbon_flows:
                writer = csv.DictWriter(f, fieldnames=carbon_flows[0].keys())
                writer.writeheader()
                writer.writerows(carbon_flows)
        logger.info(f"✅ Audit Pack saved to {csv_path}")
    except Exception as e:
        logger.error(f"❌ Failed to save audit pack: {e}")

    # 2. Prepare LLM Call
    llm = ChatVertexAI(model_name=MODEL_NAME, temperature=0, location=LOCATION)
    
    system_prompt = """You are the Auditor Agent. Your goal is to VALIDATE calculated carbon data and STRUCTURE it for the UI.
Input: List of calculated carbon flows.
Output: JSON object matching the `AuditorOutput` schema.

RULES FOR SANKEY GENERATION:
1. Create Nodes for every distinct Source, Process, and the final impact.
2. Assign categories:
   - External resources/suppliers = "SOURCE"
   - Internal sites/vehicles/machines = "SITE"
   - Final Carbon Impact = "EMISSION"
3. Create Links: Source -> Site -> Emission. 
4. IMPORTANT: All link 'value' and resource impact MUST be in kgCO2e.

RULES FOR SCOPE BREAKDOWN:
1. Create a hierarchy for 'scope_breakdown'.
2. Root items SHOULD be "Scope 1", "Scope 2", "Scope 3".
3. Add children to each scope based on the 'category' or 'resource_name'.

RULES FOR VALIDATION:
- If a flow value is suspiciously high (>100t for a single item in a POC), flag as WARNING.
- If total impact is 0, flag as ERROR.

JSON SCHEMA REFERENCE:
{{
  "audit_status": "OK" | "WARNING" | "ERROR",
  "sankey_data": {{ "nodes": [{{"id": "node_id", "label": "Label", "category": "SOURCE"|"SITE"|"EMISSION"}}], "links": [] }},
  "scope_breakdown": [{{"label": "Scope 1", "value": 100, "children": [{{"label": "Combustion", "value": 50}}]}}],
  "anomalies": ["Outlier detected for Gaz", "Missing data for X"]
}}
Ensure strictly valid JSON.
"""

    user_message = f"""Here are the calculated flows:
{json.dumps(carbon_flows, indent=2)}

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
