"use client";

import { ResponsiveSankey } from "@nivo/sankey";
import { SankeyData } from "@/types/dashboard";

interface SankeyChartProps {
    data: SankeyData;
}

export function SankeyChart({ data }: SankeyChartProps) {
    if (!data || data.nodes.length === 0) {
        return <div className="text-center p-10 text-muted-foreground">No data available for Sankey diagram.</div>;
    }

    return (
        <div style={{ height: 500 }}>
            <ResponsiveSankey
                data={data}
                margin={{ top: 20, right: 20, bottom: 20, left: 20 }}
                align="justify"
                colors={{ scheme: "category10" }}
                // @ts-ignore
                label={(n: any) => n.label || n.id}
                nodeOpacity={1}
                nodeHoverOthersOpacity={0.35}
                nodeThickness={18}
                nodeSpacing={24}
                nodeBorderWidth={0}
                nodeBorderColor={{
                    from: "color",
                    modifiers: [["darker", 0.8]],
                }}
                linkOpacity={0.5}
                linkHoverOthersOpacity={0.1}
                linkContract={3}
                enableLinkGradient={true}
                labelPosition="outside"
                labelOrientation="horizontal"
                labelPadding={16}
                labelTextColor={{
                    from: "color",
                    modifiers: [["darker", 1]],
                }}
                linkTooltip={({ link }) => (
                    <div className="bg-card p-2 border border-slate-200 dark:border-slate-700 rounded shadow-md text-xs text-slate-900">
                        {/* Safe access to label, fall back to ID if needed, though Nivo usually resolves objects */}
                        <strong>{link.source.label || link.source.id} → {link.target.label || link.target.id}</strong>
                        <div className="text-slate-700">
                            {link.value.toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} kgCO2e
                        </div>
                    </div>
                )}
            />
        </div>
    );
}
