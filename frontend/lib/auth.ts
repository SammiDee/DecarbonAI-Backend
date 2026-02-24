/**
 * auth.ts — Mock session provider for DecarbonAI (Priority 3)
 *
 * Reads the `auth_token` and `user_role` cookies to return a typed session
 * object.  In production this would be replaced by a real auth provider
 * (Clerk, Auth0, NextAuth, etc.).
 *
 * Usage in middleware:
 *   import { getSession } from "@/lib/auth";
 *   const session = getSession(request);
 *
 * Usage in Server Components:
 *   import { cookies } from "next/headers";
 *   import { getSessionFromCookies } from "@/lib/auth";
 *   const session = await getSessionFromCookies();
 */

import type { NextRequest } from "next/server";

export type UserRole = "ROLE_CONSULTANT" | "ROLE_SME";

export interface Session {
    authenticated: boolean;
    role: UserRole | null;
    username: string | null;
}

const UNAUTHENTICATED: Session = {
    authenticated: false,
    role: null,
    username: null,
};

/**
 * Read session from a NextRequest (used in middleware).
 * Works synchronously — no async needed for cookie access in middleware.
 */
export function getSession(request: NextRequest): Session {
    const token = request.cookies.get("auth_token")?.value;
    if (!token) return UNAUTHENTICATED;

    const role = request.cookies.get("user_role")?.value as UserRole | undefined;
    const username = request.cookies.get("username")?.value ?? null;

    return {
        authenticated: true,
        role: role ?? null,
        username,
    };
}

/**
 * Read session from the Next.js cookie store (used in Server Components /
 * Server Actions).  Must be called inside a server context.
 */
export async function getSessionFromCookies(): Promise<Session> {
    // Dynamic import avoids bundling next/headers into middleware
    const { cookies } = await import("next/headers");
    const cookieStore = await cookies();

    const token = cookieStore.get("auth_token")?.value;
    if (!token) return UNAUTHENTICATED;

    const role = cookieStore.get("user_role")?.value as UserRole | undefined;
    const username = cookieStore.get("username")?.value ?? null;

    return {
        authenticated: true,
        role: role ?? null,
        username,
    };
}
