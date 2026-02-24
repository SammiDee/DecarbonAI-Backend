"use client";

import { useState, useEffect } from "react";
import Papa from "papaparse";
import { AuditLogItem } from "@/types/dashboard";
import { apiFetch, API_URL } from "@/lib/api";

export function TraceTable() {
    const [data, setData] = useState<AuditLogItem[]>([]);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        apiFetch(`${API_URL}/api/audit/csv?t=${Date.now()}`)
            .then((response) => {
                if (!response.ok) throw new Error("CSV not available");
                return response.text();
            })
            .then((csvString) => {
                Papa.parse<AuditLogItem>(csvString, {
                    header: true,
                    skipEmptyLines: true,
                    complete: (results) => {
                        setData(results.data);
                        setLoading(false);
                    },
                });
            })
            .catch((err) => {
                console.error("Failed to load CSV", err);
                setLoading(false);
            });
    }, []);

    if (loading) return <div>Loading Traceability Data...</div>;

    return (
        <div className="overflow-x-auto border rounded-xl shadow-sm bg-card">
            <table className="w-full text-sm text-left">
                <thead className="bg-muted text-muted-foreground uppercase text-xs">
                    <tr>
                        <th className="px-4 py-3">Process</th>
                        <th className="px-4 py-3">Resource</th>
                        <th className="px-4 py-3 text-center">Reconciled</th>
                        <th className="px-4 py-3 text-right">Qty</th>
                        <th className="px-4 py-3">Factor</th>
                        <th className="px-4 py-3 text-right">CO2 (kg)</th>
                    </tr>
                </thead>
                <tbody>
                    {data.slice(0, 50).map((row, index) => (
                        <tr key={index} className="border-b last:border-0 hover:bg-muted/50 transition-colors">
                            <td className="px-4 py-3 font-medium">{row.process}</td>
                            <td className="px-4 py-3 text-muted-foreground">{row.resource_name}</td>
                            <td className="px-4 py-3 text-center">
                                {row.consumed_ledger_id && row.data_quality !== "MISSING" ? (
                                    <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400" title={`Matched to Ledger ID: ${row.consumed_ledger_id}`}>
                                        ✓
                                    </span>
                                ) : row.consumed_ledger_id && row.data_quality === "MISSING" ? (
                                    <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400 font-bold" title={`Monetary Estimate (No Invoice) fallback from Ledger ID: ${row.consumed_ledger_id}`}>
                                        !
                                    </span>
                                ) : (
                                    <span className="text-muted-foreground/30">-</span>
                                )}
                            </td>
                            <td className="px-4 py-3 text-right font-mono">
                                {/* Fallback for quantity since backend sends computed totals mainly */}
                                {row.resource_qty ? Number(row.resource_qty).toLocaleString() : "-"} {row.resource_unit}
                            </td>
                            <td className="px-4 py-3 truncate max-w-[200px]" title={row.factor_name}>
                                {row.factor_name}
                            </td>
                            <td className="px-4 py-3 text-right font-bold text-primary">
                                {Number(row.computed_co2).toLocaleString(undefined, { maximumFractionDigits: 1 })}
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
            <div className="p-2 text-xs text-center text-muted-foreground bg-muted/20">
                Showing top 50 rows. Full audit pack available for download.
            </div>
        </div>
    );
}
