/**
 * Root page — Server Component (no "use client").
 *
 * Reads the user's role cookie and redirects them to their interface:
 *   ROLE_CONSULTANT → /consultant  (Carbon Audit Cockpit)
 *   ROLE_SME        → /sme/funding (Green Funding Dashboard)
 *   Not authed      → /login       (handled by middleware, but belt-and-suspenders)
 */
import { redirect } from "next/navigation";
import { getSessionFromCookies } from "@/lib/auth";

export default async function RootPage() {
  const session = await getSessionFromCookies();

  if (!session.authenticated) {
    redirect("/login");
  }

  if (session.role === "ROLE_SME") {
    redirect("/sme/dashboard");
  }

  // Default: consultants and legacy admin users
  redirect("/consultant");
}
