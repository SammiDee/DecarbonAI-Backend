import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function middleware(request: NextRequest) {
    try {
        const token = request.cookies.get("auth_token");
        const isLoginPage = request.nextUrl.pathname === "/login";

        // Public paths (static assets, images, etc.)
        const isPublicPath =
            request.nextUrl.pathname.startsWith("/_next") ||
            request.nextUrl.pathname.startsWith("/data") || // Allow access to public data
            request.nextUrl.pathname.includes("."); // Files like favicon.ico

        if (isPublicPath) {
            return NextResponse.next();
        }

        // For the POC, we allow visiting the login page even if already authenticated
        // to make demos easier. We only keep the protection for other pages.

        // If user is NOT authenticated and tries to go anywhere else, redirect to login
        if (!token && !isLoginPage) {
            return NextResponse.redirect(new URL("/login", request.url));
        }

        return NextResponse.next();
    } catch (e) {
        console.error("Middleware Error:", e);
        return NextResponse.next();
    }
}

export const config = {
    matcher: ["/((?!api|_next/static|_next/image|favicon.ico).*)"],
};
