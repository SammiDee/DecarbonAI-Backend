"use client";

import { useEffect, useState, useRef } from "react";
import dynamic from "next/dynamic";
import { ArrowLeft, Share2, ZoomIn, Filter } from "lucide-react";
import Link from "next/link";
import { apiFetch, API_URL } from "@/lib/api";

const ForceGraph2D = dynamic(() => import("react-force-graph-2d"), {
    ssr: false,
    loading: () => <div className="p-10 text-slate-400">Loading Graphics Engine...</div>,
});

const NODE_COLORS: Record<string, string> = {
    ProcessNode: "#4CAF50", ResourceNode: "#2196F3", EmissionFactorNode: "#FF9800",
    CarbonNode: "#F44336", SiteNode: "#9C27B0", FundingNode: "#FFD700", default: "#607D8B",
};

export default function GraphPage() {
    const [data, setData] = useState<any>(null);
    const [selectedNode, setSelectedNode] = useState<any>(null);
    const [width, setWidth] = useState(1200);
    const [height, setHeight] = useState(800);
    const graphRef = useRef<any>(null);
    const [status, setStatus] = useState<"LOADING" | "EMPTY" | "READY" | "PROCESSING">("LOADING");

    useEffect(() => {
        setWidth(window.innerWidth);
        setHeight(window.innerHeight);
        const handleResize = () => { setWidth(window.innerWidth); setHeight(window.innerHeight); };
        window.addEventListener("resize", handleResize);

        let interval: NodeJS.Timeout;
        const fetchData = () => {
            apiFetch(`${API_URL}/api/graph/raw`)
                .then(res => { if (!res.ok) { setStatus("EMPTY"); return null; } return res.json(); })
                .then(json => {
                    if (json) {
                        if (json.status === "processing") setStatus("PROCESSING");
                        else if (json.nodes) { setData({ nodes: [...json.nodes], links: json.edges.map((e: any) => ({ ...e })), metadata: json.metadata }); setStatus("READY"); }
                        else setStatus("EMPTY");
                    }
                })
                .catch(() => setStatus("EMPTY"));
        };
        fetchData();
        interval = setInterval(() => { if (status !== "READY") fetchData(); }, 5000);
        return () => { window.removeEventListener("resize", handleResize); clearInterval(interval); };
    }, [status]);

    if (status === "LOADING") return <div className="h-screen flex items-center justify-center bg-slate-950 text-white">Loading Graph Data...</div>;

    if (status === "PROCESSING") return (
        <div className="h-screen flex flex-col items-center justify-center bg-[#1a1a2e] text-white p-6 text-center">
            <div className="bg-slate-900/50 p-10 rounded-2xl shadow-xl border border-white/10 max-w-md animate-pulse">
                <ZoomIn className="w-10 h-10 text-blue-400 mx-auto mb-4" />
                <h1 className="text-3xl font-extrabold mb-4 text-blue-400">Génération du Graphe...</h1>
            </div>
        </div>
    );

    if (status === "EMPTY") return (
        <div className="h-screen flex flex-col items-center justify-center bg-background text-slate-900 p-6 text-center">
            <Share2 className="w-12 h-12 text-slate-300 mb-4" />
            <h1 className="text-2xl font-bold mb-3">Graphe vide</h1>
            <Link href="/consultant/import" className="px-6 py-2 bg-slate-900 text-white rounded-lg font-bold hover:bg-slate-800 transition-all">Aller à l'Import</Link>
        </div>
    );

    return (
        <div className="h-screen w-full bg-[#1a1a2e] text-white relative overflow-hidden">
            <div className="absolute top-0 left-0 right-0 z-10 p-4 flex justify-between items-start pointer-events-none">
                <div className="flex gap-4 pointer-events-auto">
                    <Link href="/consultant" className="p-3 bg-white/10 backdrop-blur rounded-full hover:bg-white/20 transition-colors">
                        <ArrowLeft className="w-6 h-6" />
                    </Link>
                    <div className="bg-black/40 backdrop-blur px-6 py-2 rounded-xl border border-white/10">
                        <h1 className="text-xl font-bold bg-gradient-to-r from-blue-400 to-purple-400 bg-clip-text text-transparent">Knowledge Graph</h1>
                        <div className="text-xs text-slate-400 flex gap-3">
                            <span>{data?.metadata?.node_count} Nodes</span><span>•</span><span>{data?.metadata?.edge_count} Edges</span>
                        </div>
                    </div>
                </div>
                <button className="p-2 bg-white/10 backdrop-blur rounded-lg hover:bg-white/20 pointer-events-auto" title="Filter"><Filter className="w-5 h-5" /></button>
            </div>

            <div className="absolute bottom-8 left-8 z-10 bg-black/60 backdrop-blur p-4 rounded-xl border border-white/10">
                <h3 className="text-sm font-semibold mb-2">Node Types</h3>
                <div className="space-y-1.5 text-xs">
                    {Object.entries(NODE_COLORS).map(([type, color]) =>
                        type !== "default" && (
                            <div key={type} className="flex items-center gap-2">
                                <div className="w-3 h-3 rounded-full" style={{ backgroundColor: color }} />
                                <span className="text-slate-300">{type.replace("Node", "")}</span>
                            </div>
                        )
                    )}
                </div>
            </div>

            {selectedNode && (
                <div className="absolute top-0 right-0 h-full w-80 bg-slate-900/95 backdrop-blur border-l border-white/10 p-6 z-20 shadow-2xl overflow-y-auto">
                    <div className="flex justify-between items-start mb-6">
                        <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-1 rounded" style={{ backgroundColor: `${NODE_COLORS[selectedNode.type]}20`, color: NODE_COLORS[selectedNode.type] }}>
                            {selectedNode.type}
                        </span>
                        <button onClick={() => setSelectedNode(null)} className="text-slate-400 hover:text-white">✕</button>
                    </div>
                    <h2 className="text-2xl font-bold mb-4">{selectedNode.label}</h2>
                    {selectedNode.properties && (
                        <div className="space-y-3">
                            {Object.entries(selectedNode.properties).map(([key, value]) => (
                                <div key={key} className="bg-white/5 p-3 rounded-lg border border-white/5">
                                    <div className="text-[10px] text-slate-400 uppercase mb-1">{key}</div>
                                    <div className="text-sm font-medium">{String(value)}</div>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            )}

            <ForceGraph2D
                ref={graphRef} graphData={data} width={width} height={height}
                backgroundColor="#1a1a2e" nodeLabel="label"
                nodeColor={(node: any) => NODE_COLORS[node.type] || NODE_COLORS["default"]}
                nodeRelSize={6} linkColor={() => "rgba(255,255,255,0.2)"}
                linkDirectionalArrowLength={3.5} linkDirectionalArrowRelPos={1}
                onNodeClick={(node) => { setSelectedNode(node); graphRef.current?.centerAt(node.x, node.y, 1000); graphRef.current?.zoom(4, 2000); }}
                onBackgroundClick={() => setSelectedNode(null)}
            />
        </div>
    );
}
