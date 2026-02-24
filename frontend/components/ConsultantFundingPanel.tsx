/**
 * ConsultantFundingPanel — Consultant view of the Green Funding Engine.
 *
 * Shows the same funding opportunities as the SME scanner but from a
 * data-collection / technical advisory perspective:
 *   • What data does the consultant need to collect from the client?
 *   • How should they approach getting it?
 *   • Is the dataset complete enough to support this grant application?
 *
 * Data: GET /api/funding/{tenant_id}/{client_id}  (same endpoint as SME)
 */
"use client";

import useSWR from "swr";
import { apiFetch, API_URL } from "@/lib/api";
import { FundingOpportunity, FundingReport } from "@/types/funding";
import {
    ClipboardList, ChevronDown, ChevronUp, CheckCircle2,
    AlertTriangle, Leaf, Banknote, Info
} from "lucide-react";
import { useState } from "react";

const TENANT_ID = process.env.NEXT_PUBLIC_TENANT_ID || "demo_tenant";
const CLIENT_ID = process.env.NEXT_PUBLIC_CLIENT_ID || "demo_client";

const fetcher = (url: string) =>
    apiFetch(url).then(res => { if (!res.ok) throw new Error("unavailable"); return res.json(); });

/** Derive default collection checklist from eligibility criteria text */
function deriveChecklist(opp: FundingOpportunity): string[] {
    // If backend provides a checklist, use it; otherwise derive from eligibility text
    if (opp.collection_checklist?.length) return opp.collection_checklist;

    // Smart defaults based on common keywords in eligibility_criteria
    const ec = opp.eligibility_criteria.toLowerCase();
    const items: string[] = [];
    if (ec.includes("énergi") || ec.includes("energy") || ec.includes("kwh")) items.push("Relevés de consommation énergétique (kWh/an) — fournir par le gestionnaire des installations");
    if (ec.includes("facture") || ec.includes("invoice")) items.push("Factures fournisseurs sur 12 mois — demander au service comptabilité");
    if (ec.includes("transport") || ec.includes("logistique")) items.push("Données logistiques : km parcourus, type de véhicule — demander au responsable supply chain");
    if (ec.includes("certification") || ec.includes("audit")) items.push("Certificats ou audits énergétiques existants — vérifier avec le service HSE");
    if (ec.includes("bilan carbone") || ec.includes("carbon")) items.push("Bilan carbone préexistant (si disponible) — demander au DG ou DSI");
    if (ec.includes("emploi") || ec.includes("salari") || ec.includes("headcount")) items.push("Effectif ETP et masse salariale — demander aux RH");
    if (ec.includes("chiffre d") || ec.includes("revenus") || ec.includes("revenue")) items.push("Chiffre d'affaires dernière année fiscal — demander au CFO");
    if (items.length === 0) items.push("Vérifier les critères d'éligibilité auprès de l'agence : " + opp.agency);
    return items;
}

function StrategyBadge({ score }: { score: number }) {
    if (score >= 0.75) return <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-green-100 text-green-700">Prêt à candidater</span>;
    if (score >= 0.5) return <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-700">Données partielles</span>;
    return <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-red-100 text-red-700">Collecte requise</span>;
}

function FundingRow({ opp, index }: { opp: FundingOpportunity; index: number }) {
    const [expanded, setExpanded] = useState(false);
    const checklist = deriveChecklist(opp);
    const matchPct = Math.round(opp.confidence_score * 100);

    return (
        <div className={`border rounded-xl overflow-hidden transition-all ${opp.confidence_score >= 0.75 ? "border-green-100" : opp.confidence_score >= 0.5 ? "border-amber-100" : "border-red-100"}`}>
            {/* Header row */}
            <button
                className="w-full text-left p-4 flex items-center gap-4 hover:bg-slate-50/80 transition-colors"
                onClick={() => setExpanded(e => !e)}
            >
                <div className="w-7 h-7 rounded-full bg-[#6fa574]/15 flex items-center justify-center flex-shrink-0 text-[#6fa574] text-xs font-bold">
                    {index + 1}
                </div>
                <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-semibold text-slate-900 text-sm truncate">{opp.name}</span>
                        <StrategyBadge score={opp.confidence_score} />
                    </div>
                    <div className="flex items-center gap-3 mt-0.5 text-xs text-slate-500">
                        <span className="flex items-center gap-1"><Leaf className="w-3 h-3 text-[#6fa574]" />{opp.agency}</span>
                        {opp.estimated_amount && <span className="flex items-center gap-1"><Banknote className="w-3 h-3" />{opp.estimated_amount}</span>}
                        <span>{matchPct}% match</span>
                    </div>
                </div>
                {/* Progress bar */}
                <div className="hidden sm:flex items-center gap-2 w-28 flex-shrink-0">
                    <div className="flex-1 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                        <div className="h-full bg-[#6fa574] rounded-full" style={{ width: `${matchPct}%` }} />
                    </div>
                    <span className="text-xs text-slate-400 w-8">{matchPct}%</span>
                </div>
                {expanded ? <ChevronUp className="w-4 h-4 text-slate-400 flex-shrink-0" /> : <ChevronDown className="w-4 h-4 text-slate-400 flex-shrink-0" />}
            </button>

            {/* Expanded panel */}
            {expanded && (
                <div className="border-t border-slate-100 grid sm:grid-cols-2 gap-0 divide-y sm:divide-y-0 sm:divide-x divide-slate-100">
                    {/* Checklist */}
                    <div className="p-4">
                        <h4 className="text-xs font-bold uppercase tracking-wide text-slate-500 mb-3 flex items-center gap-1.5">
                            <ClipboardList className="w-3.5 h-3.5" />Données à collecter chez le client
                        </h4>
                        <ul className="space-y-2">
                            {checklist.map((item, i) => (
                                <li key={i} className="flex items-start gap-2 text-sm text-slate-700">
                                    <CheckCircle2 className="w-4 h-4 text-[#6fa574] mt-0.5 flex-shrink-0" />
                                    <span>{item}</span>
                                </li>
                            ))}
                        </ul>
                    </div>

                    {/* Strategy + eligibility */}
                    <div className="p-4 space-y-4">
                        <div>
                            <h4 className="text-xs font-bold uppercase tracking-wide text-slate-500 mb-2 flex items-center gap-1.5">
                                <Info className="w-3.5 h-3.5" />Critères d'éligibilité
                            </h4>
                            <p className="text-sm text-slate-600 leading-relaxed">{opp.eligibility_criteria}</p>
                        </div>

                        {opp.matched_process && (
                            <div>
                                <h4 className="text-xs font-bold uppercase tracking-wide text-slate-500 mb-1.5 flex items-center gap-1.5">
                                    <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />Point chaud carbone identifié
                                </h4>
                                <div className="inline-flex items-center gap-2 px-3 py-1.5 bg-amber-50 border border-amber-200 rounded-lg text-sm font-medium text-amber-800">
                                    🔥 {opp.matched_process}
                                </div>
                            </div>
                        )}

                        <div>
                            <h4 className="text-xs font-bold uppercase tracking-wide text-slate-500 mb-1.5">Rationale IA</h4>
                            <p className="text-xs text-slate-500 leading-relaxed italic">"{opp.rationale}"</p>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}

export function ConsultantFundingPanel() {
    const { data, error, isLoading } = useSWR<FundingReport>(
        `${API_URL}/api/funding/${TENANT_ID}/${CLIENT_ID}`,
        fetcher,
        { revalidateOnFocus: true, refreshInterval: 120_000 }
    );

    if (isLoading) return (
        <div className="bg-card rounded-xl border border-slate-200 p-6 animate-pulse space-y-3">
            {[0, 1, 2].map(i => <div key={i} className="h-14 bg-slate-100 rounded-xl" />)}
        </div>
    );

    const opportunities = data?.opportunities ?? [];

    return (
        <div className="bg-card rounded-xl border border-slate-200 overflow-hidden">
            {/* Panel header */}
            <div className="p-5 border-b border-slate-100 bg-gradient-to-r from-[#6fa574]/5 to-slate-50 flex items-center justify-between">
                <div>
                    <h2 className="font-bold text-slate-900 flex items-center gap-2">
                        <ClipboardList className="w-5 h-5 text-[#6fa574]" />
                        Funding Intelligence
                    </h2>
                    <p className="text-xs text-slate-500 mt-0.5">
                        Opportunités détectées — données à collecter auprès du client pour déposer un dossier
                    </p>
                </div>
                {opportunities.length > 0 && (
                    <span className="px-3 py-1 bg-[#6fa574]/15 text-[#4a7a55] text-xs font-bold rounded-full">
                        {opportunities.length} opportunités
                    </span>
                )}
            </div>

            {/* List */}
            <div className="p-4 space-y-2">
                {error || !data ? (
                    <div className="p-8 text-center text-slate-400">
                        <ClipboardList className="w-10 h-10 mx-auto mb-2 opacity-30" />
                        <p className="text-sm">Aucune donnée de financement disponible.</p>
                        <p className="text-xs mt-1">Lancez le pipeline d'analyse pour générer des recommandations.</p>
                    </div>
                ) : opportunities.length === 0 ? (
                    <div className="p-8 text-center text-slate-400">
                        <CheckCircle2 className="w-10 h-10 mx-auto mb-2 text-green-200" />
                        <p className="text-sm font-medium">Aucune opportunité détectée pour ce client.</p>
                    </div>
                ) : (
                    opportunities.map((opp, i) => <FundingRow key={`${opp.id}-${i}`} opp={opp} index={i} />)
                )}
            </div>
        </div>
    );
}
