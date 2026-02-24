/**
 * Consultant Layout — shared nav for /consultant, /consultant/graph, /consultant/import
 */
import Link from "next/link";
import { logout } from "@/app/actions/auth";
import { getSessionFromCookies } from "@/lib/auth";
import { Leaf, Share2, Upload, LogOut, LayoutDashboard } from "lucide-react";

export const metadata = {
    title: "Consultant Cockpit — DecarbonAI",
};

export default async function ConsultantLayout({ children }: { children: React.ReactNode }) {
    const session = await getSessionFromCookies();

    return (
        <div className="min-h-screen flex flex-col">
            <nav className="sticky top-0 z-40 border-b border-slate-200 bg-white/80 backdrop-blur-sm dark:bg-slate-950/80 dark:border-slate-800">
                <div className="max-w-screen-2xl mx-auto px-6 h-14 flex items-center justify-between gap-6">
                    <Link href="/consultant" className="flex items-center gap-2 font-bold text-slate-900 dark:text-white">
                        <Leaf className="w-5 h-5 text-[#6fa574]" />
                        <span>DecarbonAI</span>
                        <span className="hidden sm:inline ml-2 text-xs font-medium px-2 py-0.5 rounded-full bg-[#6fa574]/15 text-[#6fa574]">
                            Consultant Cockpit
                        </span>
                    </Link>

                    <div className="flex items-center gap-1">
                        <Link href="/consultant" className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 rounded-lg transition-colors">
                            <LayoutDashboard className="w-4 h-4" /><span className="hidden sm:inline">Dashboard</span>
                        </Link>
                        <Link href="/consultant/graph" className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 rounded-lg transition-colors">
                            <Share2 className="w-4 h-4" /><span className="hidden sm:inline">Graph</span>
                        </Link>
                        <Link href="/consultant/import" className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 rounded-lg transition-colors">
                            <Upload className="w-4 h-4" /><span className="hidden sm:inline">Import</span>
                        </Link>
                    </div>

                    <div className="flex items-center gap-3">
                        {session.username && (
                            <span className="hidden sm:block text-xs text-slate-500">{session.username}</span>
                        )}
                        <form action={logout}>
                            <button type="submit" className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 rounded-lg transition-colors">
                                <LogOut className="w-4 h-4" /><span className="hidden sm:inline">Logout</span>
                            </button>
                        </form>
                    </div>
                </div>
            </nav>
            <main className="flex-1">{children}</main>
        </div>
    );
}
