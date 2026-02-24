from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

# --- Enums ---

class SankeyCategory(str, Enum):
    SOURCE = "SOURCE"     # Inputs, Suppliers, Raw Materials
    SITE = "SITE"         # Internal sites, machinery, vehicles
    EMISSION = "EMISSION" # Scopes, CO2 outputs

class AuditStatus(str, Enum):
    OK = "OK"
    WARNING = "WARNING"
    ERROR = "ERROR"

# --- Sankey Models ---

class SankeyNode(BaseModel):
    id: str = Field(description="Unique identifier for the node")
    label: str = Field(description="Human-readable label")
    category: SankeyCategory = Field(description="Visual category for coloring/grouping")
    color: Optional[str] = Field(None, description="Hex color code (optional preference)")

class SankeyLink(BaseModel):
    source: str = Field(description="ID of the source node")
    target: str = Field(description="ID of the target node")
    value: float = Field(description="Flow volume (CO2e)")
    unit: str = Field(default="kgCO2e", description="Unit of the flow")
    tooltip: Optional[str] = Field(None, description="Hover text details")

class SankeyData(BaseModel):
    nodes: List[SankeyNode]
    links: List[SankeyLink]

# --- Drill-down / Scope Models ---

class ScopeItem(BaseModel):
    label: str = Field(description="Label (e.g., 'Scope 1', 'Combustion')")
    value: float = Field(description="Total CO2e value")
    children: List['ScopeItem'] = Field(default_factory=list, description="Sub-categories")
    description: Optional[str] = Field(None, description="Contextual info")

# Resolve forward reference for recursive model
ScopeItem.model_rebuild()

# --- Top Level Output ---

class AuditorOutput(BaseModel):
    audit_status: AuditStatus = Field(description="Global status of the calculation")
    sankey_data: SankeyData = Field(description="Data for the Sankey Diagram")
    scope_breakdown: List[ScopeItem] = Field(description="Hierarchical breakdown by Scope")
    production_volume: Optional[float] = Field(default=None, description="Total production volume (Functional Unit)")
    carbon_intensity: Optional[float] = Field(default=None, description="kgCO2e per unit produced")
    anomalies: List[str] = Field(default_factory=list, description="List of data validation issues found")
    trace_entries: List[Dict[str, Any]] = Field(default_factory=list, description="List of entries for the validation queue (low confidence mappings)")
    raw_calculated_flows: List[Dict[str, Any]] = Field(default_factory=list, description="Flat list of calculated flows for PDF generation")
