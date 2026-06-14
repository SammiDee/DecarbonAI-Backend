"use client";

import { useEffect, useState } from "react";
import { CertifiedSankey } from "@/components/CertifiedSankey";
import { TraceTable } from "@/components/TraceTable";
import { ChatInterface } from "@/components/ChatInterface";
import { GapWidget } from "@/components/GapWidget";
import { GapResolutionModal } from "@/components/GapResolutionModal";
import { PipelineProgress } from "@/components/PipelineProgress";
import { ValidationQueue } from "@/components/ValidationQueue";
import { ConsultantFundingPanel } from "@/components/ConsultantFundingPanel";
import { AuditOutput } from "@/types/dashboard";
import { GapItem } from "@/types/gap";
import { FileText, Activity, AlertTriangle, Upload, RefreshCcw } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { logout } from "@/app/actions/auth";
import { DonutChart } from "@/components/DonutChart";
import { AnomaliesModal } from "@/components/AnomaliesModal";
import { ExportReportButton } from "@/components/ExportReportButton";
import { apiFetch, API_URL } from "@/lib/api";


export default function ConsultantDashboardPage() {
    const router = useRouter();
    const [report, setReport] = useState<AuditOutput | null>(null);
    const [selectedGap, setSelectedGap] = useState<GapItem | null>(null);
    const [status, setStatus] = useState<"LOADING" | "EMPTY" | "READY" | "PROCESSING">("LOADING");
    const [showAnomalies, setShowAnomalies] = useState(false);
    const [hasShownAnomalies, setHasShownAnomalies] = useState(false);

    const totalEmissionsKg = report?.scope_breakdown.reduce((acc, scope) => acc + scope.value, 0) || 0;
    const totalEmissionsT = totalEmissionsKg / 1000;

    const resourceSplit = report?.sankey_data.nodes
        .filter(n => n.category === "SOURCE")
        .map(source => {
            const value = report.sankey_data.links.filter(l => l.source === source.id).reduce((acc, l) => acc + l.value, 0);
            return { name: source.label, value };
        }) || [];

    const scopeSplit = report?.scope_breakdown.map(s => ({ name: s.label, value: s.value })) || [];

    // Detected-but-unquantified posts (missing data) for the Sankey "à valider" group.
    const missingLabels = (report?.trace_entries || [])
        .filter(e => e.reason === "MISSING_PHYSICAL_QUANTITY")
        .map(e => e.resource_label);

    const handleReset = async () => {
        if (confirm("Are you sure you want to reset all data?")) {
            try {
                const res = await apiFetch(`${API_URL}/api/reset`, { method: "POST" });
                if (res.ok) { setHasShownAnomalies(false); window.location.reload(); }
                else alert("Failed to reset.");
            } catch { alert("Error connecting to backend."); }
        }
    };

    const handlePipelineComplete = () => setStatus("LOADING");

    useEffect(() => {
        let interval: NodeJS.Timeout;
        let mounted = true;

        const fetchData = async () => {
            try {
                const statusRes = await apiFetch(`${API_URL}/api/status`);
                if (!statusRes.ok) { if (mounted) setStatus("EMPTY"); return; }
                const statusData = await statusRes.json();
                if (statusData.status === "processing") { if (mounted) setStatus("PROCESSING"); return; }
                if (statusData.status === "failed") { if (mounted) setStatus("EMPTY"); return; }

                const vizRes = await apiFetch(`${API_URL}/api/graph/visualize`);
                if (!vizRes.ok) { if (mounted) setStatus("EMPTY"); return; }
                const data = await vizRes.json();
                if (!mounted) return;

                if (data.sankey_data) {
                    setReport(data); setStatus("READY");
                    if (!hasShownAnomalies && data.anomalies?.length > 0) { setShowAnomalies(true); setHasShownAnomalies(true); }
                } else if (data.status === "processing") setStatus("PROCESSING");
                else setStatus("EMPTY");
            } catch { if (mounted) setStatus("EMPTY"); }
        };

        fetchData();
        const pollInterval = status === "READY" ? 10000 : 2000;
        interval = setInterval(() => { if (status !== "READY") fetchData(); }, pollInterval);
        return () => { mounted = false; clearInterval(interval); };
    }, [status, hasShownAnomalies]);

    if (status === "LOADING") return <div className="flex h-screen items-center justify-center">Chargement du tableau de bord…</div>;

    if (status === "PROCESSING") return (
        <div className="min-h-screen flex flex-col items-center justify-center p-6 bg-background space-y-6">
            <div className="max-w-4xl w-full">
                <h1 className="text-4xl font-black text-slate-900 mb-2 text-center">Analyse en cours...</h1>
                <p className="text-lg text-slate-600 mb-8 text-center">Suivez la progression en temps réel ci-dessous</p>
                <PipelineProgress isActive={true} onComplete={handlePipelineComplete} />
            </div>
        </div>
    );

    if (status === "EMPTY") return (
        <div className="min-h-screen flex flex-col items-center justify-center p-6 bg-background text-center">
            <div className="bg-card p-12 rounded-3xl shadow-2xl max-w-2xl border-4 border-white/20">
                <div className="w-24 h-24 bg-primary/10 rounded-full flex items-center justify-center mb-6 mx-auto">
                    <Upload className="w-12 h-12 text-slate-800" />
                </div>
                <h1 className="text-4xl font-black text-slate-900 mb-4">Bienvenue sur DecarbonAI</h1>
                <p className="text-xl text-slate-700 mb-8">Importez votre premier fichier pour lancer l'analyse IA.</p>
                <Link href="/consultant/import" className="inline-block px-10 py-5 bg-slate-900 text-white rounded-full font-bold text-xl shadow-xl hover:scale-105 transition-all">
                    Lancer l'Analyse
                </Link>
            </div>
        </div>
    );

    if (!report) return null;

    return (
        <div className="min-h-screen p-6 space-y-8 pb-24 relative">
            {showAnomalies && report?.anomalies && <AnomaliesModal anomalies={report.anomalies} onClose={() => setShowAnomalies(false)} />}
            {selectedGap && (
                <GapResolutionModal gap={selectedGap} onClose={() => setSelectedGap(null)}
                    onResolve={async (proposals) => {
                        try {
                            const res = await apiFetch(`${API_URL}/api/gaps/${selectedGap.process_id}/validate`, {
                                method: "POST", headers: { "Content-Type": "application/json" },
                                body: JSON.stringify({ action: "confirm", validated_proposals: proposals }),
                            });
                            if (res.ok) {
                                const r = await res.json();
                                alert(r.message);
                                setSelectedGap(null);
                                if (r.viz_ready_data) {
                                    setReport(r.viz_ready_data);
                                }
                                router.refresh();
                            }
                            else alert("Validation failed");
                        } catch { alert("Error validating gap"); }
                    }}
                />
            )}

            <header className="flex justify-between items-center mb-8">
                <div>
                    <h1 className="text-3xl font-bold tracking-tight text-slate-900">Audit Carbone</h1>
                    <p className="text-slate-500">Analyse DecarbonAI • Exploitation Bouttemy (endives)</p>
                </div>
                <div className="flex items-center gap-4">
                    {/* Export PDF — Priority 5: Compliance Report */}
                    <ExportReportButton />
                    <button onClick={handleReset} className="flex items-center gap-2 px-4 py-2 bg-red-100 border border-red-200 rounded-lg text-sm font-medium text-red-700 hover:bg-red-200 transition-colors">
                        <RefreshCcw className="w-4 h-4" />Reset
                    </button>
                    <button onClick={() => logout()} className="flex items-center gap-2 px-4 py-2 bg-card border border-slate-200 rounded-lg text-sm font-medium text-slate-900 hover:bg-[#b8b3a0] transition-colors">
                        Logout
                    </button>
                    <button
                        onClick={() => { if (report.anomalies?.length) setShowAnomalies(true); }}
                        className={`px-4 py-2 rounded-full font-bold text-sm transition-transform hover:scale-105 ${report.audit_status === "OK" ? "bg-green-100 text-green-700" : report.audit_status === "WARNING" ? "bg-amber-100 text-amber-700 cursor-pointer shadow-sm hover:ring-2 hover:ring-amber-200" : "bg-red-100 text-red-700"}`}
                        title={report.audit_status === "WARNING" ? "Click to view AI detected data anomalies." : undefined}
                    >
                        Status: {report.audit_status}
                    </button>
                </div>
            </header>


            <div className="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-3 gap-6 mb-6">
                <div className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200">
                    <div className="flex items-center gap-3 mb-2 text-slate-500"><Activity className="w-5 h-5" /><span className="text-sm font-medium">Bilan certifié</span></div>
                    <div className="text-3xl font-bold">{totalEmissionsT.toLocaleString("fr-FR", { maximumFractionDigits: 2 })} <span className="text-lg font-normal text-slate-400">tCO₂e</span></div>
                    <div className="text-xs text-slate-400 mt-1">Preuves physiques uniquement</div>
                </div>
                {report.carbon_intensity != null && (
                    <div className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200">
                        <div className="flex items-center gap-3 mb-2 text-slate-500"><Activity className="w-5 h-5 text-indigo-500" /><span className="text-sm font-medium">Intensité carbone</span></div>
                        <div className="text-3xl font-bold">{report.carbon_intensity.toLocaleString("fr-FR", { maximumFractionDigits: 2 })} <span className="text-lg font-normal text-slate-400">kgCO₂e / tonne</span></div>
                        {report.production_volume != null && (
                            <div className="text-xs text-slate-400 mt-1">Volume de production : {report.production_volume.toLocaleString("fr-FR")} tonnes</div>
                        )}
                    </div>
                )}
                <button
                    onClick={() => { if (report.anomalies?.length) setShowAnomalies(true); }}
                    className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200 hover:border-amber-300 hover:bg-amber-50/30 transition-all text-left group"
                >
                    <div className="flex items-center gap-3 mb-2 text-slate-500 group-hover:text-amber-600 transition-colors">
                        <AlertTriangle className="w-5 h-5" />
                        <span className="text-sm font-medium">Anomalies détectées</span>
                    </div>
                    <div className="text-3xl font-bold">{report.anomalies?.length || 0}</div>
                    <div className="text-xs text-slate-400 mt-1">À examiner (cliquer pour voir)</div>
                </button>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
                <div className="h-[400px]"><ValidationQueue /></div>
                <div className="h-[400px]"><GapWidget onGapClick={setSelectedGap} /></div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
                <div className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200 h-[400px]"><DonutChart data={scopeSplit} title="Répartition par Scope" /></div>
                <div className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200 h-[400px]"><DonutChart data={resourceSplit} title="Répartition par poste" /></div>
            </div>

            {/* ── Funding Intelligence (consultant-facing) ── */}
            <ConsultantFundingPanel />

            <div className="xl:col-span-3 bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200 overflow-x-auto">
                <CertifiedSankey report={report} missingLabels={missingLabels} />
            </div>


            <div className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200">
                <h2 className="text-lg font-semibold mb-6 flex items-center gap-2"><FileText className="w-5 h-5 text-indigo-500" />Journal de traçabilité</h2>
                <TraceTable />
            </div>

            <ChatInterface />
        </div >
    );
}
