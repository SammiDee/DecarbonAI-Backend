"use client";

import { useActionState } from "react";
import { login } from "@/app/actions/auth"; // Correct import path
import { Lock } from "lucide-react";

// Use a simplified wrapper since useActionState generic typing can be tricky with Server Actions
// We'll trust the server action returns an object with an error key if failed.

export default function LoginPage() {

    const [state, formAction, isPending] = useActionState(login, null);

    return (
        <div className="min-h-screen flex items-center justify-center bg-background p-4">
            <div className="w-full max-w-md bg-card border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xl overflow-hidden p-8">
                <div className="flex flex-col items-center mb-8">
                    <div className="p-3 bg-primary/10 rounded-full mb-4">
                        <Lock className="w-8 h-8 text-primary" />
                    </div>
                    <h1 className="text-2xl font-bold text-slate-900">DecarbonAI</h1>
                    <p className="text-slate-500 text-sm">Please identify yourself</p>
                </div>

                <form action={formAction} className="space-y-4">
                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Username</label>
                        <input
                            name="username"
                            type="text"
                            required
                            className="w-full px-4 py-2 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-primary/50 text-slate-900 bg-white"
                            placeholder="Enter username"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Password</label>
                        <input
                            name="password"
                            type="password"
                            required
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
            </div>
        </div>
    );
}
