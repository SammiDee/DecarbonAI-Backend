/**
 * ValidationQueue — Priority 3: Consultant Cockpit
 *
 * Displays AI-generated carbon mappings with confidence < 0.85 so consultants
 * can Approve or Edit them before they are locked into the audit trail.
 *
 * Data source: GET /api/graph/visualize → trace_entries (confidence_score < 0.75)
 * Actions:
 *   Approve → PATCH /api/graph/node/{id}  { validated: true }
 *   Edit    → PATCH /api/graph/node/{id}  { ef_label: newValue, validated: true }
 */
"use client";

import { useEffect, useState } from "react";
import { CheckCircle, Pencil, X, ShieldAlert, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { apiFetch, API_URL } from "@/lib/api";

interface TraceEntry {
    node_id: string;
    resource_label: string;
    ef_label: string;
    confidence_score: number;
    reason?: string;
    validated?: boolean;
}

interface EditState {
    nodeId: string;
    currentLabel: string;
    newLabel: string;
}

/** Confidence badge colour */
function confidenceColor(score: number): string {
    if (score >= 0.65) return "bg-amber-100 text-amber-700";
    if (score >= 0.5) return "bg-orange-100 text-orange-700";
    return "bg-red-100 text-red-700";
}

export function ValidationQueue() {
    const router = useRouter();
    const [entries, setEntries] = useState<TraceEntry[]>([]);
    const [loading, setLoading] = useState(true);
    const [editState, setEditState] = useState<EditState | null>(null);
    const [submitting, setSubmitting] = useState<string | null>(null); // nodeId being submitted

    // Fetch low-confidence mappings from the visualize endpoint
    useEffect(() => {
        apiFetch(`${API_URL}/api/graph/visualize`)
            .then(res => { if (!res.ok) throw new Error("No data"); return res.json(); })
            .then(data => {
                // trace_entries may not exist on all backends — graceful fallback
                const raw: TraceEntry[] = data?.trace_entries ?? [];
                const lowConf = raw.filter(e => e.confidence_score < 0.85 && !e.validated);
                setEntries(lowConf);
                setLoading(false);
            })
            .catch(() => setLoading(false));
    }, []);

    const patch = async (nodeId: string, payload: object) => {
        setSubmitting(nodeId);
        try {
            await apiFetch(`${API_URL}/api/graph/node/${nodeId}`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            // Remove from queue on success
            setEntries(prev => prev.filter(e => e.node_id !== nodeId));
            // Trigger layout revalidation as requested
            router.refresh();
        } catch (err) {
            console.error("Validation patch failed:", err);
        } finally {
            setSubmitting(null);
            setEditState(null);
        }
    };

    const handleApprove = (entry: TraceEntry) =>
        patch(entry.node_id, { validated: true });

    const handleEdit = (entry: TraceEntry) =>
        setEditState({ nodeId: entry.node_id, currentLabel: entry.ef_label, newLabel: entry.ef_label });

    const handleEditSubmit = () => {
        if (!editState) return;
        patch(editState.nodeId, { ef_label: editState.newLabel, validated: true });
    };

    // ── Loading skeleton ───────────────────────────────────────────────────────
    if (loading) {
        return (
            <div className="bg-card rounded-xl border border-slate-200 dark:border-slate-800 h-full animate-pulse p-4 space-y-2">
                {[0, 1, 2].map(i => <div key={i} className="h-8 bg-slate-100 rounded-lg" />)}
            </div>
        );
    }

    return (
        <>
            {/* Edit modal */}
            {editState && (
                <div
                    className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm"
                    onClick={() => setEditState(null)}
                >
                    <div
                        className="bg-white rounded-2xl shadow-2xl max-w-md w-full mx-4 p-6"
                        onClick={e => e.stopPropagation()}
                    >
                        <div className="flex justify-between items-center mb-4">
                            <h3 className="font-bold text-slate-900">Modifier le facteur d'émission</h3>
                            <button onClick={() => setEditState(null)} className="text-slate-400 hover:text-slate-700">
                                <X className="w-5 h-5" />
                            </button>
                        </div>
                        <p className="text-xs text-slate-500 mb-3">
                            Remplacez le facteur d'émission suggéré par l'IA pour ce poste.
                        </p>
                        <input
                            className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-[#6fa574]/50 mb-4"
                            value={editState.newLabel}
                            onChange={e => setEditState(prev => prev ? { ...prev, newLabel: e.target.value } : prev)}
                        />
                        <div className="flex gap-3">
                            <button
                                onClick={() => setEditState(null)}
                                className="flex-1 py-2 border border-slate-200 rounded-lg text-sm font-medium hover:bg-slate-50 transition-colors"
                            >
                                Annuler
                            </button>
                            <button
                                onClick={handleEditSubmit}
                                disabled={!editState.newLabel.trim() || submitting === editState.nodeId}
                                className="flex-1 py-2 bg-[#6fa574] text-white rounded-lg text-sm font-semibold hover:bg-[#5c8e62] transition-colors disabled:opacity-50 flex items-center justify-center gap-2"
                            >
                                {submitting === editState.nodeId ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                                Confirmer &amp; Valider
                            </button>
                        </div>
                    </div>
                </div>
            )}

            <div className="bg-card text-slate-900 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800 overflow-hidden flex flex-col h-full">
                {/* Header */}
                <div className="p-4 border-b border-slate-100 bg-gradient-to-r from-amber-50/60 to-orange-50/60 flex justify-between items-center flex-shrink-0">
                    <h3 className="font-semibold text-slate-900 flex items-center gap-2 text-sm">
                        <ShieldAlert className="w-4 h-4 text-amber-600" />
                        File de validation
                    </h3>
                    {entries.length > 0 && (
                        <span className="px-2 py-0.5 bg-amber-100 text-amber-700 text-xs font-bold rounded-full">
                            {entries.length} en attente
                        </span>
                    )}
                </div>

                {/* List */}
                <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
                    {entries.map(entry => {
                        const isMissing = entry.reason === "MISSING_PHYSICAL_QUANTITY";
                        const conf = Math.round((entry.confidence_score ?? 0) * 100);
                        return (
                        <div
                            key={entry.node_id}
                            className={`p-2.5 rounded-lg border transition-all ${isMissing
                                ? "border-dashed border-slate-300 bg-slate-50/60"
                                : "border-transparent hover:border-amber-100 hover:bg-amber-50/30"}`}
                        >
                            <div className="flex items-start justify-between gap-2 mb-1.5">
                                <div className="flex-1 min-w-0">
                                    <p className="text-xs font-semibold text-slate-900 truncate">{entry.resource_label}</p>
                                    <p className="text-[11px] text-slate-500 truncate">
                                        {isMissing ? "Donnée à fournir par l'exploitant (signalée par le GapDetector)" : (entry.ef_label || "—")}
                                    </p>
                                </div>
                                {isMissing ? (
                                    <span className="text-[10px] font-bold px-1.5 py-0.5 rounded flex-shrink-0 bg-slate-200 text-slate-600">
                                        Quantité manquante
                                    </span>
                                ) : (
                                    <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded flex-shrink-0 ${confidenceColor(entry.confidence_score ?? 0)}`}>
                                        {conf}%
                                    </span>
                                )}
                            </div>
                            <div className="flex gap-1.5">
                                {!isMissing && (
                                    <button
                                        onClick={() => handleApprove(entry)}
                                        disabled={submitting === entry.node_id}
                                        className="flex-1 flex items-center justify-center gap-1 py-1 bg-[#6fa574] text-white text-[11px] font-semibold rounded hover:bg-[#5c8e62] transition-colors disabled:opacity-50"
                                    >
                                        {submitting === entry.node_id
                                            ? <Loader2 className="w-3 h-3 animate-spin" />
                                            : <CheckCircle className="w-3 h-3" />}
                                        Valider
                                    </button>
                                )}
                                <button
                                    onClick={() => handleEdit(entry)}
                                    className="flex-1 flex items-center justify-center gap-1 py-1 bg-amber-500 text-white text-[11px] font-semibold rounded hover:bg-amber-600 transition-colors"
                                >
                                    <Pencil className="w-3 h-3" />
                                    {isMissing ? "Saisir la donnée" : "Modifier"}
                                </button>
                            </div>
                        </div>
                        );
                    })}

                    {entries.length === 0 && (
                        <div className="p-6 text-center text-slate-400 flex flex-col items-center">
                            <CheckCircle className="w-10 h-10 mb-2 text-green-200" />
                            <p className="text-sm font-medium text-slate-500">Tous les postes sont validés</p>
                            <p className="text-xs text-slate-300 mt-1">Lancez le pipeline pour générer de nouveaux postes</p>
                        </div>
                    )}
                </div>
            </div>
        </>
    );
}
