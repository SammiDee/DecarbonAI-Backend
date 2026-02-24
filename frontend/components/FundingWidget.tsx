/**
 * FundingWidget — Priority 2: Green Funding Engine
 *
 * Displays funding opportunities identified by the FundingAgent.
 * Fetches from GET /api/funding/{tenant_id}/{client_id}.
 *
 * Design mirrors GapWidget for visual consistency.
 */
"use client";

import { useEffect, useState } from "react";
import { FundingReport, FundingOpportunity } from "@/types/funding";
import { Banknote, ChevronRight, Sparkles, ExternalLink } from "lucide-react";
import { apiFetch, API_URL } from "@/lib/api";

const TENANT_ID = process.env.NEXT_PUBLIC_TENANT_ID || "demo_tenant";
const CLIENT_ID = process.env.NEXT_PUBLIC_CLIENT_ID || "demo_client";

/** Confidence badge colours */
function confidenceBadge(score: number): string {
    if (score >= 0.75) return "bg-green-100 text-green-700";
    if (score >= 0.5) return "bg-amber-100 text-amber-700";
    return "bg-slate-100 text-slate-500";
}

interface FundingDetailModalProps {
    opportunity: FundingOpportunity;
    onClose: () => void;
}

function FundingDetailModal({ opportunity, onClose }: FundingDetailModalProps) {
    return (
        <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm"
            onClick={onClose}
        >
            <div
                className="bg-white rounded-2xl shadow-2xl max-w-lg w-full mx-4 overflow-hidden"
                onClick={(e) => e.stopPropagation()}
            >
                {/* Header */}
                <div className="p-6 border-b border-slate-100 bg-gradient-to-r from-green-50 to-emerald-50">
                    <div className="flex items-start justify-between gap-4">
                        <div className="flex items-center gap-3">
                            <div className="w-10 h-10 rounded-full bg-green-100 flex items-center justify-center">
                                <Banknote className="w-5 h-5 text-green-700" />
                            </div>
                            <div>
                                <h3 className="font-bold text-slate-900 leading-snug">{opportunity.name}</h3>
                                <p className="text-sm text-slate-500">{opportunity.agency}</p>
                            </div>
                        </div>
                        <button
                            onClick={onClose}
                            className="text-slate-400 hover:text-slate-700 transition-colors text-lg font-bold"
                        >
                            ✕
                        </button>
                    </div>
                </div>

                {/* Body */}
                <div className="p-6 space-y-4">
                    {/* Amount */}
                    {opportunity.estimated_amount && (
                        <div className="flex items-center gap-2 text-green-700 font-semibold">
                            <span className="text-lg">💶</span>
                            {opportunity.estimated_amount}
                        </div>
                    )}

                    {/* Matched process */}
                    {opportunity.matched_process && (
                        <div className="text-xs font-medium text-slate-500 uppercase tracking-wide">
                            Hotspot:&nbsp;
                            <span className="text-slate-700 normal-case font-semibold">
                                {opportunity.matched_process}
                            </span>
                        </div>
                    )}

                    {/* Rationale */}
                    <div>
                        <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1 flex items-center gap-1">
                            <Sparkles className="w-3 h-3" /> AI Rationale
                        </p>
                        <p className="text-sm text-slate-700 leading-relaxed">{opportunity.rationale}</p>
                    </div>

                    {/* Eligibility */}
                    <div>
                        <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">
                            Eligibility
                        </p>
                        <p className="text-sm text-slate-600">{opportunity.eligibility_criteria}</p>
                    </div>

                    {/* Score */}
                    <div className="flex items-center gap-2">
                        <div className="flex-1 h-2 bg-slate-100 rounded-full overflow-hidden">
                            <div
                                className="h-full bg-green-500 rounded-full transition-all duration-700"
                                style={{ width: `${Math.round(opportunity.confidence_score * 100)}%` }}
                            />
                        </div>
                        <span className="text-xs font-semibold text-slate-500">
                            {Math.round(opportunity.confidence_score * 100)}% match
                        </span>
                    </div>
                </div>

                {/* Footer */}
                <div className="px-6 pb-6">
                    <button
                        onClick={onClose}
                        className="w-full py-3 bg-slate-900 text-white rounded-xl font-semibold text-sm hover:bg-slate-800 transition-colors"
                    >
                        Close
                    </button>
                </div>
            </div>
        </div>
    );
}

export function FundingWidget() {
    const [data, setData] = useState<FundingReport | null>(null);
    const [selected, setSelected] = useState<FundingOpportunity | null>(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        apiFetch(`${API_URL}/api/funding/${TENANT_ID}/${CLIENT_ID}`)
            .then((res) => {
                if (!res.ok) throw new Error("Funding data not available");
                return res.json();
            })
            .then((json: FundingReport) => {
                setData(json);
                setLoading(false);
            })
            .catch(() => setLoading(false));
    }, []);

    if (loading) {
        return (
            <div className="p-4 bg-slate-50 rounded-xl animate-pulse h-full min-h-[200px]" />
        );
    }

    const opportunities = data?.opportunities ?? [];

    return (
        <>
            {selected && (
                <FundingDetailModal
                    opportunity={selected}
                    onClose={() => setSelected(null)}
                />
            )}

            <div className="bg-card text-slate-900 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800 overflow-hidden flex flex-col h-full">
                {/* Header */}
                <div className="p-4 border-b border-slate-100 bg-gradient-to-r from-green-50/60 to-emerald-50/60 flex justify-between items-center">
                    <h3 className="font-semibold text-slate-900 flex items-center gap-2">
                        <Banknote className="w-5 h-5 text-green-600" />
                        Funding Opportunities
                    </h3>
                    {opportunities.length > 0 && (
                        <span className="px-2 py-1 bg-green-100 text-green-700 text-xs font-bold rounded-full">
                            {opportunities.length} Found
                        </span>
                    )}
                </div>

                {/* List */}
                <div className="flex-1 overflow-y-auto p-2 space-y-2">
                    {opportunities.map((opp) => (
                        <div
                            key={`${opp.id}-${opp.matched_process}`}
                            onClick={() => setSelected(opp)}
                            className="group p-3 rounded-lg border border-transparent hover:border-green-200 hover:bg-green-50/50 transition-all cursor-pointer flex items-center justify-between"
                        >
                            <div className="flex-1 min-w-0">
                                <div className="flex items-center gap-2 mb-1">
                                    <span className="w-2 h-2 rounded-full bg-green-500 flex-shrink-0" />
                                    <span className="font-medium text-sm text-slate-900 truncate">{opp.name}</span>
                                </div>

                                <div className="flex items-center gap-3 text-xs text-slate-500 mt-1">
                                    <span className="bg-green-100 text-green-700 px-1.5 py-0.5 rounded text-[10px] font-medium">
                                        {opp.agency}
                                    </span>
                                    {opp.estimated_amount && (
                                        <span className="truncate">{opp.estimated_amount}</span>
                                    )}
                                </div>

                                {/* Confidence bar */}
                                <div className="w-full h-1 bg-slate-100 rounded-full mt-2 overflow-hidden">
                                    <div
                                        className="h-full bg-green-500 rounded-full transition-all duration-500"
                                        style={{ width: `${Math.round(opp.confidence_score * 100)}%` }}
                                    />
                                </div>
                            </div>

                            <ChevronRight className="w-4 h-4 text-slate-300 group-hover:text-green-600 transition-colors ml-2 flex-shrink-0" />
                        </div>
                    ))}

                    {opportunities.length === 0 && (
                        <div className="p-8 text-center text-slate-400 flex flex-col items-center">
                            <Banknote className="w-12 h-12 mb-2 text-slate-100" />
                            <p className="text-sm">No opportunities yet.</p>
                            <p className="text-xs text-slate-300 mt-1">Run the pipeline to scan for grants.</p>
                        </div>
                    )}
                </div>

                {/* Footer */}
                <div className="p-3 border-t border-slate-100 bg-slate-50/50">
                    <p className="text-center text-xs text-slate-400">
                        {opportunities.length > 0
                            ? `${opportunities.length} subsidies matched by AI — click to explore`
                            : "Upload data and run analysis to find subsidies"}
                    </p>
                </div>
            </div>
        </>
    );
}
