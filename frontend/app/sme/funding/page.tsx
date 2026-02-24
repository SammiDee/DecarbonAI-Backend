/**
 * SME Funding Page — Server Component
 * Renders at /sme/funding. No Sankey, No graph, No technical imports.
 */
import { FundingScanner } from "@/components/FundingScanner";
import { Leaf, Sparkles } from "lucide-react";

export const metadata = {
    title: "My Green Funding — DecarbonAI",
};

export default function FundingPage() {
    return (
        <div className="max-w-screen-xl mx-auto px-6 py-10 space-y-10">
            <section className="text-center space-y-4 pt-4">
                <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-[#6fa574]/15 text-[#4a7a55] text-sm font-semibold mb-2">
                    <Sparkles className="w-4 h-4" />
                    AI-Powered Grant Matching
                </div>
                <h1 className="text-4xl sm:text-5xl font-black text-slate-900 leading-tight">
                    Your Green Funding<br /><span className="text-[#6fa574]">Opportunities</span>
                </h1>
                <p className="text-lg text-slate-600 max-w-2xl mx-auto">
                    Based on your company's carbon hotspots, our AI has identified the grants and subsidies most likely to fund your decarbonisation journey.
                </p>
                <div className="flex flex-wrap items-center justify-center gap-4 pt-2">
                    {["ADEME", "BPI France", "EU Green Deal", "ADEC"].map(badge => (
                        <span key={badge} className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full border border-[#cec9b3] text-xs font-medium text-slate-500 bg-white">
                            <Leaf className="w-3 h-3 text-[#6fa574]" />{badge}
                        </span>
                    ))}
                </div>
            </section>

            <section>
                <div className="flex items-center justify-between mb-6">
                    <h2 className="text-xl font-bold text-slate-800">Matched Opportunities</h2>
                    <span className="text-xs text-slate-400">Updated automatically after each analysis</span>
                </div>
                <FundingScanner />
            </section>

            <section className="rounded-2xl border border-[#cec9b3]/60 bg-white p-6 flex flex-col sm:flex-row items-center gap-4">
                <div className="w-12 h-12 rounded-full bg-[#6fa574]/15 flex items-center justify-center flex-shrink-0">
                    <Sparkles className="w-6 h-6 text-[#6fa574]" />
                </div>
                <div>
                    <p className="font-semibold text-slate-800">How does this work?</p>
                    <p className="text-sm text-slate-500 mt-0.5">
                        Our AI analyses your carbon emission hotspots and cross-references them against hundreds of public and private funding programmes. Each card shows the grant most relevant to <em>your specific</em> situation and explains why.
                    </p>
                </div>
            </section>
        </div>
    );
}
