"use client";

import { useActionState } from "react";
import { login } from "@/app/actions/auth";
import { Lock, Leaf } from "lucide-react";

export default function LoginPage() {
    const [state, formAction, isPending] = useActionState(login, null);

    return (
        <div className="min-h-screen flex items-center justify-center bg-background p-4">
            <div className="w-full max-w-md bg-card border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xl overflow-hidden">

                {/* Brand header */}
                <div className="p-8 pb-0 flex flex-col items-center">
                    <div className="p-3 bg-primary/10 rounded-full mb-4">
                        <Leaf className="w-8 h-8 text-primary" />
                    </div>
                    <h1 className="text-2xl font-bold text-slate-900">DecarbonAI</h1>
                    <p className="text-slate-500 text-sm mt-1 mb-6">Please identify yourself</p>
                </div>

                {/* Form */}
                <form action={formAction} className="p-8 pt-4 space-y-4">
                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Username
                        </label>
                        <input
                            name="username"
                            type="text"
                            required
                            autoComplete="username"
                            className="w-full px-4 py-2 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-primary/50 text-slate-900 bg-white"
                            placeholder="consultant  or  sme"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Password
                        </label>
                        <input
                            name="password"
                            type="password"
                            required
                            autoComplete="current-password"
                            className="w-full px-4 py-2 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-primary/50 text-slate-900 bg-white"
                            placeholder="••••••••"
                        />
                    </div>

                    {state?.error && (
                        <div className="text-red-600 text-sm font-medium text-center p-2 bg-red-50 rounded-lg">
                            {state.error}
                        </div>
                    )}

                    <button
                        type="submit"
                        disabled={isPending}
                        className="w-full bg-primary hover:bg-primary/90 text-primary-foreground font-semibold py-2 rounded-lg transition-colors flex justify-center"
                    >
                        {isPending ? "Verifying..." : "Sign In"}
                    </button>
                </form>

                {/* Demo credential hints */}
                <div className="px-8 pb-8">
                    <div className="rounded-xl border border-[#cec9b3] bg-[#cec9b3]/20 p-4 space-y-2 text-xs text-slate-600">
                        <p className="font-semibold text-slate-700 uppercase tracking-wide flex items-center gap-1">
                            <Lock className="w-3 h-3" /> Demo credentials
                        </p>
                        <div className="grid grid-cols-2 gap-1">
                            <div>
                                <span className="font-medium text-[#6fa574]">Consultant Cockpit</span>
                                <br />
                                <code className="text-slate-500">consultant / consultant</code>
                            </div>
                            <div>
                                <span className="font-medium text-[#6fa574]">SME Dashboard</span>
                                <br />
                                <code className="text-slate-500">sme / sme</code>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
}
