import logging
import json
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

# LangChain / Vertex AI
from langchain_google_vertexai import ChatVertexAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

from src.core.state import AgentState
from src.domain.viz_schemas import AuditorOutput

# Setup Logger
logger = logging.getLogger(__name__)

# --- Configuration ---
# User requested "gemini-1.5-pro" but it is unavailable in europe-west9.
# Falling back to "gemini-2.5-flash" which is verified working.
MODEL_NAME = "gemini-2.5-flash" 
LOCATION = "europe-west9"

# --- Output Schema ---
class AnalysisOutput(BaseModel):
    answer: str = Field(description="The natural language answer to the user's question.")
    suggested_viz: Optional[str] = Field(None, description="ID of a visualization to show (e.g., 'scope_breakdown', 'sankey').")

def _summarize_data_context(viz_data: Dict[str, Any]) -> str:
    """
    Converts the structured AuditorOutput into a text summary for the LLM.
    Focuses on Scope Breakdown and Anomalies.
    """
    summary_lines = []
    
    # 1. Status
    audit_status = viz_data.get("audit_status", "UNKNOWN")
    summary_lines.append(f"Audit Status: {audit_status}")
    
    # 2. Anomalies
    anomalies = viz_data.get("anomalies", [])
    if anomalies:
        summary_lines.append(f"Detected Anomalies: {', '.join(anomalies)}")
    else:
        summary_lines.append("No data anomalies detected.")
        
    # 3. Scopes Summary (Recursive)
    scopes = viz_data.get("scope_breakdown", [])
    
    def _recurse_scopes(items: List[Dict], depth=0):
        indent = "  " * depth
        for item in items:
            val = item.get("value", 0)
            label = item.get("label", "Unknown")
            summary_lines.append(f"{indent}- {label}: {val:.2f} kgCO2e")
            children = item.get("children", [])
            if children:
                _recurse_scopes(children, depth + 1)
                
    if scopes:
        summary_lines.append("Carbon Scope Breakdown:")
        _recurse_scopes(scopes)
    else:
        summary_lines.append("No scope breakdown available.")
        
    return "\n".join(summary_lines)

def run_analyst_agent(state: AgentState, user_query: str) -> Dict[str, Any]:
    """
    Answers a user question based on the Auditor's results.
    """
    logger.info(f"🧠 Analyst received query: '{user_query}'")
    
    # 1. Get Context
    viz_data = state.get("viz_ready_data")
    if not viz_data:
        return {
            "answer": "I cannot answer yet because the carbon audit has not been computed (no data available).",
            "suggested_viz": None
        }
        
    # 2. Prepare Context String
    data_context = _summarize_data_context(viz_data)
    
    # 3. LLM Setup
    llm = ChatVertexAI(model_name=MODEL_NAME, temperature=0.2, location=LOCATION)
    
    system_prompt = """You are an Expert ESG Analyst for 'DecarbonAI'. 
Your goal is to answer user questions about their Carbon Audit based ONLY on the provided data context.

ROLE & TONE:
- Professional, data-driven, yet helpful and concise.
- If the user asks for advice, base it on the high-emission areas in the data.
- NEVER invent numbers. If the data is not in the context, state clearly "I don't have that information".

OUTPUT FORMAT:
Return a JSON object with:
- "answer": text response.
- "suggested_viz": optional, one of ["sankey", "scope_breakdown", "action_cards"] if relevant.
"""

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("user", "DATA CONTEXT:\n{context}\n\nUSER QUESTION: {question}")
    ])
    
    chain = prompt | llm | JsonOutputParser(pydantic_object=AnalysisOutput)
    
    try:
        logger.info("⏳ Analyst analyzing data...")
        result = chain.invoke({
            "context": data_context,
            "question": user_query
        })
        return result
        
    except Exception as e:
        logger.error(f"❌ Analyst LLM Failed: {e}")
        return {
            "answer": "I encountered an error while analyzing the data. Please try again.",
            "suggested_viz": None
        }

# --- Quick Test Block ---
if __name__ == "__main__":
    # Mock State with AuditorOutput
    mock_data = {
        "audit_status": "OK",
        "anomalies": [],
        "scope_breakdown": [
            {
                "label": "Scope 1", "value": 1200.5, 
                "children": [
                    {"label": "Combustion - Gaz", "value": 1000.0},
                    {"label": "Flotte Véhicules", "value": 200.5}
                ]
            },
            {
                "label": "Scope 2", "value": 300.0,
                "children": [{"label": "Electricité", "value": 300.0}]
            }
        ],
        "sankey_data": {"nodes": [], "links": []} # Irrelevant for text summary
    }
    
    test_state = {"viz_ready_data": mock_data}
    query = "What is my biggest emission source and what should I do?"
    
    print(f"🔹 Query: {query}")
    response = run_analyst_agent(test_state, query)
    print(f"🔹 Response: {json.dumps(response, indent=2)}")
