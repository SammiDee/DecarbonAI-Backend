"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

// prevState is required by useActionState hook
// eslint-disable-next-line @typescript-eslint/no-explicit-any, @typescript-eslint/no-unused-vars
export async function login(prevState: any, formData: FormData) {
    const username = formData.get("username");
    const password = formData.get("password");

    if (username === "admin" && password === "admin") {
        // Set cookie valid for 1 day
        const cookieStore = await cookies();
        cookieStore.set("auth_token", "valid_session", {
            httpOnly: true,
            secure: process.env.NODE_ENV === "production",
            maxAge: 60 * 60 * 24, // 1 day
            path: "/",
        });
        redirect("/");
    } else {
        return { error: "Invalid credentials" };
    }
}

export async function logout() {
    const cookieStore = await cookies();
    cookieStore.delete("auth_token");
    redirect("/login");
}
