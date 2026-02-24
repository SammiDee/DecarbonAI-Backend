"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { Upload, FileText, CheckCircle, Loader2, ArrowLeft, X } from "lucide-react";
import Link from "next/link";
import { uploadFiles } from "@/app/actions/upload";
import { AnomaliesModal } from "@/components/AnomaliesModal";
import { PipelineProgress } from "@/components/PipelineProgress";
import { apiFetch, API_URL } from "@/lib/api";

export default function ImportPage() {
    const [isDragging, setIsDragging] = useState(false);
    const [files, setFiles] = useState<File[]>([]);
    const [status, setStatus] = useState<"IDLE" | "UPLOADING" | "SUCCESS" | "CHECKING">("CHECKING");
    const [result, setResult] = useState<any>(null);
    const [showAnomalies, setShowAnomalies] = useState(false);
    const [anomalies, setAnomalies] = useState<string[]>([]);
    const [pipelineComplete, setPipelineComplete] = useState(false);
    const [showPipeline, setShowPipeline] = useState(false);
    const hasCheckedStatus = useRef(false);

    useEffect(() => {
        if (hasCheckedStatus.current) return;
        hasCheckedStatus.current = true;
        const checkBackendStatus = async () => {
            try {
                const res = await apiFetch(`${API_URL}/api/status`);
                if (!res.ok) { setStatus("IDLE"); return; }
                const data = await res.json();
                if (data.status === "processing") {
                    setStatus("SUCCESS"); setShowPipeline(true); setPipelineComplete(false);
                    setResult({ document_type: "Resuming Analysis", supplier: "Background Process", extracted_data: "Analysis in progress...", confidence: "PROCESSING" });
                } else if (data.status === "completed") { setStatus("IDLE"); setPipelineComplete(true); setShowPipeline(false); }
                else setStatus("IDLE");
            } catch { setStatus("IDLE"); }
        };
        checkBackendStatus();
    }, []);

    const handlePipelineComplete = useCallback(() => {
        setPipelineComplete(true); setShowPipeline(false);
        apiFetch(`${API_URL}/api/graph/visualize`).then(res => res.json()).then(data => {
            if (data.sankey_data && data.sankey_data.nodes?.length > 0) {
                const totalEmissions = data.sankey_data.links?.reduce((acc: number, l: any) => acc + (l.value || 0), 0) || 0;
                setResult((prev: any) => ({ ...prev, document_type: data.sankey_data.nodes[0]?.label || "Multi-doc", extracted_data: `${totalEmissions.toFixed(1)} kgCO2e`, confidence: data.audit_status || "OK" }));
                if (data.anomalies?.length > 0) { setAnomalies(data.anomalies); setShowAnomalies(true); }
            }
        }).catch(console.error);
    }, []);

    useEffect(() => {
        let interval: NodeJS.Timeout;
        let mounted = true;
        const shouldPoll = status === "SUCCESS" && result?.confidence === "PROCESSING" && !pipelineComplete;
        if (shouldPoll) {
            const pollAnalysis = async () => {
                try {
                    const res = await apiFetch(`${API_URL}/api/status`);
                    if (res.ok && mounted) {
                        const data = await res.json();
                        if (data.status === "completed") { handlePipelineComplete(); clearInterval(interval); }
                        else if (data.status === "failed") { setResult((prev: any) => ({ ...prev, confidence: "ERROR", extracted_data: data.error || "Analysis failed" })); setShowPipeline(false); clearInterval(interval); }
                    }
                } catch (err) { console.error(err); }
            };
            interval = setInterval(pollAnalysis, 2000);
        }
        return () => { mounted = false; if (interval) clearInterval(interval); };
    }, [status, result?.confidence, pipelineComplete, handlePipelineComplete]);

    const handleDragOver = (e: React.DragEvent) => { e.preventDefault(); setIsDragging(true); };
    const handleDragLeave = () => setIsDragging(false);
    const handleDrop = (e: React.DragEvent) => {
        e.preventDefault(); setIsDragging(false);
        if (e.dataTransfer.files?.length > 0) setFiles(prev => [...prev, ...Array.from(e.dataTransfer.files)]);
    };
    const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
        const selected = e.target.files;
        if (selected && selected.length > 0) setFiles(prev => [...prev, ...Array.from(selected)]);
    };
    const removeFile = (index: number) => setFiles(prev => prev.filter((_, i) => i !== index));
    const handleUpload = async () => {
        if (files.length === 0) return;
        setStatus("UPLOADING"); setPipelineComplete(false); setShowPipeline(true);
        const formData = new FormData();
        files.forEach(file => formData.append("file", file));
        const response = await uploadFiles(formData);
        if (response.success) { setResult(response.details); setStatus("SUCCESS"); }
        else { alert(`Analysis failed: ${response.message}`); setStatus("IDLE"); setShowPipeline(false); }
    };

    if (status === "CHECKING") return (
        <div className="min-h-screen flex items-center justify-center">
            <div className="flex items-center gap-3 text-slate-500"><Loader2 className="w-6 h-6 animate-spin" /><span>Checking status...</span></div>
        </div>
    );

    return (
        <div className="min-h-screen p-6 space-y-8 pb-24">
            {showAnomalies && <AnomaliesModal anomalies={anomalies} onClose={() => setShowAnomalies(false)} />}

            <header className="flex items-center gap-4 mb-8">
                <Link href="/consultant" className="p-2 hover:bg-black/5 rounded-full transition-colors">
                    <ArrowLeft className="w-6 h-6 text-slate-700" />
                </Link>
                <div>
                    <h1 className="text-3xl font-bold tracking-tight text-slate-900">Batch Import</h1>
                    <p className="text-slate-500">Upload your Account Ledger (CSV) and/or PDF Invoices for batch analysis</p>
                </div>
            </header>

            <div className="max-w-3xl mx-auto space-y-6">
                <div
                    className={`border-2 border-dashed rounded-2xl p-12 text-center transition-all duration-200 cursor-pointer ${isDragging ? "border-primary bg-primary/5 scale-[1.02]" : "border-slate-300 hover:border-primary/50"}`}
                    onDragOver={handleDragOver} onDragLeave={handleDragLeave} onDrop={handleDrop}
                    onClick={() => document.getElementById("file-input")?.click()}
                >
                    <input id="file-input" type="file" multiple className="hidden" accept=".pdf,.jpg,.png,.jpeg,.csv" onChange={handleFileSelect} />
                    <div className="flex flex-col items-center gap-4">
                        <div className={`p-4 rounded-full ${isDragging ? "bg-primary/20" : "bg-slate-100"}`}>
                            <Upload className={`w-8 h-8 ${isDragging ? "text-primary" : "text-slate-400"}`} />
                        </div>
                        <div>
                            <h3 className="text-lg font-semibold text-slate-900">Select or Drag files here</h3>
                            <p className="text-sm text-slate-500 mt-1">Supported: PDF, JPG, PNG, CSV (Unlimited files)</p>
                        </div>
                    </div>
                </div>

                {files.length > 0 && status !== "SUCCESS" && (
                    <div className="bg-card rounded-xl border border-slate-200 overflow-hidden">
                        <div className="p-4 bg-muted/50 border-b flex justify-between items-center text-sm font-semibold">
                            <span>{files.length} Files Selected</span>
                            <button onClick={() => setFiles([])} className="text-red-500 hover:text-red-600">Clear All</button>
                        </div>
                        <div className="max-h-64 overflow-y-auto divide-y">
                            {files.map((f, i) => (
                                <div key={i} className="p-3 flex items-center justify-between group hover:bg-slate-50">
                                    <div className="flex items-center gap-3">
                                        <FileText className="w-4 h-4 text-slate-400" />
                                        <span className="text-sm font-medium truncate max-w-[400px]">{f.name}</span>
                                        <span className="text-[10px] text-slate-400">{(f.size / 1024).toFixed(0)} KB</span>
                                    </div>
                                    <button onClick={(e) => { e.stopPropagation(); removeFile(i); }} className="p-1 hover:bg-red-100 hover:text-red-600 rounded opacity-0 group-hover:opacity-100">
                                        <X className="w-4 h-4" />
                                    </button>
                                </div>
                            ))}
                        </div>
                    </div>
                )}

                {files.length > 0 && status !== "SUCCESS" && (
                    <div className="flex justify-center">
                        <button onClick={(e) => { e.stopPropagation(); handleUpload(); }} disabled={status === "UPLOADING"}
                            className="flex items-center gap-2 px-12 py-4 bg-primary text-primary-foreground rounded-full font-bold shadow-xl hover:scale-105 transition-all disabled:opacity-50">
                            {status === "UPLOADING" ? <><Loader2 className="w-5 h-5 animate-spin" />Analyzing {files.length} Files...</> : <><Upload className="w-5 h-5" />Start Analysis Pipeline</>}
                        </button>
                    </div>
                )}

                {showPipeline && (status === "UPLOADING" || (status === "SUCCESS" && !pipelineComplete)) && (
                    <PipelineProgress isActive={true} onComplete={handlePipelineComplete} />
                )}

                {status === "SUCCESS" && result && (
                    <div className="bg-card text-slate-900 p-8 rounded-2xl shadow-sm border border-slate-200 animate-in slide-in-from-bottom-4 fade-in">
                        <div className="flex items-center gap-3 mb-6">
                            <CheckCircle className={`w-8 h-8 ${result.confidence === "PROCESSING" ? "text-blue-500 animate-pulse" : "text-green-500"}`} />
                            <div>
                                <h3 className="text-xl font-bold">{result.confidence === "PROCESSING" ? "Analysis in Progress" : "Batch Analysis Complete"}</h3>
                                <p className="text-slate-500">{result.confidence === "PROCESSING" ? "Your files are being processed in the background." : `All ${files.length} files processed into the Knowledge Graph.`}</p>
                            </div>
                        </div>
                        <div className="grid grid-cols-2 gap-6">
                            <div className="bg-white/50 p-4 rounded-xl border border-slate-100">
                                <span className="text-xs font-medium text-slate-500 uppercase">Analysis Scope</span>
                                <div className="text-lg font-semibold mt-1">{result.document_type}</div>
                            </div>
                            <div className="bg-white/50 p-4 rounded-xl border border-slate-100">
                                <span className="text-xs font-medium text-slate-500 uppercase">Identified Origin</span>
                                <div className="text-lg font-semibold mt-1">{result.supplier}</div>
                            </div>
                            <div className="col-span-2 bg-white/50 p-4 rounded-xl border border-slate-100">
                                <span className="text-xs font-medium text-slate-500 uppercase">Total Impact Detected</span>
                                <div className="text-2xl font-black mt-1 text-primary">{result.extracted_data}</div>
                            </div>
                        </div>
                        <div className="mt-8 flex gap-4">
                            <button onClick={() => { setFiles([]); setStatus("IDLE"); setResult(null); setAnomalies([]); setShowAnomalies(false); setPipelineComplete(false); setShowPipeline(false); }}
                                className="flex-1 py-3 border border-slate-300 rounded-lg font-medium hover:bg-slate-50">
                                Process New Batch
                            </button>
                            {pipelineComplete ? (
                                <Link href="/consultant" className="flex-1 py-3 bg-emerald-600 text-white rounded-lg font-medium flex items-center justify-center hover:bg-emerald-700 shadow-lg">
                                    View Detailed Dashboard
                                </Link>
                            ) : (
                                <div className="flex-1 py-3 bg-slate-300 text-slate-500 rounded-lg font-medium flex items-center justify-center cursor-not-allowed">
                                    <Loader2 className="w-4 h-4 animate-spin mr-2" />Analyzing...
                                </div>
                            )}
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
}
