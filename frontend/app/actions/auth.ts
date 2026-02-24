"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

/**
 * Mock credential store for the Priority 3 POC.
 * Production: replace with a real identity provider (Clerk, Auth0, NextAuth).
 *
 * consultant / consultant  → ROLE_CONSULTANT → /consultant
 * sme / sme               → ROLE_SME        → /sme/funding
 * admin / admin            → ROLE_CONSULTANT → /consultant  (legacy)
 */
const MOCK_USERS: Record<string, { role: "ROLE_CONSULTANT" | "ROLE_SME"; redirect: string }> = {
    consultant: { role: "ROLE_CONSULTANT", redirect: "/consultant" },
    admin: { role: "ROLE_CONSULTANT", redirect: "/consultant" },
    sme: { role: "ROLE_SME", redirect: "/sme/funding" },
};

const MOCK_PASSWORD: Record<string, string> = {
    consultant: "consultant",
    admin: "admin",
    sme: "sme",
};

// prevState is required by useActionState hook
// eslint-disable-next-line @typescript-eslint/no-explicit-any, @typescript-eslint/no-unused-vars
export async function login(prevState: any, formData: FormData) {
    const username = String(formData.get("username") ?? "");
    const password = String(formData.get("password") ?? "");

    const user = MOCK_USERS[username];
    const expectedPassword = MOCK_PASSWORD[username];

    if (user && expectedPassword && password === expectedPassword) {
        const cookieStore = await cookies();

        // auth token — checked by middleware for authentication
        cookieStore.set("auth_token", "valid_session", {
            httpOnly: true,
            secure: process.env.NODE_ENV === "production",
            maxAge: 60 * 60 * 24, // 1 day
            path: "/",
        });

        // role token — used for route-level authorisation
        cookieStore.set("user_role", user.role, {
            httpOnly: true,
            secure: process.env.NODE_ENV === "production",
            maxAge: 60 * 60 * 24,
            path: "/",
        });

        // username — displayed in UI headers
        cookieStore.set("username", username, {
            httpOnly: false, // readable by client-side for display
            secure: process.env.NODE_ENV === "production",
            maxAge: 60 * 60 * 24,
            path: "/",
        });

        redirect(user.redirect);
    }

    return { error: "Invalid credentials. Try consultant/consultant or sme/sme." };
}

export async function logout() {
    const cookieStore = await cookies();
    cookieStore.delete("auth_token");
    cookieStore.delete("user_role");
    cookieStore.delete("username");
    redirect("/login");
}
