"use client";

import React from "react";
import { AlertCircle, X, ArrowRight } from "lucide-react";

interface AnomaliesModalProps {
    anomalies: string[];
    onClose: () => void;
}

export const AnomaliesModal: React.FC<AnomaliesModalProps> = ({ anomalies, onClose }) => {
    if (anomalies.length === 0) return null;

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-300">
            <div className="bg-white dark:bg-slate-900 w-full max-w-lg rounded-3xl shadow-2xl overflow-hidden border border-slate-200 dark:border-slate-800 animate-in zoom-in-95 duration-300">
                {/* Header */}
                <div className="bg-amber-50 dark:bg-amber-950/30 p-6 flex justify-between items-center border-b border-amber-100 dark:border-amber-900/50">
                    <div className="flex items-center gap-3">
                        <div className="p-2 bg-amber-100 dark:bg-amber-900/50 rounded-full">
                            <AlertCircle className="w-6 h-6 text-amber-600 dark:text-amber-400" />
                        </div>
                        <div>
                            <h3 className="text-xl font-bold text-slate-900 dark:text-white">Audit Flags Detected</h3>
                            <p className="text-amber-700 dark:text-amber-400 text-sm font-medium">Please review these anomalies</p>
                        </div>
                    </div>
                    <button
                        onClick={onClose}
                        className="p-2 hover:bg-amber-100 dark:hover:bg-amber-900/50 rounded-full transition-colors"
                    >
                        <X className="w-5 h-5 text-slate-500" />
                    </button>
                </div>

                {/* Content */}
                <div className="p-6 max-h-[400px] overflow-y-auto">
                    <ul className="space-y-4">
                        {anomalies.map((anomaly, index) => (
                            <li key={index} className="flex gap-3 items-start p-4 bg-slate-50 dark:bg-slate-800/50 rounded-2xl border border-slate-100 dark:border-slate-800">
                                <div className="w-2 h-2 rounded-full bg-amber-500 mt-2 shrink-0" />
                                <span className="text-slate-700 dark:text-slate-300 text-sm leading-relaxed">
                                    {anomaly}
                                </span>
                            </li>
                        ))}
                    </ul>
                </div>

                {/* Footer */}
                <div className="p-6 bg-slate-50 dark:bg-slate-800/30 flex gap-3 border-t border-slate-100 dark:border-slate-800">
                    <button
                        onClick={onClose}
                        className="flex-1 px-6 py-3 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-900 dark:text-white rounded-xl font-bold transition-all text-sm"
                    >
                        Acknowledge
                    </button>
                    <button
                        onClick={() => {
                            onClose();
                            window.location.href = "/";
                        }}
                        className="flex-1 px-6 py-3 bg-slate-900 dark:bg-white dark:text-slate-900 text-white hover:bg-slate-800 dark:hover:bg-slate-100 rounded-xl font-bold transition-all flex items-center justify-center gap-2 text-sm shadow-lg shadow-slate-900/10"
                    >
                        Go to Dashboard
                        <ArrowRight className="w-4 h-4" />
                    </button>
                </div>
            </div>
        </div>
    );
};
