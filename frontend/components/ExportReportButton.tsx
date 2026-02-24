"use client";

import { useState } from "react";
import { FileDown, Loader2, CheckCircle2, AlertCircle } from "lucide-react";
import { apiFetch, API_URL } from "@/lib/api";

type ExportState = "idle" | "loading" | "success" | "error";

interface ExportReportButtonProps {
    /** Client identifier used to construct the download URL. */
    clientId?: string;
    /** Tenant identifier used to construct the download URL. */
    tenantId?: string;
}

/**
 * ExportReportButton — Priority 5: Compliance PDF Export
 *
 * Fetches the PDF report from the backend and triggers a browser download
 * without reloading the page. Uses apiFetch() for automatic tenant-header
 * injection as required by the multi-tenant architecture.
 *
 * States: idle → loading → success | error
 */
export function ExportReportButton({
    clientId = process.env.NEXT_PUBLIC_CLIENT_ID || "demo_client",
    tenantId = process.env.NEXT_PUBLIC_TENANT_ID || "demo_tenant",
}: ExportReportButtonProps) {
    const [state, setState] = useState<ExportState>("idle");

    const handleExport = async () => {
        if (state === "loading") return;

        setState("loading");

        try {
            const res = await apiFetch(
                `${API_URL}/api/report/pdf/${tenantId}/${clientId}`
            );

            if (!res.ok) {
                const errBody = await res.json().catch(() => ({}));
                console.error("[ExportReportButton] Backend error:", errBody);
                setState("error");
                // Auto-reset after 4 s so user can retry
                setTimeout(() => setState("idle"), 4000);
                return;
            }

            // Build a temporary anchor to trigger the file download
            const blob = await res.blob();
            const url = URL.createObjectURL(blob);
            const anchor = document.createElement("a");

            // Use the filename from Content-Disposition if available
            const disposition = res.headers.get("Content-Disposition");
            const match = disposition?.match(/filename="?([^"]+)"?/);
            anchor.download = match?.[1] ?? `DecarbonAI_Report_${clientId}.pdf`;
            anchor.href = url;

            document.body.appendChild(anchor);
            anchor.click();
            document.body.removeChild(anchor);

            // Clean up the object URL after a short delay
            setTimeout(() => URL.revokeObjectURL(url), 5000);

            setState("success");
            // Auto-reset to idle so the button is reusable
            setTimeout(() => setState("idle"), 4000);
        } catch (err) {
            console.error("[ExportReportButton] Network error:", err);
            setState("error");
            setTimeout(() => setState("idle"), 4000);
        }
    };

    // ── Visual states ──────────────────────────────────────────────────────
    const config: Record<
        ExportState,
        { label: string; icon: React.ReactNode; classes: string }
    > = {
        idle: {
            label: "Export Certified Report (PDF)",
            icon: <FileDown className="w-4 h-4" />,
            classes:
                "bg-[#6fa574] text-white hover:bg-[#5c8e62] border-[#5c8e62]",
        },
        loading: {
            label: "Generating PDF…",
            icon: <Loader2 className="w-4 h-4 animate-spin" />,
            classes:
                "bg-[#6fa574]/70 text-white cursor-not-allowed border-[#6fa574]/50",
        },
        success: {
            label: "Downloaded!",
            icon: <CheckCircle2 className="w-4 h-4" />,
            classes:
                "bg-green-100 text-green-700 border-green-200",
        },
        error: {
            label: "Export Failed — Retry",
            icon: <AlertCircle className="w-4 h-4" />,
            classes:
                "bg-red-100 text-red-700 border-red-200",
        },
    };

    const { label, icon, classes } = config[state];

    return (
        <button
            id="export-report-btn"
            onClick={handleExport}
            disabled={state === "loading"}
            title={
                state === "idle"
                    ? "Generate a certified ISO 14064 / Bilan Carbone® v8 PDF report"
                    : undefined
            }
            className={`
                flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium
                border transition-all duration-200
                ${classes}
                ${state === "loading" ? "" : "hover:scale-[1.02] active:scale-[0.98]"}
            `}
        >
            {icon}
            {label}
        </button>
    );
}
