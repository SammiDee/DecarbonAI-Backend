"use client";

import { GapItem, EnergyProposal } from "@/types/gap";
import { X, Lightbulb, MapPin, Check, Edit2, Upload, Ban, Info } from "lucide-react";
import { useState } from "react";

interface GapResolutionModalProps {
    gap: GapItem;
    onClose: () => void;
    onResolve: (proposals: EnergyProposal[]) => void;
}

export function GapResolutionModal({ gap, onClose, onResolve }: GapResolutionModalProps) {
    const [proposals, setProposals] = useState<EnergyProposal[]>(
        gap.smart_proposal?.proposals || []
    );

    const handleConfirm = () => {
        onResolve(proposals);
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
                    <div className="bg-indigo-50 dark:bg-indigo-900/20 p-5 rounded-xl border border-indigo-100 dark:border-indigo-800/50">
                        <h3 className="flex items-center gap-2 font-semibold text-indigo-900 dark:text-indigo-300 mb-3">
                            <Lightbulb className="w-4 h-4" />
                            Inferred Context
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
                                        <span className="bg-amber-100 text-amber-800 text-xs px-2 py-1 rounded-full font-medium">
                                            {proposal.uncertainty} Uncertainty
                                        </span>
                                    </div>

                                    <div className="flex items-baseline gap-2 mb-2">
                                        <span className="text-2xl font-bold font-mono text-indigo-600">{proposal.quantity.toLocaleString()}</span>
                                        <span className="text-sm font-medium text-slate-500">{proposal.unit}</span>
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
                        </div>
                    </div>
                </div>

                {/* Footer Actions */}
                <div className="p-6 border-t border-slate-100 bg-white grid grid-cols-2 gap-3 z-10 box-shadow-[0_-5px_15px_rgba(0,0,0,0.05)]">
                    <button
                        onClick={handleConfirm}
                        className="col-span-2 bg-green-600 hover:bg-green-700 text-white py-3 rounded-lg font-semibold flex items-center justify-center gap-2 transition-all shadow-md hover:shadow-lg hover:-translate-y-0.5"
                    >
                        <Check className="w-5 h-5" />
                        Confirm Estimates
                    </button>

                    <button className="py-2.5 border border-slate-200 text-slate-700 font-medium rounded-lg hover:bg-slate-50 flex items-center justify-center gap-2 transition-colors">
                        <Edit2 className="w-4 h-4" />
                        Adjust manually
                    </button>
                    <button className="py-2.5 border border-slate-200 text-slate-700 font-medium rounded-lg hover:bg-slate-50 flex items-center justify-center gap-2 transition-colors">
                        <Upload className="w-4 h-4" />
                        Upload Proof
                    </button>
                    <button className="col-span-2 text-xs text-slate-400 hover:text-slate-600 font-medium flex items-center justify-center gap-1 mt-1">
                        <Ban className="w-3 h-3" />
                        Reject proposals (Mark as N/A)
                    </button>
                </div>

            </div>
        </div>
    );
}
