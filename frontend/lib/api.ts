/**
 * Shared API client for DecarbonAI frontend.
 *
 * Automatically injects X-Tenant-ID and X-Client-ID headers on every request.
 * These are required by the backend multi-tenancy layer introduced in the
 * 2026-02-20 migration.
 *
 * In this POC phase, tenant/client IDs are sourced from environment variables:
 *   NEXT_PUBLIC_TENANT_ID  (client-side, default: "demo_tenant")
 *   NEXT_PUBLIC_CLIENT_ID  (client-side, default: "demo_client")
 *
 * In production, replace these with values from your auth session
 * (e.g. Clerk session claims, NextAuth JWT, etc.).
 */

export const API_URL =
    process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const TENANT_ID =
    process.env.NEXT_PUBLIC_TENANT_ID || "demo_tenant";

const CLIENT_ID =
    process.env.NEXT_PUBLIC_CLIENT_ID || "demo_client";

/**
 * Drop-in replacement for fetch() that injects tenant headers.
 *
 * Usage:
 *   import { apiFetch, API_URL } from "@/lib/api";
 *   const res = await apiFetch(`${API_URL}/api/status`);
 */
export function apiFetch(url: string, options: RequestInit = {}): Promise<Response> {
    return fetch(url, {
        ...options,
        headers: {
            "X-Tenant-ID": TENANT_ID,
            "X-Client-ID": CLIENT_ID,
            // Allow callers to override or extend headers
            ...(options.headers ?? {}),
        },
    });
}

/**
 * Tenant headers object — use when you need to spread into an existing
 * headers object (e.g. in server actions that build their own fetch options).
 */
export const tenantHeaders = {
    "X-Tenant-ID": TENANT_ID,
    "X-Client-ID": CLIENT_ID,
} as const;
