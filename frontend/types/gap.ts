export interface EnergyProposal {
    id: string;
    resource: string;
    quantity: number;
    unit: string;
    uncertainty: string;
    source: string;
    calculation: string;
    custom_ef?: number;
}

export interface SmartProposal {
    context_summary: string;
    proposals: EnergyProposal[];
    confirmation_text?: string;
}

export interface InferredContext {
    production_t: number | null;
    surface_m2: number | null;
    location: string;
    data_sources: string[];
    existing_resources: string[];
}

export interface GapItem {
    process_id: string;
    process_name: string;
    process_key: string;
    severity: "CRITICAL" | "MEDIUM" | "LOW";
    coverage_score: number;
    missing_data_types: string[];
    proposals_count: number;
    inferred_context?: InferredContext;
    smart_proposal?: SmartProposal;
}

export interface GapData {
    total_gaps: number;
    critical_count: number;
    gaps: GapItem[];
}
