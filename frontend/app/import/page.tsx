"use client";

import { useState, useEffect } from "react";
import { Upload, FileText, CheckCircle, Loader2, ArrowLeft, X } from "lucide-react";
import Link from "next/link";
import { uploadFiles } from "@/app/actions/upload";
import { AnomaliesModal } from "@/components/AnomaliesModal";

export default function ImportPage() {
    const [isDragging, setIsDragging] = useState(false);
    const [files, setFiles] = useState<File[]>([]);
    const [status, setStatus] = useState<"IDLE" | "UPLOADING" | "SUCCESS">("IDLE");
    const [result, setResult] = useState<any>(null);
    const [showAnomalies, setShowAnomalies] = useState(false);
    const [anomalies, setAnomalies] = useState<string[]>([]);

    useEffect(() => {
        let interval: NodeJS.Timeout;

        if (status === "SUCCESS" && result?.confidence === "PROCESSING") {
            const pollAnalysis = async () => {
                try {
                    const res = await fetch("http://127.0.0.1:8000/api/graph/visualize");
                    if (res.ok) {
                        const data = await res.json();
                        // If we have sankey_data, it means analysis is complete
                        if (data.sankey_data && data.sankey_data.nodes.length > 0) {
                            setResult({
                                document_type: data.sankey_data.nodes[0]?.label || "Multi-doc",
                                supplier: result.supplier, // Keep the one from upload
                                extracted_data: `${data.sankey_data.links.reduce((acc: number, l: any) => acc + l.value, 0).toFixed(1)} kgCO2e`,
                                confidence: data.audit_status
                            });

                            if (data.anomalies && data.anomalies.length > 0) {
                                setAnomalies(data.anomalies);
                                setShowAnomalies(true);
                            }
                            clearInterval(interval);
                        }
                    }
                } catch (err) {
                    console.error("Polling error:", err);
                }
            };

            interval = setInterval(pollAnalysis, 5000);
        }

        return () => clearInterval(interval);
    }, [status, result]);

    const handleDragOver = (e: React.DragEvent) => {
        e.preventDefault();
        setIsDragging(true);
    };

    const handleDragLeave = () => {
        setIsDragging(false);
    };

    const handleDrop = (e: React.DragEvent) => {
        e.preventDefault();
        setIsDragging(false);

        if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
            const newFiles = Array.from(e.dataTransfer.files);
            setFiles(prev => [...prev, ...newFiles]);
        }
    };

    const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
        if (e.target.files && e.target.files.length > 0) {
            const newFiles = Array.from(e.target.files);
            setFiles(prev => [...prev, ...newFiles]);
        }
    };

    const removeFile = (index: number) => {
        setFiles(prev => prev.filter((_, i) => i !== index));
    };

    const handleUpload = async () => {
        if (files.length === 0) return;

        setStatus("UPLOADING");
        const formData = new FormData();
        files.forEach(file => formData.append("file", file));

        const response = await uploadFiles(formData);

        if (response.success) {
            setResult(response.details);
            setStatus("SUCCESS");
        } else {
            alert(`Analysis failed: ${response.message}`);
            setStatus("IDLE");
        }
    };

    return (
        <div className="min-h-screen p-6 space-y-8 pb-24">
            {/* Anomalies Alert Popup */}
            {showAnomalies && (
                <AnomaliesModal
                    anomalies={anomalies}
                    onClose={() => setShowAnomalies(false)}
                />
            )}

            {/* Header */}
            <header className="flex items-center gap-4 mb-8">
                <Link href="/" className="p-2 hover:bg-black/5 rounded-full transition-colors">
                    <ArrowLeft className="w-6 h-6 text-slate-700 dark:text-slate-200" />
                </Link>
                <div>
                    <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-white">Batch Import</h1>
                    <p className="text-slate-500">Upload your Account Ledger (CSV) and/or PDF Invoices for batch analysis</p>
                </div>
            </header>

            <div className="max-w-3xl mx-auto space-y-6">
                {/* Upload Zone */}
                <div
                    className={`border-2 border-dashed rounded-2xl p-12 text-center transition-all duration-200 cursor-pointer ${isDragging
                        ? "border-primary bg-primary/5 scale-[1.02]"
                        : "border-slate-300 dark:border-slate-700 hover:border-primary/50"
                        }`}
                    onDragOver={handleDragOver}
                    onDragLeave={handleDragLeave}
                    onDrop={handleDrop}
                    onClick={() => document.getElementById("file-input")?.click()}
                >
                    <input
                        id="file-input"
                        type="file"
                        multiple
                        className="hidden"
                        accept=".pdf,.jpg,.png,.jpeg,.csv"
                        onChange={handleFileSelect}
                    />

                    <div className="flex flex-col items-center gap-4">
                        <div className={`p-4 rounded-full ${isDragging ? "bg-primary/20" : "bg-slate-100 dark:bg-slate-800"}`}>
                            <Upload className={`w-8 h-8 ${isDragging ? "text-primary" : "text-slate-400"}`} />
                        </div>
                        <div>
                            <h3 className="text-lg font-semibold text-slate-900 dark:text-white">
                                Select or Drag files here
                            </h3>
                            <p className="text-sm text-slate-500 mt-1">
                                Supported: PDF, JPG, PNG, CSV (Unlimited files)
                            </p>
                        </div>
                    </div>
                </div>

                {/* File List */}
                {files.length > 0 && status !== "SUCCESS" && (
                    <div className="bg-card rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
                        <div className="p-4 bg-muted/50 border-b flex justify-between items-center text-sm font-semibold">
                            <span>{files.length} Files Selected</span>
                            <button onClick={() => setFiles([])} className="text-red-500 hover:text-red-600 transition-colors">Clear All</button>
                        </div>
                        <div className="max-h-64 overflow-y-auto divide-y">
                            {files.map((f, i) => (
                                <div key={i} className="p-3 flex items-center justify-between group hover:bg-slate-50 transition-colors">
                                    <div className="flex items-center gap-3">
                                        <FileText className="w-4 h-4 text-slate-400" />
                                        <span className="text-sm font-medium truncate max-w-[400px]">{f.name}</span>
                                        <span className="text-[10px] text-slate-400 uppercase">{(f.size / 1024).toFixed(0)} KB</span>
                                    </div>
                                    <button onClick={(e) => { e.stopPropagation(); removeFile(i); }} className="p-1 hover:bg-red-100 hover:text-red-600 rounded transition-all opacity-0 group-hover:opacity-100">
                                        <X className="w-4 h-4" />
                                    </button>
                                </div>
                            ))}
                        </div>
                    </div>
                )}

                {/* Action Button */}
                {files.length > 0 && status !== "SUCCESS" && (
                    <div className="flex justify-center">
                        <button
                            onClick={(e) => {
                                e.stopPropagation();
                                handleUpload();
                            }}
                            disabled={status === "UPLOADING"}
                            className="flex items-center gap-2 px-12 py-4 bg-primary text-primary-foreground rounded-full font-bold shadow-xl hover:scale-105 transition-all disabled:opacity-50"
                        >
                            {status === "UPLOADING" ? (
                                <>
                                    <Loader2 className="w-5 h-5 animate-spin" />
                                    Analyzing {files.length} Files...
                                </>
                            ) : (
                                <>
                                    <Upload className="w-5 h-5" />
                                    Start Analysis Pipeline
                                </>
                            )}
                        </button>
                    </div>
                )}

                {/* Results Card */}
                {status === "SUCCESS" && result && (
                    <div className="bg-card text-slate-900 p-8 rounded-2xl shadow-sm border border-slate-200 dark:border-slate-800 animate-in slide-in-from-bottom-4 fade-in">
                        <div className="flex items-center gap-3 mb-6">
                            <CheckCircle className={`w-8 h-8 ${result.confidence === "PROCESSING" ? "text-blue-500 animate-pulse" : "text-green-500"}`} />
                            <div>
                                <h3 className="text-xl font-bold">
                                    {result.confidence === "PROCESSING" ? "Analysis in Progress" : "Batch Analysis Complete"}
                                </h3>
                                <p className="text-slate-500">
                                    {result.confidence === "PROCESSING"
                                        ? "Your files are being processed in the background. You can stay here or go to the dashboard."
                                        : `All ${files.length} files processed into the Knowledge Graph.`}
                                </p>
                            </div>
                        </div>

                        <div className="grid grid-cols-2 gap-6">
                            <div className="bg-white/50 p-4 rounded-xl border border-slate-100">
                                <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">Analysis Scope</span>
                                <div className="text-lg font-semibold mt-1">{result.document_type}</div>
                            </div>
                            <div className="bg-white/50 p-4 rounded-xl border border-slate-100">
                                <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">Identified Origin</span>
                                <div className="text-lg font-semibold mt-1">{result.supplier}</div>
                            </div>
                            <div className="col-span-2 bg-white/50 p-4 rounded-xl border border-slate-100">
                                <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">Total Impact Detected</span>
                                <div className="text-2xl font-black mt-1 text-primary">{result.extracted_data}</div>
                            </div>
                        </div>

                        <div className="mt-8 flex gap-4">
                            <button
                                onClick={() => {
                                    setFiles([]);
                                    setStatus("IDLE");
                                    setResult(null);
                                    setAnomalies([]);
                                    setShowAnomalies(false);
                                }}
                                className="flex-1 py-3 border border-slate-300 rounded-lg font-medium hover:bg-slate-50 transition-colors"
                            >
                                Process New Batch
                            </button>
                            <Link
                                href="/"
                                className="flex-1 py-3 bg-slate-900 text-white rounded-lg font-medium flex items-center justify-center hover:bg-slate-800 transition-colors"
                            >
                                View Detailed Dashboard
                            </Link>
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
}
