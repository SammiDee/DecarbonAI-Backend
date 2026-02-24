import Link from "next/link";
import { Leaf, LogOut, LayoutDashboard, Banknote } from "lucide-react";
import { logout } from "@/app/actions/auth";
import { getSessionFromCookies } from "@/lib/auth";

export const metadata = {
    title: "My Dashboard — DecarbonAI",
};

export default async function SMELayout({ children }: { children: React.ReactNode }) {
    const session = await getSessionFromCookies();

    return (
        <div className="min-h-screen flex flex-col bg-[#f9f7f3]">
            <nav className="sticky top-0 z-40 border-b border-[#cec9b3]/60 bg-white/90 backdrop-blur-sm">
                <div className="max-w-screen-xl mx-auto px-6 h-14 flex items-center justify-between">
                    <div className="flex items-center gap-6">
                        <div className="flex items-center gap-2 border-r border-slate-200 pr-6">
                            <Leaf className="w-5 h-5 text-[#6fa574]" />
                            <span className="font-bold text-slate-900">DecarbonAI</span>
                        </div>
                        <div className="hidden sm:flex items-center gap-1">
                            <Link href="/sme/dashboard" className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition-colors">
                                <LayoutDashboard className="w-4 h-4" /> Footprint
                            </Link>
                            <Link href="/sme/funding" className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-slate-600 hover:text-[#4a7a55] hover:bg-[#6fa574]/10 rounded-lg transition-colors">
                                <Banknote className="w-4 h-4" /> Funding
                            </Link>
                        </div>
                    </div>
                    <div className="flex items-center gap-3">
                        {session.username && (
                            <span className="hidden sm:block text-xs text-slate-500">
                                Welcome, <span className="font-medium text-slate-700 capitalize">{session.username}</span>
                            </span>
                        )}
                        <form action={logout}>
                            <button type="submit" className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 rounded-lg transition-colors">
                                <LogOut className="w-4 h-4" /><span className="hidden sm:inline">Logout</span>
                            </button>
                        </form>
                    </div>
                </div>
                {/* Mobile Navigation Row */}
                <div className="sm:hidden border-t border-slate-100">
                    <div className="flex items-center justify-around py-2">
                        <Link href="/sme/dashboard" className="flex flex-col items-center gap-1 text-xs font-medium text-slate-600">
                            <LayoutDashboard className="w-4 h-4" /> Footprint
                        </Link>
                        <Link href="/sme/funding" className="flex flex-col items-center gap-1 text-xs font-medium text-slate-600">
                            <Banknote className="w-4 h-4" /> Funding
                        </Link>
                    </div>
                </div>
            </nav>
            <main className="flex-1">{children}</main>
            <footer className="border-t border-[#cec9b3]/40 py-4 text-center text-xs text-slate-400">
                Powered by DecarbonAI — Carbon Intelligence for a Greener Future
            </footer>
        </div>
    );
}
