/**
 * TypeScript types for the Funding Scanner (Priority 2: Green Funding Engine).
 *
 * These mirror the `FundingOpportunity` Pydantic model on the backend
 * (src/domain/models.py) and the API response shape of
 * GET /api/funding/{tenant_id}/{client_id}.
 */

export interface FundingOpportunity {
    id: string;
    name: string;
    agency: string;
    estimated_amount: string | null;
    eligibility_criteria: string;
    rationale: string;
    confidence_score: number;
    matched_process: string | null;
    /** Official programme URL, if available from the backend */
    url?: string | null;
    /** Application deadline (ISO date string), if available */
    deadline?: string | null;
    /** Steps to apply */
    application_steps?: string[] | null;
    /** Data-collection checklist items for consultants */
    collection_checklist?: string[] | null;
}


export interface FundingReport {
    tenant_id: string;
    client_id: string;
    graph_id: string;
    total: number;
    opportunities: FundingOpportunity[];
    sme_narrative?: string | null;
    /** Present when no pipeline run exists yet. */
    message?: string;
}
