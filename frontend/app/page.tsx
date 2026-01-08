"use client";

import { useEffect, useState } from "react";
import { SankeyChart } from "@/components/SankeyChart";
import { TraceTable } from "@/components/TraceTable";
import { ChatInterface } from "@/components/ChatInterface"; // Import Chat
import { GapWidget } from "@/components/GapWidget";
import { GapResolutionModal } from "@/components/GapResolutionModal";
import { AuditOutput } from "@/types/dashboard";
import { GapItem } from "@/types/gap";
import { FileText, Activity, AlertTriangle, MessageSquare, Upload, Share2, LogOut, RefreshCcw } from "lucide-react";
import Link from "next/link";
import { logout } from "@/app/actions/auth";

import { DonutChart } from "@/components/DonutChart";
import { AnomaliesModal } from "@/components/AnomaliesModal";

export default function DashboardPage() {
  const [report, setReport] = useState<AuditOutput | null>(null);
  const [selectedGap, setSelectedGap] = useState<GapItem | null>(null);
  const [status, setStatus] = useState<"LOADING" | "EMPTY" | "READY" | "PROCESSING">("LOADING");
  const [showAnomalies, setShowAnomalies] = useState(false);
  const [hasShownAnomalies, setHasShownAnomalies] = useState(false);

  // Calculate dynamic total
  const totalEmissionsKg = report?.scope_breakdown.reduce((acc, scope) => acc + scope.value, 0) || 0;
  const totalEmissionsT = totalEmissionsKg / 1000;

  // Prepare split by Resource Type (Sources in Sankey)
  const resourceSplit = report?.sankey_data.nodes
    .filter(n => n.category === "SOURCE")
    .map(source => {
      const value = report.sankey_data.links
        .filter(l => l.source === source.id)
        .reduce((acc, l) => acc + l.value, 0);
      return { name: source.label, value };
    }) || [];

  const scopeSplit = report?.scope_breakdown.map(s => ({ name: s.label, value: s.value })) || [];

  const handleReset = async () => {
    if (confirm("Are you sure you want to reset all data? This will clear the current analysis.")) {
      try {
        const res = await fetch("http://localhost:8000/api/reset", { method: "POST" });
        if (res.ok) {
          setHasShownAnomalies(false);
          window.location.reload();
        } else {
          alert("Failed to reset. Check console.");
          console.error("Reset failed", res.status, res.statusText);
        }
      } catch (e) {
        alert("Error connecting to backend.");
        console.error(e);
      }
    }
  };

  useEffect(() => {
    let interval: NodeJS.Timeout;

    const fetchData = () => {
      fetch("http://localhost:8000/api/graph/visualize")
        .then((res) => {
          if (!res.ok) {
            setStatus("EMPTY");
            return null;
          }
          return res.json();
        })
        .then((data) => {
          if (data) {
            if (data.status === "processing") {
              setStatus("PROCESSING");
            } else if (data.sankey_data) {
              setReport(data);
              setStatus("READY");

              // Trigger anomalies modal if analysis just finished and there are anomalies
              if (status === "PROCESSING" && !hasShownAnomalies && data.anomalies?.length > 0) {
                setShowAnomalies(true);
                setHasShownAnomalies(true);
              }
            } else {
              setStatus("EMPTY");
            }
          }
        })
        .catch((err) => {
          console.error(err);
          setStatus("EMPTY");
        });
    };

    fetchData();

    // Poll every 5 seconds if not ready
    interval = setInterval(() => {
      if (status !== "READY") {
        fetchData();
      }
    }, 5000);

    return () => clearInterval(interval);
  }, [status]);

  if (status === "LOADING") return <div className="flex h-screen items-center justify-center">Loading Dashboard...</div>;

  if (status === "PROCESSING") {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center p-6 bg-background text-center">
        <div className="bg-card p-12 rounded-3xl shadow-2xl max-w-2xl border-4 border-white/20">
          <div className="w-24 h-24 bg-blue-500/10 rounded-full flex items-center justify-center mb-6 mx-auto animate-pulse">
            <Activity className="w-12 h-12 text-blue-600" />
          </div>
          <h1 className="text-4xl font-black text-slate-900 mb-4">Analyse en cours...</h1>
          <p className="text-xl text-slate-700 mb-8">
            L'IA de DecarbonAI analyse vos documents en arrière-plan. Cela prend généralement quelques minutes.
            Le tableau de bord se rafraîchira automatiquement.
          </p>
          <div className="flex justify-center gap-4">
            <div className="w-3 h-3 bg-blue-500 rounded-full animate-bounce" />
            <div className="w-3 h-3 bg-blue-500 rounded-full animate-bounce [animation-delay:0.2s]" />
            <div className="w-3 h-3 bg-blue-500 rounded-full animate-bounce [animation-delay:0.4s]" />
          </div>
        </div>
      </div>
    );
  }

  if (status === "EMPTY") {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center p-6 bg-background text-center">
        <div className="bg-card p-12 rounded-3xl shadow-2xl max-w-2xl border-4 border-white/20">
          <div className="w-24 h-24 bg-primary/10 rounded-full flex items-center justify-center mb-6 mx-auto">
            <Upload className="w-12 h-12 text-slate-800" />
          </div>
          <h1 className="text-4xl font-black text-slate-900 mb-4">Bienvenue sur DecarbonAI</h1>
          <p className="text-xl text-slate-700 mb-8">
            Votre cockpit carbone est prêt. Importez votre premier fichier (Facture ou Grand Livre) pour lancer l'analyse IA.
          </p>
          <Link
            href="/import"
            className="inline-block px-10 py-5 bg-slate-900 text-white rounded-full font-bold text-xl shadow-xl hover:scale-105 transition-all"
          >
            Lancer l'Analyse
          </Link>
        </div>
      </div>
    );
  }

  if (!report) return null;

  return (
    <div className="min-h-screen p-6 space-y-8 pb-24 relative">
      {showAnomalies && report?.anomalies && (
        <AnomaliesModal
          anomalies={report.anomalies}
          onClose={() => setShowAnomalies(false)}
        />
      )}
      {selectedGap && (
        <GapResolutionModal
          gap={selectedGap}
          onClose={() => setSelectedGap(null)}
          onResolve={async (proposals) => {
            // Call Backend to validate
            try {
              const res = await fetch(`http://localhost:8000/api/gaps/${selectedGap.process_id}/validate`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  action: "confirm",
                  validated_proposals: proposals
                })
              });

              if (res.ok) {
                const result = await res.json();
                alert(result.message);
                setSelectedGap(null);
                // Refresh data 
                window.location.reload();
              } else {
                alert("Validation failed");
              }
            } catch (e) {
              console.error(e);
              alert("Error validating gap");
            }
          }}
        />
      )}
      {/* Header */}
      <header className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-white">Carbon Audit</h1>
          <p className="text-slate-500">DecarbonAI Analysis • Bouttemy Endives</p>
        </div>
        <div className="flex items-center gap-4">
          <Link
            href="/graph"
            className="flex items-center gap-2 px-4 py-2 bg-card border border-slate-200 dark:border-slate-700 rounded-lg text-sm font-medium text-slate-900 hover:bg-[#b8b3a0] transition-colors"
          >
            <Share2 className="w-4 h-4" />
            Graph
          </Link>
          <Link
            href="/import"
            className="flex items-center gap-2 px-4 py-2 bg-card border border-slate-200 dark:border-slate-700 rounded-lg text-sm font-medium text-slate-900 hover:bg-[#b8b3a0] transition-colors"
          >
            <Upload className="w-4 h-4" />
            Import Data
          </Link>

          <button
            onClick={handleReset}
            className="flex items-center gap-2 px-4 py-2 bg-red-100 border border-red-200 rounded-lg text-sm font-medium text-red-700 hover:bg-red-200 transition-colors"
            title="Reset Data"
          >
            <RefreshCcw className="w-4 h-4" />
            Reset
          </button>

          <button
            onClick={() => logout()}
            className="flex items-center gap-2 px-4 py-2 bg-card border border-slate-200 rounded-lg text-sm font-medium text-slate-900 hover:bg-[#b8b3a0] transition-colors"
          >
            <LogOut className="w-4 h-4" />
            Logout
          </button>

          <div className={`px-4 py-2 rounded-full font-bold text-sm ${report.audit_status === "OK" ? "bg-green-100 text-green-700" :
            report.audit_status === "WARNING" ? "bg-amber-100 text-amber-700" :
              "bg-red-100 text-red-700"
            }`}>
            Status: {report.audit_status}
          </div>
        </div>
      </header>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-3 mb-2 text-slate-500">
            <Activity className="w-5 h-5" />
            <span className="text-sm font-medium">Total Emissions</span>
          </div>
          <div className="text-3xl font-bold">
            {totalEmissionsT.toLocaleString("fr-FR", { maximumFractionDigits: 1 })}{" "}
            <span className="text-lg font-normal text-slate-400">tCO2e</span>
          </div>
        </div>

        <div className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-3 mb-2 text-slate-500">
            <AlertTriangle className="w-5 h-5" />
            <span className="text-sm font-medium">Data Anomalies</span>
          </div>
          <div className="text-3xl font-bold">{report.anomalies?.length || 0}</div>
          <div className="text-xs text-slate-400 mt-1">Requires review</div>
        </div>

        {/* Gap Widget (Replaces AI Analyst Card) */}
        <div className="h-[280px]"> {/* Fixed height to match cards approx */}
          <GapWidget onGapClick={setSelectedGap} />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800 h-[400px]">
          <DonutChart data={scopeSplit} title="Split by Scope" />
        </div>
        <div className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800 h-[400px]">
          <DonutChart data={resourceSplit} title="Split by Resource Type" />
        </div>
      </div>

      {/* Main Visuals */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Sankey */}
        <div className="xl:col-span-3 bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800 overflow-x-auto">
          <h2 className="text-lg font-semibold mb-6 flex items-center gap-2">
            <Activity className="w-5 h-5 text-indigo-500" />
            Emission Flows (Sankey)
          </h2>
          <div className="min-w-[800px]">
            <SankeyChart data={report.sankey_data} />
          </div>
        </div>
      </div>

      {/* Detailed Data */}
      <div className="bg-card text-slate-900 p-6 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800">
        <h2 className="text-lg font-semibold mb-6 flex items-center gap-2">
          <FileText className="w-5 h-5 text-indigo-500" />
          Traceability Log
        </h2>
        <TraceTable />
      </div>

      {/* Chat Bot Overlay */}
      <ChatInterface />
    </div>
  );
}
