"use client";

import { useEffect, useState } from "react";
import { SankeyChart } from "@/components/SankeyChart";
import { DonutChart } from "@/components/DonutChart";
import { apiFetch, API_URL } from "@/lib/api";
import { AuditOutput } from "@/types/dashboard";
import { Activity } from "lucide-react";
import Link from "next/link";

export default function SMEDashboardPage() {
    const [report, setReport] = useState<AuditOutput | null>(null);
    const [status, setStatus] = useState<"LOADING" | "EMPTY" | "READY">("LOADING");

    useEffect(() => {
        let mounted = true;

        const fetchData = async () => {
            try {
                const vizRes = await apiFetch(`${API_URL}/api/graph/visualize`);
                if (!vizRes.ok) { if (mounted) setStatus("EMPTY"); return; }
                const data = await vizRes.json();
                if (!mounted) return;

                if (data.sankey_data) {
                    setReport(data); setStatus("READY");
                } else {
                    setStatus("EMPTY");
                }
            } catch { if (mounted) setStatus("EMPTY"); }
        };

        fetchData();
        return () => { mounted = false; };
    }, []);

    if (status === "LOADING") return <div className="flex h-screen items-center justify-center">Loading Dashboard...</div>;

    if (status === "EMPTY" || !report) return (
        <div className="min-h-[80vh] flex flex-col items-center justify-center p-6 text-center">
            <div className="bg-white p-12 rounded-3xl shadow-sm max-w-2xl border border-slate-200">
                <div className="w-24 h-24 bg-slate-100 rounded-full flex items-center justify-center mb-6 mx-auto">
                    <Activity className="w-12 h-12 text-slate-400" />
                </div>
                <h1 className="text-3xl font-bold text-slate-900 mb-4">No Carbon Analysis Found</h1>
                <p className="text-lg text-slate-600 mb-8">Your carbon data is being processed or hasn't been uploaded yet. Please ask your consultant to provide an initial upload.</p>
            </div>
        </div>
    );

    const totalEmissionsKg = report.scope_breakdown.reduce((acc, scope) => acc + scope.value, 0) || 0;
    const totalEmissionsT = totalEmissionsKg / 1000;

    const resourceSplit = report.sankey_data.nodes
        .filter(n => n.category === "SOURCE")
        .map(source => {
            const value = report.sankey_data.links.filter(l => l.source === source.id).reduce((acc, l) => acc + l.value, 0);
            return { name: source.label, value };
        });

    const scopeSplit = report.scope_breakdown.map(s => ({ name: s.label, value: s.value }));

    return (
        <div className="max-w-screen-xl mx-auto px-6 py-10 space-y-8">
            <header className="mb-8">
                <h1 className="text-3xl font-black text-slate-900 tracking-tight">Your Carbon Footprint</h1>
                <p className="text-slate-600 text-lg">Understand your emissions and identify critical hotspots.</p>
            </header>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2 gap-6 mb-8">
                <div className="bg-white text-slate-900 p-6 rounded-2xl shadow-sm border border-[#cec9b3]/50">
                    <div className="flex items-center gap-3 mb-2 text-slate-500"><Activity className="w-5 h-5" /><span className="text-sm font-medium">Total Emissions</span></div>
                    <div className="text-4xl font-black">{totalEmissionsT.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} <span className="text-xl font-normal text-slate-400">tCO2e</span></div>
                </div>
                {report.carbon_intensity != null && (
                    <div className="bg-white text-slate-900 p-6 rounded-xl shadow-sm border border-[#cec9b3]/50">
                        <div className="flex items-center gap-3 mb-2 text-slate-500"><Activity className="w-5 h-5 text-indigo-500" /><span className="text-sm font-medium">Carbon Intensity</span></div>
                        <div className="text-4xl font-black">{report.carbon_intensity.toLocaleString("fr-FR", { maximumFractionDigits: 2 })} <span className="text-xl font-normal text-slate-400">kgCO2e / u</span></div>
                        {report.production_volume != null && (
                            <div className="text-sm text-slate-400 mt-2">Volume: {report.production_volume.toLocaleString("fr-FR")} units</div>
                        )}
                    </div>
                )}
            </div>

            <div className="bg-white text-slate-900 p-6 rounded-2xl shadow-sm border border-[#cec9b3]/50 overflow-x-auto">
                <h2 className="text-xl font-bold mb-6 flex items-center gap-2">Emission Flows</h2>
                <div className="min-w-[800px]"><SankeyChart data={report.sankey_data} /></div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 pb-20">
                <div className="bg-white text-slate-900 p-6 rounded-2xl shadow-sm border border-[#cec9b3]/50 h-[400px]">
                    <DonutChart data={scopeSplit} title="Split by Scope" />
                </div>
                <div className="bg-white text-slate-900 p-6 rounded-2xl shadow-sm border border-[#cec9b3]/50 h-[400px]">
                    <DonutChart data={resourceSplit} title="Split by Resource Type" />
                </div>
            </div>
        </div>
    );
}
