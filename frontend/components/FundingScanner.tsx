/**
 * FundingScanner — SME Funding Dashboard (Priority 3, Phase 2)
 *
 * Features:
 *   - Sort pills: Most Relevant | Most Money | By Category
 *   - Score de maturité financement gauge (avg confidence of top 3)
 *   - "Learn More & Apply" opens FundingDetailModal
 *   - Bookmark / Save for Later (localStorage)
 *   - How it Works SVG process diagram
 *   - Skeleton loading states
 */
"use client";

import { useState, useMemo } from "react";
import useSWR from "swr";
import { apiFetch, API_URL } from "@/lib/api";
import { FundingOpportunity, FundingReport } from "@/types/funding";
import { FundingDetailModal } from "@/components/FundingDetailModal";
import {
    Banknote, Sparkles, Leaf, TrendingUp, Star, SortAsc,
    Tag, Bookmark, BookmarkCheck, ChevronRight, Info,
} from "lucide-react";

// ── Config ─────────────────────────────────────────────────────────────────────
const TENANT_ID = process.env.NEXT_PUBLIC_TENANT_ID || "demo_tenant";
const CLIENT_ID = process.env.NEXT_PUBLIC_CLIENT_ID || "demo_client";
const BOOKMARKS_KEY = "decarbon_saved_fundings";

const fetcher = (url: string) =>
    apiFetch(url).then(res => { if (!res.ok) throw new Error("unavailable"); return res.json(); });

// ── Helpers ───────────────────────────────────────────────────────────────────
function parseAmount(s: string | null): number {
    if (!s) return 0;
    return parseInt(s.replace(/[^\d]/g, ""), 10) || 0;
}

function useBookmarks() {
    const load = (): Set<string> => {
        try { return new Set(JSON.parse(localStorage.getItem(BOOKMARKS_KEY) || "[]")); }
        catch { return new Set(); }
    };
    const [bookmarks, setBookmarks] = useState<Set<string>>(load);

    const toggle = (id: string) => {
        setBookmarks(prev => {
            const next = new Set(prev);
            next.has(id) ? next.delete(id) : next.add(id);
            try { localStorage.setItem(BOOKMARKS_KEY, JSON.stringify([...next])); } catch { }
            return next;
        });
    };
    return { bookmarks, toggle };
}

// ── Readiness Gauge ────────────────────────────────────────────────────────────
function ReadinessGauge({ opportunities }: { opportunities: FundingOpportunity[] }) {
    const top3 = [...opportunities].sort((a, b) => b.confidence_score - a.confidence_score).slice(0, 3);
    const avg = top3.length ? top3.reduce((s, o) => s + o.confidence_score, 0) / top3.length : 0;
    const pct = Math.round(avg * 100);
    const color = pct >= 70 ? "#6fa574" : pct >= 50 ? "#f59e0b" : "#ef4444";
    const label = pct >= 70 ? "Excellent — vous pouvez déposer vos demandes dès maintenant."
        : pct >= 50 ? "Bon — complétez quelques données pour renforcer votre dossier."
            : "Phase initiale — demandez à votre consultant de compléter l'analyse carbone.";

    // SVG arc calculation (half donut)
    const r = 54, cx = 60, cy = 60;
    const circumference = Math.PI * r; // half circle
    const dash = (pct / 100) * circumference;

    return (
        <div className="bg-white rounded-2xl border border-[#cec9b3]/50 p-6 flex flex-col sm:flex-row items-center gap-6 mb-8">
            {/* Gauge SVG */}
            <div className="relative flex-shrink-0">
                <svg width="120" height="70" viewBox="0 0 120 70">
                    {/* Track */}
                    <path d={`M 6,60 A ${r},${r} 0 0,1 114,60`} fill="none" stroke="#f1f0eb" strokeWidth="10" strokeLinecap="round" />
                    {/* Fill */}
                    <path d={`M 6,60 A ${r},${r} 0 0,1 114,60`} fill="none" stroke={color} strokeWidth="10"
                        strokeLinecap="round" strokeDasharray={`${dash} ${circumference}`}
                        style={{ transition: "stroke-dasharray 1s ease" }} />
                    {/* Value */}
                    <text x={cx} y={56} textAnchor="middle" fill={color} fontWeight="900" fontSize="20">{pct}%</text>
                </svg>
                <p className="text-[10px] text-slate-400 text-center -mt-1">Maturité</p>
            </div>
            <div>
                <p className="font-bold text-slate-900 text-lg">Score de maturité financement</p>
                <p className="text-sm text-slate-600 mt-1 max-w-md">{label}</p>
                <p className="text-xs text-slate-400 mt-2">Basé sur vos {top3.length} meilleures opportunités</p>
            </div>
        </div>
    );
}

// ── How it Works Diagram ───────────────────────────────────────────────────────
function HowItWorksDiagram() {
    const steps = [
        { icon: "📄", label: "Vos documents", sub: "Factures, FEC, PDF" },
        { icon: "🤖", label: "Analyse carbone IA", sub: "Les agents extraient et mappent les émissions" },
        { icon: "🔥", label: "Détection des points chauds", sub: "Identifie les principales sources d'émission" },
        { icon: "🗄️", label: "Base d'aides", sub: "ADEME, BPI, Green Deal UE, ADEC…" },
        { icon: "✨", label: "Correspondance IA", sub: "Le LLM croise points chauds ↔ critères" },
        { icon: "🎯", label: "Vos opportunités", sub: "Cartes classées et personnalisées" },
    ];

    return (
        <div className="bg-white rounded-2xl border border-[#cec9b3]/50 p-6 mt-10">
            <h3 className="font-bold text-slate-900 flex items-center gap-2 mb-1">
                <Info className="w-5 h-5 text-[#6fa574]" />Comment DecarbonAI trouve vos financements
            </h3>
            <p className="text-sm text-slate-500 mb-6">Notre pipeline IA analyse votre empreinte carbone et associe automatiquement votre profil aux aides publiques et privées les plus pertinentes.</p>

            {/* Steps */}
            <div className="relative">
                {/* Connector line (desktop) */}
                <div className="hidden md:block absolute top-8 left-[calc(16.67%/2)] right-[calc(16.67%/2)] h-0.5 bg-gradient-to-r from-[#cec9b3] via-[#6fa574] to-[#cec9b3]" />

                <div className="grid grid-cols-2 md:grid-cols-6 gap-4 relative">
                    {steps.map((step, i) => (
                        <div key={i} className="flex flex-col items-center text-center relative">
                            {/* Node */}
                            <div className="w-16 h-16 rounded-2xl flex items-center justify-center text-2xl mb-2 relative z-10 shadow-sm"
                                style={{ background: i === steps.length - 1 ? "#6fa574" : "white", border: "2px solid " + (i === steps.length - 1 ? "#6fa574" : "#e2e8f0") }}>
                                {step.icon}
                            </div>
                            {/* Arrow between (mobile, show between items) */}
                            {i < steps.length - 1 && (
                                <div className="md:hidden absolute right-[-12px] top-6 text-[#cec9b3] z-20">
                                    <ChevronRight className="w-5 h-5" />
                                </div>
                            )}
                            <p className="text-xs font-bold text-slate-800 leading-snug">{step.label}</p>
                            <p className="text-[10px] text-slate-400 mt-0.5 leading-snug">{step.sub}</p>
                        </div>
                    ))}
                </div>
            </div>

            {/* Fine print */}
            <p className="text-[11px] text-slate-400 mt-5 text-center">
                Bases d'aides mises à jour chaque trimestre. Les scores reposent sur votre graphe carbone actuel et peuvent s'améliorer avec davantage de documents.
            </p>
        </div>
    );
}

// ── Skeleton Card ──────────────────────────────────────────────────────────────
function SkeletonCard() {
    return (
        <div className="rounded-2xl border border-[#cec9b3]/50 bg-white/60 p-6 animate-pulse space-y-3">
            <div className="h-4 w-24 bg-[#cec9b3]/60 rounded-full" />
            <div className="h-5 w-3/4 bg-slate-200 rounded" />
            <div className="h-4 w-1/3 bg-[#cec9b3]/40 rounded" />
            <div className="space-y-2 pt-2">
                <div className="h-3 bg-slate-100 rounded" />
                <div className="h-3 bg-slate-100 rounded w-5/6" />
                <div className="h-3 bg-slate-100 rounded w-4/6" />
            </div>
            <div className="h-10 bg-[#6fa574]/20 rounded-xl mt-2" />
        </div>
    );
}

// ── Sort Pill ─────────────────────────────────────────────────────────────────
type SortMode = "relevant" | "money" | "category";

function SortPills({ mode, onChange }: { mode: SortMode; onChange: (m: SortMode) => void }) {
    const pills: { key: SortMode; icon: React.ElementType; label: string }[] = [
        { key: "relevant", icon: Star, label: "Plus pertinentes" },
        { key: "money", icon: Banknote, label: "Montant le plus élevé" },
        { key: "category", icon: Tag, label: "Par organisme" },
    ];
    return (
        <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs font-medium text-slate-400 flex items-center gap-1">
                <SortAsc className="w-3.5 h-3.5" />Sort by
            </span>
            {pills.map(({ key, icon: Icon, label }) => (
                <button key={key} onClick={() => onChange(key)}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border transition-all ${mode === key ? "bg-[#6fa574] text-white border-[#6fa574] shadow-sm" : "bg-white text-slate-600 border-slate-200 hover:border-[#6fa574]/50"}`}>
                    <Icon className="w-3.5 h-3.5" />{label}
                </button>
            ))}
        </div>
    );
}

// ── Action Card ───────────────────────────────────────────────────────────────
function ActionCard({
    opp, isBookmarked, onBookmark, onOpenDetail
}: {
    opp: FundingOpportunity;
    isBookmarked: boolean;
    onBookmark: () => void;
    onOpenDetail: () => void;
}) {
    const matchPct = Math.round(opp.confidence_score * 100);

    return (
        <article className="group rounded-2xl border border-[#cec9b3]/60 bg-white shadow-sm hover:shadow-lg hover:-translate-y-1 transition-all duration-300 overflow-hidden flex flex-col">
            {/* Agency chip row */}
            <div className="px-5 pt-5 pb-0 flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#6fa574]/15 text-[#4a7a55]">
                    <Leaf className="w-3 h-3" />{opp.agency}
                </span>
                <div className="flex items-center gap-1.5">
                    {opp.estimated_amount && (
                        <span className="text-sm font-bold text-[#4a7a55] flex items-center gap-1">
                            <Banknote className="w-4 h-4" />{opp.estimated_amount}
                        </span>
                    )}
                    <button
                        onClick={onBookmark}
                        title={isBookmarked ? "Retirer des favoris" : "Enregistrer"}
                        className={`p-1.5 rounded-lg transition-colors ${isBookmarked ? "text-[#6fa574] bg-[#6fa574]/10" : "text-slate-300 hover:text-[#6fa574] hover:bg-[#6fa574]/10"}`}
                    >
                        {isBookmarked ? <BookmarkCheck className="w-4 h-4" /> : <Bookmark className="w-4 h-4" />}
                    </button>
                </div>
            </div>

            {/* Title */}
            <div className="px-5 pt-3">
                <h3 className="text-base font-bold text-slate-900 leading-snug group-hover:text-[#4a7a55] transition-colors">
                    {opp.name}
                </h3>
                {opp.matched_process && (
                    <p className="text-xs text-slate-400 mt-1 flex items-center gap-1">
                        <TrendingUp className="w-3 h-3" />Poste lié :
                        <span className="font-semibold text-slate-600 ml-1">{opp.matched_process}</span>
                    </p>
                )}
            </div>

            {/* Rationale */}
            <div className="px-5 pt-3 pb-2 flex-1">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1.5 flex items-center gap-1">
                    <Sparkles className="w-3 h-3 text-[#6fa574]" />Pourquoi cette aide vous correspond
                </p>
                <p className="text-sm text-slate-700 leading-relaxed line-clamp-3">{opp.rationale}</p>
            </div>

            {/* Confidence bar + deadline */}
            <div className="px-5 pb-5 pt-3">
                <div className="flex items-center gap-2 mb-1">
                    <div className="flex-1 h-1.5 bg-[#cec9b3]/30 rounded-full overflow-hidden">
                        <div className="h-full bg-[#6fa574] rounded-full transition-all duration-700" style={{ width: `${matchPct}%` }} />
                    </div>
                    <span className="text-xs font-semibold text-slate-500 w-14 text-right">{matchPct}% de correspondance</span>
                </div>
                {opp.deadline && (
                    <p className="text-[11px] text-amber-600 font-medium mb-3">
                        ⏰ Échéance : {new Date(opp.deadline).toLocaleDateString("fr-FR")}
                    </p>
                )}
                <button
                    onClick={onOpenDetail}
                    className="w-full py-2.5 bg-[#6fa574] hover:bg-[#5c8e62] text-white rounded-xl text-sm font-semibold transition-colors flex items-center justify-center gap-2 shadow-sm mt-3"
                >
                    <Sparkles className="w-4 h-4" />
                    En savoir plus & postuler
                </button>
            </div>
        </article>
    );
}

// ── Main Component ─────────────────────────────────────────────────────────────
export function FundingScanner() {
    const [sortMode, setSortMode] = useState<SortMode>("relevant");
    const [selectedOpp, setSelectedOpp] = useState<FundingOpportunity | null>(null);
    const { bookmarks, toggle } = useBookmarks();

    const { data, error, isLoading } = useSWR<FundingReport>(
        `${API_URL}/api/funding/${TENANT_ID}/${CLIENT_ID}`,
        fetcher,
        { revalidateOnFocus: true, refreshInterval: 60_000 }
    );

    const sortedOpps = useMemo(() => {
        const opps = data?.opportunities ?? [];
        if (sortMode === "relevant") return [...opps].sort((a, b) => b.confidence_score - a.confidence_score);
        if (sortMode === "money") return [...opps].sort((a, b) => parseAmount(b.estimated_amount) - parseAmount(a.estimated_amount));
        // By category → stable sort by agency name
        return [...opps].sort((a, b) => a.agency.localeCompare(b.agency));
    }, [data, sortMode]);

    // Loading
    if (isLoading) return (
        <div className="space-y-8">
            <div className="h-24 bg-white rounded-2xl border border-[#cec9b3]/50 animate-pulse" />
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
                <SkeletonCard /><SkeletonCard /><SkeletonCard />
            </div>
        </div>
    );

    // Empty states
    if (error || !data) return (
        <div className="space-y-8">
            <div className="rounded-2xl border border-[#cec9b3]/50 bg-white/60 p-12 text-center">
                <Banknote className="w-14 h-14 text-[#cec9b3] mx-auto mb-4" />
                <p className="font-semibold text-slate-600">Aucune donnée de financement pour le moment.</p>
                <p className="text-sm text-slate-400 mt-1">Demandez à votre consultant de lancer d'abord le pipeline d'analyse carbone.</p>
            </div>
            <HowItWorksDiagram />
        </div>
    );

    if (data.message && data.total === 0) return (
        <div className="space-y-8">
            <div className="rounded-2xl border border-[#cec9b3]/50 bg-white/60 p-12 text-center">
                <Leaf className="w-14 h-14 text-[#6fa574]/40 mx-auto mb-4" />
                <p className="font-semibold text-slate-600">{data.message}</p>
                <p className="text-sm text-slate-400 mt-1">Une fois vos données carbone analysées, les opportunités identifiées par l'IA apparaîtront ici.</p>
            </div>
            <HowItWorksDiagram />
        </div>
    );

    return (
        <>
            {/* Detail modal */}
            {selectedOpp && (
                <FundingDetailModal
                    opp={selectedOpp}
                    isBookmarked={bookmarks.has(selectedOpp.id)}
                    onToggleBookmark={() => toggle(selectedOpp.id)}
                    onClose={() => setSelectedOpp(null)}
                />
            )}

            <div className="space-y-8">
                {/* SME Narrative Panel */}
                {data.sme_narrative && (
                    <div className="bg-[#6fa574]/10 rounded-2xl p-6 border border-[#6fa574]/30 flex items-start gap-4">
                        <div className="bg-white p-3 rounded-xl shadow-sm text-[#4a7a55]">
                            <Sparkles className="w-6 h-6" />
                        </div>
                        <div>
                            <h3 className="text-lg font-bold text-slate-900 mb-1">Stratégie de financement IA</h3>
                            <p className="text-slate-700 leading-relaxed text-sm">{data.sme_narrative}</p>
                        </div>
                    </div>
                )}

                {/* Readiness gauge */}
                <ReadinessGauge opportunities={sortedOpps} />

                {/* Sort bar + count */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <SortPills mode={sortMode} onChange={setSortMode} />
                    <span className="text-xs text-slate-400">{sortedOpps.length} opportunités identifiées</span>
                </div>

                {/* Cards grid */}
                {sortMode === "category" ? (
                    // Group by agency
                    (() => {
                        const grouped: Record<string, FundingOpportunity[]> = {};
                        sortedOpps.forEach(o => { (grouped[o.agency] ||= []).push(o); });
                        return Object.entries(grouped).map(([agency, opps]) => (
                            <div key={agency}>
                                <h3 className="font-semibold text-slate-700 text-sm mb-3 flex items-center gap-2">
                                    <Leaf className="w-4 h-4 text-[#6fa574]" />{agency}
                                    <span className="text-slate-300 text-xs">({opps.length})</span>
                                </h3>
                                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
                                    {opps.map((opp, i) => (
                                        <ActionCard key={`${opp.id}_${i}`} opp={opp}
                                            isBookmarked={bookmarks.has(opp.id)}
                                            onBookmark={() => toggle(opp.id)}
                                            onOpenDetail={() => setSelectedOpp(opp)} />
                                    ))}
                                </div>
                            </div>
                        ));
                    })()
                ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
                        {sortedOpps.map((opp, i) => (
                            <ActionCard key={`${opp.id}_${i}`} opp={opp}
                                isBookmarked={bookmarks.has(opp.id)}
                                onBookmark={() => toggle(opp.id)}
                                onOpenDetail={() => setSelectedOpp(opp)} />
                        ))}
                    </div>
                )}

                {/* How it works */}
                <HowItWorksDiagram />
            </div>
        </>
    );
}
