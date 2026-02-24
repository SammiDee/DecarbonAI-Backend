"use client";

import { GapItem, EnergyProposal } from "@/types/gap";
import { X, Lightbulb, MapPin, Check, Edit2, Upload, Ban, Info, Loader2 } from "lucide-react";
import { useState } from "react";

interface GapResolutionModalProps {
    gap: GapItem;
    onClose: () => void;
    onResolve: (proposals: EnergyProposal[]) => void;
}

export function GapResolutionModal({ gap, onClose, onResolve }: GapResolutionModalProps) {
    const [isEditing, setIsEditing] = useState(false);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [proposals, setProposals] = useState<EnergyProposal[]>(
        gap.smart_proposal?.proposals || []
    );

    const handleConfirm = async () => {
        setIsSubmitting(true);
        try {
            await Promise.resolve(onResolve(proposals));
        } finally {
            // Leave it spinning until the modal is closed by the parent, or if it fails, reset
            // Usually the parent unmounts this component upon success
        }
    };

    const handleProposalChange = (index: number, field: keyof EnergyProposal, value: any) => {
        const newProposals = [...proposals];
        newProposals[index] = { ...newProposals[index], [field]: value };
        setProposals(newProposals);
    };

    const handleAddProposal = () => {
        setProposals([
            ...proposals,
            {
                id: `manual-${Date.now()}`,
                resource: "",
                quantity: 0,
                unit: "kg",
                calculation: "Estimation manuelle par l'expert",
                source: "Saisie Utilisateur",
                uncertainty: "Expert",
                custom_ef: undefined,
            }
        ]);
        setIsEditing(true);
    };

    return (
        <div className="fixed inset-0 z-[100] flex items-center justify-end sm:justify-center bg-black/40 backdrop-blur-sm p-4 animate-in fade-in duration-200">
            <div className="bg-white dark:bg-slate-900 w-full max-w-2xl h-[90vh] rounded-2xl shadow-2xl flex flex-col overflow-hidden animate-in slide-in-from-bottom-8 duration-300 border border-slate-200 dark:border-slate-800">

                {/* Header */}
                <div className="p-6 border-b border-slate-100 flex justify-between items-start bg-slate-50/50">
                    <div>
                        <div className="flex items-center gap-2 mb-1">
                            <span className="text-xs font-bold text-slate-500 uppercase tracking-wider">Gap Resolution</span>
                            {gap.severity === "CRITICAL" && (
                                <span className="bg-red-100 text-red-700 text-[10px] px-2 py-0.5 rounded-full font-bold">CRITICAL</span>
                            )}
                        </div>
                        <h2 className="text-2xl font-bold text-slate-900 dark:text-white">{gap.process_name}</h2>
                    </div>
                    <button onClick={onClose} className="p-2 hover:bg-slate-200 rounded-full transition-colors">
                        <X className="w-5 h-5 text-slate-500" />
                    </button>
                </div>

                {/* Scrollable Content */}
                <div className="flex-1 overflow-y-auto p-6 space-y-8">

                    {/* Context Section */}
                    {gap.smart_proposal?.confirmation_text && (
                        <div className="bg-slate-50 border border-slate-200 p-5 rounded-xl text-slate-700 text-sm whitespace-pre-wrap leading-relaxed shadow-sm">
                            <h3 className="font-semibold text-slate-900 mb-2 flex items-center gap-2">
                                <Info className="w-4 h-4 text-indigo-500" /> AI Expert Context
                            </h3>
                            {gap.smart_proposal.confirmation_text}
                        </div>
                    )}

                    <div className="bg-indigo-50 dark:bg-indigo-900/20 p-5 rounded-xl border border-indigo-100 dark:border-indigo-800/50">
                        <h3 className="flex items-center gap-2 font-semibold text-indigo-900 dark:text-indigo-300 mb-3">
                            <Lightbulb className="w-4 h-4" />
                            Inferred Metrics
                        </h3>
                        <div className="grid grid-cols-2 gap-4 text-sm">
                            {gap.inferred_context?.production_t && (
                                <div className="bg-white/60 p-3 rounded-lg">
                                    <div className="text-slate-500 text-xs uppercase">Annual Production</div>
                                    <div className="font-semibold text-slate-900">{gap.inferred_context.production_t} tonnes</div>
                                </div>
                            )}
                            {gap.inferred_context?.surface_m2 && (
                                <div className="bg-white/60 p-3 rounded-lg">
                                    <div className="text-slate-500 text-xs uppercase">Surface Area</div>
                                    <div className="font-semibold text-slate-900">{gap.inferred_context.surface_m2} m²</div>
                                </div>
                            )}
                            <div className="bg-white/60 p-3 rounded-lg col-span-2 flex items-center gap-2">
                                <MapPin className="w-4 h-4 text-slate-400" />
                                <span className="font-medium text-slate-700">{gap.inferred_context?.location}</span>
                            </div>
                        </div>
                        <div className="mt-3 text-xs text-indigo-700/80">
                            Sources: {gap.inferred_context?.data_sources.join(", ")}
                        </div>
                    </div>

                    {/* Proposals Section */}
                    <div>
                        <h3 className="font-bold text-lg mb-4 text-slate-900 dark:text-white">Smart Proposals</h3>
                        <p className="text-sm text-slate-500 mb-4">
                            Based on the context, our AI has estimated the following consumption. Please verify.
                        </p>

                        <div className="space-y-4">
                            {proposals.map((proposal, index) => (
                                <div key={proposal.id || `proposal-${index}`} className="border border-slate-200 dark:border-slate-700 rounded-xl p-4 hover:border-indigo-300 transition-colors bg-white dark:bg-slate-800/50 shadow-sm">
                                    <div className="flex justify-between items-start mb-2">
                                        <h4 className="font-semibold text-slate-900 dark:text-white text-base">{proposal.resource}</h4>
                                        {proposal.uncertainty !== "Expert" && (
                                            <span className="bg-amber-100 text-amber-800 text-xs px-2 py-1 rounded-full font-medium">
                                                {proposal.uncertainty} Uncertainty
                                            </span>
                                        )}
                                    </div>

                                    <div className="flex items-baseline gap-2 mb-2">
                                        {isEditing ? (
                                            <div className="flex flex-col gap-2 w-full">
                                                <input
                                                    type="text"
                                                    className="w-full px-2 py-1 border border-indigo-200 rounded text-sm font-medium text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                                                    value={proposal.resource}
                                                    onChange={(e) => handleProposalChange(index, "resource", e.target.value)}
                                                    placeholder="Emission Factor Name (e.g. Electricité)"
                                                />
                                                <div className="flex items-center gap-2 w-full">
                                                    <input
                                                        type="number"
                                                        className="w-32 px-2 py-1 border border-indigo-200 rounded text-xl font-bold font-mono text-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                                                        value={proposal.quantity}
                                                        onChange={(e) => handleProposalChange(index, "quantity", parseFloat(e.target.value) || 0)}
                                                    />
                                                    <select
                                                        className="w-24 px-2 py-1 border border-indigo-200 rounded text-sm font-medium text-slate-600 focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white"
                                                        value={proposal.unit || "kg"}
                                                        onChange={(e) => handleProposalChange(index, "unit", e.target.value)}
                                                    >
                                                        <option value="kg">kg</option>
                                                        <option value="Tonnes">Tonnes</option>
                                                        <option value="L">L</option>
                                                        <option value="m3">m³</option>
                                                        <option value="kWh">kWh</option>
                                                        <option value="EUR">€</option>
                                                        <option value="k€">k€</option>
                                                        <option value="u">u</option>
                                                        <option value="Ha">Ha</option>
                                                    </select>
                                                </div>
                                                <div className="flex items-center gap-2 w-full mt-2 pt-2 border-t border-slate-100">
                                                    <span className="text-xs font-semibold text-slate-500">Facteur d'Émission Personnalisé (Optionnel) :</span>
                                                    <input
                                                        type="number"
                                                        step="0.01"
                                                        className="flex-1 px-2 py-1 border border-indigo-200 rounded text-sm font-medium text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                                                        value={proposal.custom_ef || ""}
                                                        onChange={(e) => handleProposalChange(index, "custom_ef", e.target.value === "" ? undefined : parseFloat(e.target.value))}
                                                        placeholder="kgCO2e/unité"
                                                    />
                                                </div>
                                            </div>
                                        ) : (
                                            <>
                                                <span className="text-2xl font-bold font-mono text-indigo-600">{proposal.quantity.toLocaleString()}</span>
                                                <span className="text-sm font-medium text-slate-500">{proposal.unit}</span>
                                            </>
                                        )}
                                    </div>

                                    <div className="bg-slate-50 dark:bg-slate-900/50 p-2 rounded text-xs text-slate-600 flex gap-2 items-start">
                                        <Info className="w-3 h-3 mt-0.5 shrink-0" />
                                        <div>
                                            <span className="font-semibold">Calculation:</span> {proposal.calculation}
                                            <br />
                                            <span className="italic text-slate-400">Source: {proposal.source}</span>
                                        </div>
                                    </div>
                                </div>
                            ))}

                            {proposals.length === 0 && (
                                <div className="text-center py-8 border-2 border-dashed border-slate-200 dark:border-slate-700 rounded-xl">
                                    <p className="text-slate-500 mb-4">Aucune proposition générée par l'IA pour cette donnée manquante.</p>
                                    <button
                                        onClick={handleAddProposal}
                                        className="px-4 py-2 bg-indigo-50 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-400 font-medium rounded-lg hover:bg-indigo-100 transition-colors"
                                    >
                                        + Ajouter une estimation manuelle
                                    </button>
                                </div>
                            )}
                        </div>
                    </div>
                </div>

                {/* Footer Actions */}
                <div className="p-6 border-t border-slate-100 bg-white grid grid-cols-2 gap-3 z-10 box-shadow-[0_-5px_15px_rgba(0,0,0,0.05)]">
                    <button
                        onClick={handleConfirm}
                        disabled={isSubmitting}
                        className="col-span-2 bg-green-600 hover:bg-green-700 disabled:opacity-75 text-white py-3 rounded-lg font-semibold flex items-center justify-center gap-2 transition-all shadow-md hover:shadow-lg hover:-translate-y-0.5"
                    >
                        {isSubmitting ? <Loader2 className="w-5 h-5 animate-spin" /> : <Check className="w-5 h-5" />}
                        {isSubmitting ? "Recalculating Graph..." : "Confirm Estimates"}
                    </button>

                    <button
                        onClick={() => setIsEditing(!isEditing)}
                        className={`py-2.5 border text-slate-700 font-medium rounded-lg flex items-center justify-center gap-2 transition-colors ${isEditing ? 'border-indigo-500 bg-indigo-50 text-indigo-700' : 'border-slate-200 hover:bg-slate-50'
                            }`}
                    >
                        <Edit2 className="w-4 h-4" />
                        {isEditing ? "Done editing" : "Adjust manually"}
                    </button>
                    <button
                        onClick={() => alert("Upload proof endpoint coming soon.")}
                        className="py-2.5 border border-slate-200 text-slate-700 font-medium rounded-lg hover:bg-slate-50 flex items-center justify-center gap-2 transition-colors"
                    >
                        <Upload className="w-4 h-4" />
                        Upload Proof
                    </button>
                    <button
                        onClick={() => {
                            if (confirm("Are you sure you want to discard this gap entirely? It will be removed from the report as Non-Applicable.")) {
                                onResolve([]);
                            }
                        }}
                        className="col-span-2 text-xs text-slate-400 hover:text-slate-600 font-medium flex items-center justify-center gap-1 mt-1">
                        <Ban className="w-3 h-3" />
                        Reject proposals (Mark as N/A)
                    </button>
                </div>

            </div>
        </div>
    );
}
