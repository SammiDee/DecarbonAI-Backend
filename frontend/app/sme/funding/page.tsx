/**
 * SME Funding Page — Server Component
 * Renders at /sme/funding. No Sankey, No graph, No technical imports.
 */
import { FundingScanner } from "@/components/FundingScanner";
import { Leaf, Sparkles } from "lucide-react";

export const metadata = {
    title: "Mes financements verts — DecarbonAI",
};

export default function FundingPage() {
    return (
        <div className="max-w-screen-xl mx-auto px-6 py-10 space-y-10">
            <section className="text-center space-y-4 pt-4">
                <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-[#6fa574]/15 text-[#4a7a55] text-sm font-semibold mb-2">
                    <Sparkles className="w-4 h-4" />
                    Mise en correspondance des aides par IA
                </div>
                <h1 className="text-4xl sm:text-5xl font-black text-slate-900 leading-tight">
                    Vos opportunités de<br /><span className="text-[#6fa574]">financement vert</span>
                </h1>
                <p className="text-lg text-slate-600 max-w-2xl mx-auto">
                    À partir des principaux postes d'émission de votre exploitation, notre IA a identifié les aides et subventions les plus susceptibles de financer votre décarbonation.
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
                    <h2 className="text-xl font-bold text-slate-800">Opportunités correspondantes</h2>
                    <span className="text-xs text-slate-400">Mises à jour automatiquement après chaque analyse</span>
                </div>
                <FundingScanner />
            </section>

            <section className="rounded-2xl border border-[#cec9b3]/60 bg-white p-6 flex flex-col sm:flex-row items-center gap-4">
                <div className="w-12 h-12 rounded-full bg-[#6fa574]/15 flex items-center justify-center flex-shrink-0">
                    <Sparkles className="w-6 h-6 text-[#6fa574]" />
                </div>
                <div>
                    <p className="font-semibold text-slate-800">Comment ça marche ?</p>
                    <p className="text-sm text-slate-500 mt-0.5">
                        Notre IA analyse vos principaux postes d'émission et les croise avec des centaines de programmes de financement publics et privés. Chaque carte présente l'aide la plus pertinente pour <em>votre</em> situation et explique pourquoi.
                    </p>
                </div>
            </section>
        </div>
    );
}
