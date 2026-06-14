"use client";

import { useEffect, useState } from "react";
import { GapData, GapItem } from "@/types/gap";
import { AlertCircle, ChevronRight, CheckCircle2 } from "lucide-react";
import { apiFetch, API_URL } from "@/lib/api";

interface GapWidgetProps {
    onGapClick?: (gap: GapItem) => void;
}

export function GapWidget({ onGapClick }: GapWidgetProps) {
    const [data, setData] = useState<GapData | null>(null);

    useEffect(() => {
        apiFetch(`${API_URL}/api/gaps`)
            .then((res) => {
                if (!res.ok) throw new Error("Gaps not available");
                return res.json();
            })
            .then(setData)
            .catch(console.error);
    }, []);

    if (!data) return <div className="p-4 bg-slate-50 rounded-xl animate-pulse h-64"></div>;

    const criticalGaps = data.gaps.filter((g) => g.severity === "CRITICAL");
    const otherGaps = data.gaps.filter((g) => g.severity !== "CRITICAL");

    return (
        <div className="bg-card text-slate-900 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800 overflow-hidden flex flex-col h-full">
            {/* Header */}
            <div className="p-4 border-b border-slate-100 bg-slate-50/50 flex justify-between items-center">
                <h3 className="font-semibold text-slate-900 flex items-center gap-2">
                    <AlertCircle className="w-5 h-5 text-indigo-600" />
                    Données manquantes
                </h3>
                {criticalGaps.length > 0 && (
                    <span className="px-2 py-1 bg-red-100 text-red-700 text-xs font-bold rounded-full">
                        {criticalGaps.length} critique(s)
                    </span>
                )}
            </div>

            {/* List */}
            <div className="flex-1 overflow-y-auto p-2 space-y-2">
                {data.gaps.map((gap) => (
                    <div
                        key={gap.process_id}
                        onClick={() => onGapClick?.(gap)}
                        className="group p-3 rounded-lg border border-transparent hover:border-slate-200 hover:bg-slate-50 transition-all cursor-pointer flex items-center justify-between"
                    >
                        <div className="flex-1">
                            <div className="flex items-center gap-2 mb-1">
                                {gap.severity === "CRITICAL" ? (
                                    <div className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
                                ) : (
                                    <div className="w-2 h-2 rounded-full bg-amber-400" />
                                )}
                                <span className="font-medium text-sm text-slate-900">
                                    {gap.process_name}
                                </span>
                            </div>

                            <div className="flex items-center gap-4 text-xs text-slate-500">
                                <div className="flex gap-1">
                                    {gap.missing_data_types.map((t, idx) => (
                                        <span key={`${t}-${idx}`} className="bg-slate-100 px-1.5 py-0.5 rounded text-[10px] font-medium tracking-wide">
                                            {t}
                                        </span>
                                    ))}
                                </div>
                                <span>• {gap.proposals_count} propositions IA</span>
                            </div>

                            {/* Mini Progress Bar */}
                            <div className="w-full h-1 bg-slate-100 rounded-full mt-2 overflow-hidden">
                                <div
                                    className={`h-full rounded-full transition-all duration-500 ${gap.coverage_score === 0 ? 'bg-red-400' : 'bg-green-500'}`}
                                    style={{ width: `${Math.max(5, gap.coverage_score * 100)}%` }}
                                />
                            </div>
                        </div>

                        <ChevronRight className="w-4 h-4 text-slate-300 group-hover:text-slate-600 transition-colors" />
                    </div>
                ))}

                {data.gaps.length === 0 && (
                    <div className="p-8 text-center text-slate-400 flex flex-col items-center">
                        <CheckCircle2 className="w-12 h-12 mb-2 text-green-100" />
                        <p>Toutes les données sont complètes !</p>
                    </div>
                )}
            </div>

            {/* Footer Action */}
            <div className="p-3 border-t border-slate-100 bg-slate-50/50">
                <button className="w-full py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg transition-colors shadow-sm">
                    Résoudre tous les manques
                </button>
            </div>
        </div>
    );
}
