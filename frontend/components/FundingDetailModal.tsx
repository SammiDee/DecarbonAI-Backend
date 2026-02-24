/**
 * FundingDetailModal — SME-facing full detail overlay for a single grant.
 *
 * Triggered by "Learn More & Apply" on FundingScanner action cards.
 * Shows: full rationale, eligibility criteria, amount, deadline, bookmark, CTA.
 */
"use client";

import { useEffect } from "react";
import {
    X, Banknote, CalendarClock, Leaf, ExternalLink,
    Bookmark, BookmarkCheck, Sparkles, CheckCircle2,
} from "lucide-react";
import { FundingOpportunity } from "@/types/funding";

interface Props {
    opp: FundingOpportunity;
    isBookmarked: boolean;
    onToggleBookmark: () => void;
    onClose: () => void;
}

export function FundingDetailModal({ opp, isBookmarked, onToggleBookmark, onClose }: Props) {
    const matchPct = Math.round(opp.confidence_score * 100);

    // Parse amount string like "€15,000" into a number for display
    const agencySearchUrl = `https://www.google.com/search?q=${encodeURIComponent(opp.agency + " " + opp.name + " subvention")}`;
    const ctaUrl = opp.url || agencySearchUrl;

    // Close on Escape
    useEffect(() => {
        const handleKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
        document.addEventListener("keydown", handleKey);
        return () => document.removeEventListener("keydown", handleKey);
    }, [onClose]);

    return (
        <div
            className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/50 backdrop-blur-sm p-4"
            onClick={onClose}
        >
            <div
                className="bg-white w-full max-w-2xl rounded-2xl shadow-2xl overflow-hidden max-h-[90vh] flex flex-col"
                onClick={e => e.stopPropagation()}
            >
                {/* ── Header ── */}
                <div className="bg-gradient-to-br from-[#6fa574]/15 to-[#cec9b3]/20 p-6 border-b border-[#cec9b3]/60 flex-shrink-0">
                    <div className="flex justify-between items-start gap-4">
                        <div className="flex-1 min-w-0">
                            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#6fa574]/20 text-[#4a7a55] mb-3">
                                <Leaf className="w-3 h-3" />{opp.agency}
                            </span>
                            <h2 className="text-xl font-black text-slate-900 leading-snug">{opp.name}</h2>
                        </div>
                        <div className="flex gap-2 flex-shrink-0">
                            <button
                                onClick={onToggleBookmark}
                                title={isBookmarked ? "Remove bookmark" : "Save for later"}
                                className={`p-2 rounded-xl transition-colors ${isBookmarked ? "bg-[#6fa574] text-white" : "bg-slate-100 hover:bg-[#6fa574]/20 text-slate-500"}`}
                            >
                                {isBookmarked ? <BookmarkCheck className="w-5 h-5" /> : <Bookmark className="w-5 h-5" />}
                            </button>
                            <button onClick={onClose} className="p-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-500 transition-colors">
                                <X className="w-5 h-5" />
                            </button>
                        </div>
                    </div>

                    {/* KPI row */}
                    <div className="flex flex-wrap gap-4 mt-4">
                        {opp.estimated_amount && (
                            <div className="flex items-center gap-2 bg-white/70 rounded-xl px-3 py-2 border border-[#cec9b3]/50">
                                <Banknote className="w-4 h-4 text-[#6fa574]" />
                                <div>
                                    <p className="text-[10px] text-slate-400 font-medium uppercase">Est. Amount</p>
                                    <p className="text-sm font-bold text-slate-900">{opp.estimated_amount}</p>
                                </div>
                            </div>
                        )}
                        <div className="flex items-center gap-2 bg-white/70 rounded-xl px-3 py-2 border border-[#cec9b3]/50">
                            <Sparkles className="w-4 h-4 text-[#6fa574]" />
                            <div>
                                <p className="text-[10px] text-slate-400 font-medium uppercase">AI Match</p>
                                <p className="text-sm font-bold text-slate-900">{matchPct}%</p>
                            </div>
                        </div>
                        {opp.deadline && (
                            <div className="flex items-center gap-2 bg-amber-50 rounded-xl px-3 py-2 border border-amber-200">
                                <CalendarClock className="w-4 h-4 text-amber-600" />
                                <div>
                                    <p className="text-[10px] text-amber-500 font-medium uppercase">Deadline</p>
                                    <p className="text-sm font-bold text-amber-700">
                                        {new Date(opp.deadline).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })}
                                    </p>
                                </div>
                            </div>
                        )}
                    </div>
                </div>

                {/* ── Scrollable body ── */}
                <div className="overflow-y-auto flex-1 p-6 space-y-6">
                    {/* Rationale */}
                    <section>
                        <h3 className="text-xs font-bold uppercase tracking-wide text-slate-400 mb-2 flex items-center gap-1.5">
                            <Sparkles className="w-3.5 h-3.5 text-[#6fa574]" />Why this is relevant for you
                        </h3>
                        <p className="text-slate-700 text-sm leading-relaxed">{opp.rationale}</p>
                    </section>

                    {/* Eligibility */}
                    <section>
                        <h3 className="text-xs font-bold uppercase tracking-wide text-slate-400 mb-2 flex items-center gap-1.5">
                            <CheckCircle2 className="w-3.5 h-3.5 text-[#6fa574]" />Eligibility criteria
                        </h3>
                        <div className="bg-slate-50 rounded-xl p-4 border border-slate-100">
                            <p className="text-slate-700 text-sm leading-relaxed whitespace-pre-line">{opp.eligibility_criteria}</p>
                        </div>
                    </section>

                    {/* Confidence bar */}
                    <section>
                        <h3 className="text-xs font-bold uppercase tracking-wide text-slate-400 mb-2">Match confidence</h3>
                        <div className="flex items-center gap-3">
                            <div className="flex-1 h-2 bg-[#cec9b3]/30 rounded-full overflow-hidden">
                                <div
                                    className="h-full rounded-full transition-all duration-1000"
                                    style={{
                                        width: `${matchPct}%`,
                                        background: matchPct >= 70 ? "#6fa574" : matchPct >= 50 ? "#f59e0b" : "#ef4444",
                                    }}
                                />
                            </div>
                            <span className="text-sm font-bold text-slate-700 w-12 text-right">{matchPct}%</span>
                        </div>
                        <p className="text-xs text-slate-400 mt-1">
                            {matchPct >= 70
                                ? "Strong match — your carbon profile aligns well with this programme."
                                : matchPct >= 50
                                    ? "Moderate match — you may need to collect additional data to qualify."
                                    : "Partial match — speak to your consultant about improving eligibility."}
                        </p>
                    </section>

                    {/* Application Steps */}
                    {opp.application_steps && opp.application_steps.length > 0 && (
                        <section className="mt-4">
                            <h3 className="text-xs font-bold uppercase tracking-wide text-slate-400 mb-4 flex items-center gap-1.5">
                                <CheckCircle2 className="w-3.5 h-3.5 text-[#6fa574]" />Application Steps
                            </h3>
                            <div className="relative border-l-2 border-slate-100 ml-2.5 pl-5 space-y-4">
                                {opp.application_steps.map((step, idx) => (
                                    <div key={idx} className="relative text-sm">
                                        <div className="absolute -left-[29px] top-0 w-4 h-4 rounded-full bg-white border-2 border-[#6fa574] flex items-center justify-center text-[9px] font-bold text-[#6fa574]">
                                            {idx + 1}
                                        </div>
                                        <p className="text-slate-700 leading-snug">{step}</p>
                                    </div>
                                ))}
                            </div>
                        </section>
                    )}

                    {opp.matched_process && (
                        <section>
                            <h3 className="text-xs font-bold uppercase tracking-wide text-slate-400 mb-2">Linked carbon hotspot</h3>
                            <div className="inline-flex items-center gap-2 px-3 py-1.5 bg-red-50 border border-red-100 rounded-lg text-sm font-medium text-red-700">
                                🔥 {opp.matched_process}
                            </div>
                        </section>
                    )}
                </div>

                {/* ── Footer CTA ── */}
                <div className="p-6 border-t border-slate-100 flex gap-3 flex-shrink-0">
                    <button onClick={onClose} className="flex-1 py-3 border border-slate-200 rounded-xl font-medium text-slate-700 hover:bg-slate-50 transition-colors text-sm">
                        Close
                    </button>
                    <a
                        href={ctaUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="flex-2 flex-1 py-3 bg-[#6fa574] hover:bg-[#5c8e62] text-white rounded-xl font-semibold text-sm flex items-center justify-center gap-2 shadow-sm transition-colors"
                    >
                        <ExternalLink className="w-4 h-4" />
                        {opp.url ? "Official Application Page" : "Search This Programme"}
                    </a>
                </div>
            </div>
        </div>
    );
}
