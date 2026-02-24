export interface SankeyNode {
    id: string;
    label: string;
    category: "SOURCE" | "SITE" | "EMISSION";
}

export interface SankeyLink {
    source: string;
    target: string;
    value: number;
    unit?: string;
}

export interface SankeyData {
    nodes: SankeyNode[];
    links: SankeyLink[];
}

export interface ScopeBreakdown {
    label: string;
    value: number;
    children?: ScopeBreakdown[];
}

export interface AuditOutput {
    audit_status: "OK" | "WARNING" | "ERROR";
    sankey_data: SankeyData;
    scope_breakdown: ScopeBreakdown[];
    anomalies: string[];
    production_volume?: number | null;
    carbon_intensity?: number | null;
}

export interface AuditLogItem {
    process: string;
    resource_name: string;
    resource_qty: string | number;
    resource_unit: string;
    factor_name: string;
    factor_value: string | number;
    computed_co2: string | number;
    factor_category: string;
    consumed_ledger_id?: string;
    data_quality?: string;
}
