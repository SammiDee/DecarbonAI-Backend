"use server";

// Use environment variable with fallback for local development
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

// Hardcoded for POC — in production read from auth session (Clerk/NextAuth JWT)
const TENANT_HEADERS = {
    "X-Tenant-ID": process.env.TENANT_ID || "demo_tenant",
    "X-Client-ID": process.env.CLIENT_ID || "demo_client",
};

export async function uploadFiles(formData: FormData) {
    try {
        const files = formData.getAll("file") as File[];
        if (files.length === 0) throw new Error("No files provided");

        const fileUris: string[] = [];
        let lastFilename = "";

        console.log(`Starting upload for ${files.length} files...`);
        // 1. Upload each file
        for (const file of files) {
            const singleFormData = new FormData();
            singleFormData.append("file", file);

            const uploadRes = await fetch(`${BACKEND_URL}/api/upload`, {
                method: "POST",
                headers: { ...TENANT_HEADERS },
                body: singleFormData,
            });

            if (!uploadRes.ok) throw new Error(`Upload failed for ${file.name}`);
            const uploadData = await uploadRes.json();
            fileUris.push(uploadData.uri);
            lastFilename = uploadData.filename;
        }

        // 2. Trigger pipeline once with all URIs
        console.log("Triggering backend pipeline (background)...");
        const triggerRes = await fetch(`${BACKEND_URL}/api/trigger`, {
            method: "POST",
            headers: { "Content-Type": "application/json", ...TENANT_HEADERS },
            body: JSON.stringify({ file_uris: fileUris }),
        });

        if (!triggerRes.ok) throw new Error("Pipeline trigger failed");
        const triggerData = await triggerRes.json();

        // NOTE: Removed revalidatePath("/") which was causing page reload
        // The dashboard will fetch fresh data when user navigates to it

        return {
            success: true,
            status: "STARTED",
            message: `Background analysis started for ${files.length} file(s)`,
            details: {
                document_type: "Batch Analysis",
                supplier: files.length > 1 ? "Multiple Suppliers" : lastFilename.split("_").slice(1).join("_"),
                extracted_data: "Analysis in progress...",
                confidence: "PROCESSING"
            }
        };
    } catch (error: any) {
        console.error("Batch upload error:", error);
        return { success: false, message: error.message };
    }
}
