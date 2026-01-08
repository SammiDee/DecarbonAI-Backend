"use server";

const BACKEND_URL = "http://127.0.0.1:8000";

export async function sendChatMessage(message: string) {
    try {
        const response = await fetch("http://127.0.0.1:8000/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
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
