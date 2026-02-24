"use server";

// Use environment variable with fallback for local development
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

// Hardcoded for POC — in production read from auth session (Clerk/NextAuth JWT)
const TENANT_HEADERS = {
    "X-Tenant-ID": process.env.TENANT_ID || "demo_tenant",
    "X-Client-ID": process.env.CLIENT_ID || "demo_client",
};


export async function sendChatMessage(message: string) {
    try {
        const response = await fetch(`${BACKEND_URL}/api/chat`, {
            method: "POST",
            headers: { "Content-Type": "application/json", ...TENANT_HEADERS },
            body: JSON.stringify({ message }),
        });


        if (!response.ok) throw new Error("Chat service unavailable");
        return await response.json();
    } catch (error) {
        console.error("Chat error:", error);
        return {
            answer: "I'm having trouble connecting to the analysis server. Please ensure the backend is running.",
            suggested_viz: null
        };
    }
}
