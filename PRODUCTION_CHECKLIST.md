# PRODUCTION_CHECKLIST.md — Multi-Tenant Production Deployment

This document tracks everything that must be done before going to production.
It covers infrastructure, GCP setup, environment variables, and frontend changes.

**Append a dated entry for each item as it is completed.**

---

## Status Legend
- `[ ]` — Not started
- `[/]` — In progress
- `[x]` — Done

---

## 1. Cloud SQL (PostgreSQL) — LangGraph Checkpointer

These steps are required for durable, multi-tenant state persistence.
Without this, the app falls back to in-memory `MemorySaver` (fine for local dev only).

- [ ] **Create Cloud SQL instance**
  ```bash
  gcloud sql instances create decarbonai-pg \
    --database-version=POSTGRES_15 \
    --region=europe-west1 \
    --tier=db-n1-standard-2
  ```
  > Use `db-f1-micro` for staging, `db-n1-standard-2` for production.

- [ ] **Create the database**
  ```bash
  gcloud sql databases create decarbonai --instance=decarbonai-pg
  ```

- [ ] **Create a dedicated DB user**
  ```bash
  gcloud sql users create decarbonai_user \
    --instance=decarbonai-pg \
    --password=<STRONG_PASSWORD>
  ```

- [ ] **Grant backend service account `Cloud SQL Client` IAM role**
  ```bash
  gcloud projects add-iam-policy-binding <PROJECT_ID> \
    --member="serviceAccount:<BACKEND_SA_EMAIL>" \
    --role="roles/cloudsql.client"
  ```

- [ ] **Set `DATABASE_URL` environment variable on backend**
  ```
  # For Cloud Run with Cloud SQL proxy:
  DATABASE_URL=postgresql://decarbonai_user:<PASSWORD>@/decarbonai?host=/cloudsql/<PROJECT_ID>:europe-west1:decarbonai-pg

  # For direct connection (staging):
  DATABASE_URL=postgresql://decarbonai_user:<PASSWORD>@<PUBLIC_IP>/decarbonai
  ```

- [ ] **Verify LangGraph runs `setup()` on startup** — `compile_workflow()` calls `PostgresSaver.setup()` automatically when `DATABASE_URL` is set.

---

## 2. Google Cloud Storage (GCS) — File Ingestion

Required to replace local file uploads with cloud-native ingestion.

- [ ] **Create GCS bucket (EU region, uniform access)**
  ```bash
  gsutil mb -l europe-west1 -b on gs://decarbonai-uploads-prod
  ```

- [ ] **Grant backend service account `Storage Object Viewer`**
  ```bash
  gcloud storage buckets add-iam-policy-binding gs://decarbonai-uploads-prod \
    --member="serviceAccount:<BACKEND_SA_EMAIL>" \
    --role="roles/storage.objectViewer"
  ```

- [ ] **Set `BUCKET_NAME` environment variable on backend**
  ```
  BUCKET_NAME=decarbonai-uploads-prod
  ```

- [ ] **Update upload action to write to GCS** (`frontend/app/actions/upload.ts`)
  - Currently: sends files to `/api/upload` which saves to local disk
  - Required: upload directly to GCS and pass `gs://` URIs to `/api/trigger`
  - Reference: `GCSMCPProvider` in `src/core/mcp.py` already handles reads

---

## 3. Backend Environment Variables

Set these on Cloud Run (or equivalent hosting):

| Variable | Value | Required |
|----------|-------|----------|
| `DATABASE_URL` | `postgresql://...` | ✅ Yes |
| `BUCKET_NAME` | `decarbonai-uploads-prod` | ✅ Yes |
| `PROJECT_ID` | GCP project ID | ✅ Yes |
| `LOCATION` | `us-central1` | ✅ Yes |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to SA key (or use Workload Identity) | Usually not needed with Cloud Run |

---

## 4. Frontend Environment Variables

Set in `.env.production` or hosting platform (Vercel / Cloud Run / Firebase Hosting):

| Variable | Value | Notes |
|----------|-------|-------|
| `NEXT_PUBLIC_API_URL` | `https://api.decarbonai.com` | Your backend URL |
| `NEXT_PUBLIC_TENANT_ID` | Partner ID | POC: `demo_tenant`. Prod: from auth session |
| `NEXT_PUBLIC_CLIENT_ID` | Client SME ID | POC: `demo_client`. Prod: from auth session |
| `BACKEND_URL` | `http://backend:8000` | Server-side (internal) |

> **Important:** In production, `NEXT_PUBLIC_TENANT_ID` and `NEXT_PUBLIC_CLIENT_ID`
> must come from the **authenticated user's session**, not env vars.
> Replace `tenantHeaders` in `frontend/lib/api.ts` with session-based values.

---

## 5. Frontend — Auth-Based Tenant Context (Production Only)

When real multi-tenancy is needed (multiple partners using the platform):

- [ ] **Integrate an auth provider** (recommended: Clerk or NextAuth)
- [ ] **Store `tenant_id` and `client_id` in the JWT/session** (set during onboarding)
- [ ] **Update `frontend/lib/api.ts`** to read from session instead of env:
  ```typescript
  // Replace static env vars with:
  import { auth } from "@clerk/nextjs";
  const { tenantId, clientId } = auth().sessionClaims;
  ```

---

## 6. Security Hardening

- [ ] **Add CORS configuration** to FastAPI for frontend domain
  ```python
  app.add_middleware(CORSMiddleware, allow_origins=["https://app.decarbonai.com"])
  ```
- [ ] **Add rate limiting** per tenant to prevent abuse
- [ ] **Rotate all secrets** before go-live (DB passwords, API keys)
- [ ] **Enable Cloud Audit Logging** on the GCS bucket and Cloud SQL instance
- [ ] **Set `httpOnly` + `secure` on session cookies** (already done in `auth.ts`)

---

## 7. Testing Before Launch

- [ ] Run `pytest tests/test_multi_tenancy.py` — must pass 22/22
- [ ] End-to-end curl test with real `X-Tenant-ID`/`X-Client-ID` headers
- [ ] Verify cross-tenant isolation: create 2 tenants, confirm A cannot see B's data
- [ ] Load test with 3+ concurrent pipelines to verify no deadlocks

---

*Last updated: 2026-02-20*
*Append a dated ✅ entry below each item when completed.*
