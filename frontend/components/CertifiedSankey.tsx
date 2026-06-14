"use client";

/**
 * CertifiedSankey — presentation-grade carbon flow diagram (visual only).
 *
 * Levels: Source (facture/poste) → Processus → Scope → Total certifié.
 * - Certified flows (physical proof) are coloured per scope; their ribbon width
 *   is proportional to kgCO2e but floored to a minimum so small flows (e.g. eau,
 *   66 kgCO2e vs gazole 3270) stay visible.
 * - Detected-but-unquantified posts (missing data) are shown as a separate
 *   dashed/grey group flowing into an "À valider" sink — never into the total.
 *
 * Pure rendering: consumes the audit report, computes no emissions.
 */

import { AuditOutput } from "@/types/dashboard";

interface Props {
    report: AuditOutput;
    /** Resource labels detected but not quantified (from trace_entries). */
    missingLabels: string[];
}

const SCOPE_COLORS: Record<string, string> = {
    "Scope 1": "#d9772b", // direct combustion
    "Scope 2": "#3b82f6", // electricity
    "Scope 3": "#16a34a", // other indirect
};
const MISSING_COLOR = "#94a3b8";

interface Flow {
    resource: string;
    process: string;
    scope: string;
    value: number;
}

function ribbon(x1: number, y1: number, x2: number, y2: number): string {
    const mx = (x1 + x2) / 2;
    return `M ${x1},${y1} C ${mx},${y1} ${mx},${y2} ${x2},${y2}`;
}

export function CertifiedSankey({ report, missingLabels }: Props) {
    // ── Derive certified flows from the scope breakdown (resource→process→scope) ──
    const flows: Flow[] = [];
    for (const scope of report.scope_breakdown || []) {
        for (const cat of scope.children || []) {
            for (const proc of cat.children || []) {
                for (const res of proc.children || []) {
                    if ((res.value || 0) > 0) {
                        flows.push({
                            resource: res.label,
                            process: proc.label,
                            scope: scope.label,
                            value: res.value,
                        });
                    }
                }
            }
        }
    }

    const total = flows.reduce((a, f) => a + f.value, 0);
    const totalT = (total / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 2 });
    const maxVal = Math.max(1, ...flows.map(f => f.value));

    // De-duplicate missing labels.
    const missing = Array.from(new Set(missingLabels)).slice(0, 6);

    // ── Geometry ──────────────────────────────────────────────────────────────
    const W = 940;
    const COL = { source: 250, process: 470, scope: 660, total: 830 };
    const rowH = 64;
    const topPad = 92;
    const certH = Math.max(flows.length, 1) * rowH;
    const missTop = topPad + certH + 56;
    const H = missTop + Math.max(missing.length, 1) * 46 + 50;

    const MIN_BAND = 9;
    const MAX_BAND = 60;
    const band = (v: number) => Math.max(MIN_BAND, (v / maxVal) * MAX_BAND);

    // y positions
    const srcY = (i: number) => topPad + i * rowH + rowH / 2;
    const processes = Array.from(new Set(flows.map(f => f.process)));
    const procY: Record<string, number> = {};
    processes.forEach(p => {
        const ys = flows.filter(f => f.process === p).map((_, idx) => idx);
        const idxs = flows.map((f, i) => (f.process === p ? i : -1)).filter(i => i >= 0);
        procY[p] = idxs.reduce((a, i) => a + srcY(i), 0) / idxs.length;
    });
    const scopes = Array.from(new Set(flows.map(f => f.scope)));
    const scopeY: Record<string, number> = {};
    scopes.forEach(s => {
        const idxs = flows.map((f, i) => (f.scope === s ? i : -1)).filter(i => i >= 0);
        scopeY[s] = idxs.reduce((a, i) => a + srcY(i), 0) / idxs.length;
    });
    const totalY = topPad + certH / 2;

    const nodeBox = (x: number, y: number, label: string, color: string, w = 150, sub?: string) => (
        <g>
            <rect x={x} y={y - 16} width={w} height={sub ? 40 : 32} rx={7}
                  fill="#fff" stroke={color} strokeWidth={2} />
            <text x={x + 10} y={sub ? y - 1 : y + 5} fontSize={12.5} fontWeight={600} fill="#0f172a">
                {label.length > 22 ? label.slice(0, 21) + "…" : label}
            </text>
            {sub && <text x={x + 10} y={y + 14} fontSize={10.5} fill="#64748b">{sub}</text>}
        </g>
    );

    return (
        <div className="w-full">
            {/* Title + headline total */}
            <div className="flex flex-wrap items-baseline justify-between gap-2 mb-1">
                <h3 className="text-base font-semibold text-slate-900">
                    Flux carbone — Source → Processus → Scope → Total
                </h3>
                <div className="text-sm text-slate-600">
                    Bilan certifié&nbsp;:&nbsp;
                    <span className="font-bold text-slate-900">{totalT} tCO₂e</span>
                    {report.carbon_intensity != null && (
                        <span className="text-slate-500">
                            {" "}· Intensité {report.carbon_intensity.toLocaleString("fr-FR", { maximumFractionDigits: 2 })} kgCO₂e/tonne
                        </span>
                    )}
                </div>
            </div>

            {/* Legend */}
            <div className="flex flex-wrap items-center gap-4 mb-2 text-xs text-slate-600">
                <span className="inline-flex items-center gap-1.5">
                    <span className="inline-block w-4 h-2.5 rounded-sm" style={{ background: SCOPE_COLORS["Scope 1"] }} /> Scope 1
                </span>
                <span className="inline-flex items-center gap-1.5">
                    <span className="inline-block w-4 h-2.5 rounded-sm" style={{ background: SCOPE_COLORS["Scope 2"] }} /> Scope 2
                </span>
                <span className="inline-flex items-center gap-1.5">
                    <span className="inline-block w-4 h-2.5 rounded-sm" style={{ background: SCOPE_COLORS["Scope 3"] }} /> Scope 3
                </span>
                <span className="inline-flex items-center gap-1.5 ml-2">
                    <span className="inline-block w-4 h-0 border-t-2 border-dashed" style={{ borderColor: MISSING_COLOR }} />
                    Détecté, à valider (quantité manquante — exclu du total)
                </span>
            </div>

            <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ minWidth: 760 }} role="img"
                 aria-label="Diagramme de Sankey des flux carbone certifiés">
                {/* Column headers */}
                {[["Source", COL.source], ["Processus", COL.process], ["Scope", COL.scope], ["Total", COL.total]].map(
                    ([t, x]) => (
                        <text key={t as string} x={(x as number) + 4} y={62} fontSize={11} fontWeight={700}
                              fill="#94a3b8" letterSpacing="0.05em">{(t as string).toUpperCase()}</text>
                    )
                )}

                {/* ── Certified ribbons ── */}
                {flows.map((f, i) => {
                    const c = SCOPE_COLORS[f.scope] || "#64748b";
                    const y = srcY(i);
                    const w = band(f.value);
                    return (
                        <g key={`cf-${i}`} opacity={0.55}>
                            <path d={ribbon(COL.source + 150, y, COL.process, procY[f.process])}
                                  stroke={c} strokeWidth={w} fill="none" strokeLinecap="round" />
                            <path d={ribbon(COL.process + 140, procY[f.process], COL.scope, scopeY[f.scope])}
                                  stroke={c} strokeWidth={w} fill="none" strokeLinecap="round" />
                            <path d={ribbon(COL.scope + 120, scopeY[f.scope], COL.total, totalY)}
                                  stroke={c} strokeWidth={w} fill="none" strokeLinecap="round" />
                        </g>
                    );
                })}

                {/* ── Missing (dashed) ribbons → À valider sink ── */}
                {missing.map((_, i) => {
                    const y = missTop + i * 46 + 14;
                    const sinkY = missTop + (Math.max(missing.length, 1) * 46) / 2;
                    return (
                        <path key={`mr-${i}`}
                              d={ribbon(COL.source + 150, y, COL.scope, sinkY)}
                              stroke={MISSING_COLOR} strokeWidth={5} fill="none"
                              strokeDasharray="6 5" opacity={0.7} strokeLinecap="round" />
                    );
                })}

                {/* ── Certified nodes ── */}
                {flows.map((f, i) => (
                    <g key={`sn-${i}`}>
                        {nodeBox(COL.source, srcY(i), f.resource,
                            SCOPE_COLORS[f.scope] || "#64748b", 150,
                            `${f.value.toLocaleString("fr-FR", { maximumFractionDigits: 0 })} kgCO₂e`)}
                    </g>
                ))}
                {processes.map(p => nodeBox(COL.process, procY[p], p, "#475569", 140))}
                {scopes.map(s => (
                    <g key={`scn-${s}`}>{nodeBox(COL.scope, scopeY[s], s, SCOPE_COLORS[s] || "#64748b", 120)}</g>
                ))}

                {/* Total node */}
                <g>
                    <rect x={COL.total} y={totalY - 24} width={100} height={48} rx={9}
                          fill="#0f172a" />
                    <text x={COL.total + 50} y={totalY - 3} fontSize={11} fill="#cbd5e1" textAnchor="middle">Certifié</text>
                    <text x={COL.total + 50} y={totalY + 14} fontSize={13.5} fontWeight={700} fill="#fff" textAnchor="middle">
                        {totalT} t
                    </text>
                </g>

                {/* Divider before missing block */}
                {missing.length > 0 && (
                    <>
                        <line x1={20} y1={missTop - 26} x2={W - 20} y2={missTop - 26}
                              stroke="#e2e8f0" strokeWidth={1} strokeDasharray="4 4" />
                        <text x={COL.source} y={missTop - 12} fontSize={11} fontWeight={700} fill={MISSING_COLOR}>
                            DÉTECTÉ, À VALIDER (quantité manquante)
                        </text>
                    </>
                )}

                {/* Missing source nodes */}
                {missing.map((m, i) => {
                    const y = missTop + i * 46 + 14;
                    return (
                        <g key={`mn-${i}`}>
                            <rect x={COL.source} y={y - 15} width={150} height={30} rx={7}
                                  fill="#f8fafc" stroke={MISSING_COLOR} strokeWidth={1.5}
                                  strokeDasharray="5 4" />
                            <text x={COL.source + 10} y={y + 4} fontSize={12} fontWeight={600} fill="#475569">
                                {m.length > 22 ? m.slice(0, 21) + "…" : m}
                            </text>
                        </g>
                    );
                })}
                {/* À valider sink */}
                {missing.length > 0 && (
                    <g>
                        {(() => {
                            const sinkY = missTop + (Math.max(missing.length, 1) * 46) / 2;
                            return (
                                <>
                                    <rect x={COL.scope} y={sinkY - 18} width={140} height={36} rx={8}
                                          fill="#f1f5f9" stroke={MISSING_COLOR} strokeWidth={1.5} strokeDasharray="5 4" />
                                    <text x={COL.scope + 70} y={sinkY + 5} fontSize={12} fontWeight={700}
                                          fill="#64748b" textAnchor="middle">À valider</text>
                                </>
                            );
                        })()}
                    </g>
                )}
            </svg>

            {/* Scale note */}
            <p className="text-[11px] text-slate-400 mt-1">
                Échelle : largeur du flux proportionnelle aux kgCO₂e (largeur minimale appliquée pour les petits flux comme l'eau).
                Les postes « à valider » sont signalés par le GapDetector et n'entrent pas dans le total certifié.
            </p>
        </div>
    );
}
