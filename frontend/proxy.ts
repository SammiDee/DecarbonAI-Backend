import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { getSession } from "@/lib/auth";

export function proxy(request: NextRequest) {
    try {
        const { pathname } = request.nextUrl;

        // ── 1. Public paths — skip all auth logic ─────────────────────────────
        const isPublicPath =
            pathname.startsWith("/_next") ||
            pathname.startsWith("/data") ||
            pathname.includes(".");            // favicon.ico, etc.

        if (isPublicPath) return NextResponse.next();

        // ── 2. Read session ────────────────────────────────────────────────────
        const session = getSession(request);
        const isLoginPage = pathname === "/login";

        // Not authenticated → send to login (except the login page itself)
        if (!session.authenticated && !isLoginPage) {
            return NextResponse.redirect(new URL("/login", request.url));
        }

        // Already authenticated → root "/" redirects based on role
        if (session.authenticated && pathname === "/") {
            const dest =
                session.role === "ROLE_SME" ? "/sme/funding" : "/consultant";
            return NextResponse.redirect(new URL(dest, request.url));
        }

        // ── 3. Consultant-only routes (/consultant/*) ─────────────────────────
        if (pathname.startsWith("/consultant")) {
            if (session.role !== "ROLE_CONSULTANT") {
                // SME tried to access consultant area → back to login
                return NextResponse.redirect(new URL("/login", request.url));
            }
        }

        // ── 4. SME-only routes (/sme/*) ───────────────────────────────────────
        if (pathname.startsWith("/sme")) {
            if (session.role !== "ROLE_SME") {
                // Consultant tried to access SME area → back to login
                return NextResponse.redirect(new URL("/login", request.url));
            }
        }

        return NextResponse.next();
    } catch (e) {
        console.error("Proxy Error:", e);
        return NextResponse.next();
    }
}

export const config = {
    matcher: ["/((?!api|_next/static|_next/image|favicon.ico).*)"],
};

