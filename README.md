# DecarbonAI — White-Label Carbon Accounting Platform

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.13+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Next.js-15-000000?style=for-the-badge&logo=next.js&logoColor=white" alt="Next.js">
  <img src="https://img.shields.io/badge/Google_Cloud-4285F4?style=for-the-badge&logo=google-cloud&logoColor=white" alt="GCP">
  <img src="https://img.shields.io/badge/LangGraph-1.0+-FF6B35?style=for-the-badge" alt="LangGraph">
</p>

<p align="center">
  <a href="[https://drive.google.com/file/d/1PYVxgRCPxUbAGefvZ_7frJ_l5jRQM3zn/view?usp=share_link](https://drive.google.com/file/d/1bgYuOcox07Kobk7EYy0pXXvY3a8nK0UD/view)">
    <img src="https://img.shields.io/badge/🎬_Watch_Demo-FF0000?style=for-the-badge" alt="Demo Video">
  </a>
</p>

## Abstract

**DecarbonAI** is a white-label (marque blanche) B2B2B carbon accounting platform designed for **consulting firms** and **ESG advisory agencies** that want to offer an AI-powered carbon audit service to their SME clients — under their own brand, without building the technology themselves.

Built on a **Knowledge Graph** architecture, every carbon calculation is fully traceable from source document through emission factor to final kgCO₂e value. The system implements a six-agent AI pipeline orchestrated by **LangGraph** and powered by **Google Vertex AI** (Gemini).

> *"No carbon result without complete traceability."*

---

## Business Model: B2B2B White-Label

```
┌──────────────────────────────────────────────────────────┐
│                      DecarbonAI                           │
│                  (Platform Provider)                      │
└───────────────────────┬──────────────────────────────────┘
                        │  Licenses platform (tenant_id)
                        ▼
┌──────────────────────────────────────────────────────────┐
│               Consulting Firm / ESG Agency                │
│              (White-label Partner / Tenant)               │
│   Uses the Consultant Cockpit to run audits               │
│   and prepare carbon reports for their clients            │
└───────────────────────┬──────────────────────────────────┘
                        │  Delivers results (client_id)
                        ▼
┌──────────────────────────────────────────────────────────┐
│                  SME / End Client                         │
│   Receives a branded dashboard to visualize their         │
│   carbon footprint and discover green funding             │
└──────────────────────────────────────────────────────────┘
```

Each tenant (consulting firm) is fully isolated. Their clients (SMEs) only see a clean, consultant-prepared view — no access to the technical audit tools.

---

## Dual Interface Architecture

The frontend is split into two completely separate, role-gated interfaces:

### 🔬 Consultant Cockpit (`/consultant`) — `ROLE_CONSULTANT`

The full technical audit environment for the ESG consultant managing the carbon assessment.

| Feature | Description |
|---------|-------------|
| **Sankey Diagram** | Interactive carbon flow visualization across Scopes 1/2/3 |
| **Knowledge Graph Explorer** | Force-directed graph of all nodes and edges |
| **Validation Queue** | Review & approve low-confidence AI emission factor mappings (`< 0.85`) |
| **Gap Resolution** | AI-generated smart questions to fill missing data; expert custom EF override |
| **Trace Table** | Full audit log with reconciliation status and document source for every flow |
| **Anomalies Modal** | Interactive viewer for AI-detected data quality warnings |
| **PDF Export** | One-click ISO 14064 / Bilan Carbone® v8 PDF report (white-labelled) |
| **AI Chat** | Conversational analyst powered by Vertex AI for ad-hoc queries |
| **Funding Panel** | Technical data-collection checklist per funding scheme |

### 🌱 SME Green Funding Dashboard (`/sme/funding`) — `ROLE_SME`

A clean, non-technical view for the SME end-client, focused purely on outcomes.

| Feature | Description |
|---------|-------------|
| **Funding Scanner** | Matched grant & subsidy opportunities (ADEME, CEE, Bpifrance) |
| **Readiness Score** | SVG gauge showing how ready the SME is to apply per scheme |
| **Application Timeline** | Step-by-step process + deadlines for each funding opportunity |
| **Bookmark & Save** | Persistent client-side saving of opportunities |
| **Carbon Summary** | High-level emissions overview without raw audit data |

---

## Key Features

- **Automated Document Ingestion** — PDF invoices and DGFiP FEC accounting exports are parsed, classified, and normalized via Gemini Vision + deterministic FEC parser
- **Blueprint-Driven Sector Architecture** — Sector-specific JSON blueprints (Bilan Carbone® v8) drive all LLM classifications without hardcoded rules. Add new sectors without touching Python code.
- **Knowledge Graph Engine** — NetworkX-based graph with strict auditability: every node has a traceable path to its source document
- **Emission Factor Mapping** — Multi-stage semantic search against ADEME Base Carbone with geographic, temporal, and domain-aware re-ranking
- **Gap Detection & Resolution** — AI proactively identifies missing data, generates contextual proposals, and supports human-in-the-loop validation with LangGraph checkpointing
- **Green Funding Engine** — Automatically matches carbon bottlenecks against a catalogue of public subsidies
- **Multi-Tenant Isolation** — Full data segregation between tenants and clients via composite keys: `{tenant_id}_{client_id}_{graph_id}`
- **Real-Time Pipeline Progress** — Server-Sent Events (SSE) stream agent-by-agent progress to the UI
- **ISO 14064 / Bilan Carbone® v8 PDF Reports** — White-labelled compliance reports with traceability appendix

---

## Tech Stack

### Backend

| Component | Technology | Version |
|-----------|------------|---------|
| Language | Python | 3.13+ |
| Web Framework | FastAPI | 0.127+ |
| Agent Orchestration | LangGraph | 1.0+ |
| Graph Engine | NetworkX | 3.6+ |
| Data Validation | Pydantic | V2 |
| Data Processing | Pandas | 2.3+ |
| LLM | Vertex AI (Gemini 1.5 Pro/Flash) | — |
| Document OCR | Google Cloud Document AI | 3.7+ |
| File Storage | Google Cloud Storage | 3.7+ |
| State Persistence | PostgreSQL (LangGraph checkpointer) | 15+ |

### Frontend

| Component | Technology | Version |
|-----------|------------|---------|
| Framework | Next.js (App Router) | 15+ |
| Language | TypeScript | 5.x |
| Styling | Tailwind CSS | 4.x |
| Sankey Diagrams | @nivo/sankey | 0.99 |
| Graph Visualization | react-force-graph-2d | 1.29 |
| Charts | Recharts | 3.6 |

---

## Project Structure

```
DecarbonAI Backend/
├── data/
│   ├── blueprints/             # Sector JSON blueprints (Bilan Carbone® v8)
│   │   └── agri_food.json      # Agri-food pilot (endive farming)
│   ├── input_mocks/            # Sample FEC + PDF invoices for demo
│   └── base_carbone.csv        # ADEME emission factors
│
├── src/
│   ├── api/
│   │   ├── app.py              # FastAPI application instance
│   │   └── routes.py           # All API endpoints
│   ├── core/
│   │   ├── config.py           # Environment configuration
│   │   ├── graph.py            # CarbonGraph (NetworkX wrapper)
│   │   ├── graph_manager.py    # Thread-safe multi-tenant GraphManager singleton
│   │   ├── mcp.py              # MCP data source abstraction (Local / GCS)
│   │   ├── progress.py         # SSE pipeline progress manager
│   │   ├── state.py            # LangGraph AgentState (tenant_id, client_id)
│   │   └── workflow.py         # LangGraph workflow with Postgres checkpointer
│   ├── domain/
│   │   ├── models.py           # ActivityData, SalesFlow, FundingOpportunity, SectorBlueprint
│   │   ├── graph_schema.py     # Node & Edge types (ProcessNode, FundingNode, etc.)
│   │   └── viz_schemas.py      # AuditorOutput visualization schema
│   ├── agents/
│   │   ├── ingestion.py        # FEC parser + Gemini Vision document agent
│   │   ├── modeler.py          # Blueprint-driven scope & flow builder
│   │   ├── mapper.py           # ADEME emission factor semantic mapper
│   │   ├── auditor.py          # Carbon calculation, Sankey prep, anomaly detection
│   │   ├── analyst.py          # Conversational AI (read-only graph access)
│   │   ├── gap_detector.py     # Gap scanning, smart proposals, coverage scoring
│   │   └── funding.py          # Green funding opportunity matcher
│   └── utils/
│       └── reporting/
│           ├── __init__.py
│           └── pdf_generator.py  # ReportLab ISO 14064 / Bilan Carbone® PDF builder
│
├── frontend/
│   ├── app/
│   │   ├── consultant/         # 🔒 ROLE_CONSULTANT — Full audit cockpit
│   │   │   ├── page.tsx        # Carbon Audit Dashboard
│   │   │   ├── graph/          # Knowledge Graph explorer
│   │   │   └── import/         # Batch ingestion wizard
│   │   ├── sme/
│   │   │   └── funding/        # 🔒 ROLE_SME — Green Funding Dashboard
│   │   ├── actions/            # Next.js Server Actions (upload, chat, auth)
│   │   ├── login/              # Auth page
│   │   └── page.tsx            # Role-based redirect
│   ├── components/
│   │   ├── SankeyChart.tsx
│   │   ├── ValidationQueue.tsx
│   │   ├── GapWidget.tsx
│   │   ├── GapResolutionModal.tsx
│   │   ├── TraceTable.tsx
│   │   ├── FundingScanner.tsx
│   │   ├── FundingWidget.tsx
│   │   ├── FundingDetailModal.tsx
│   │   ├── ConsultantFundingPanel.tsx
│   │   ├── ExportReportButton.tsx
│   │   ├── PipelineProgress.tsx
│   │   └── AnomaliesModal.tsx
│   ├── lib/
│   │   ├── api.ts              # apiFetch() — injects X-Tenant-ID / X-Client-ID headers
│   │   └── auth.ts             # Cookie-based session helpers
│   └── types/                  # TypeScript domain types
│
├── scripts/
│   ├── run_bouttemy_pipeline.py  # End-to-end demo pipeline (endive farming)
│   ├── generate_fec.py           # DGFiP-standard FEC CSV generator
│   └── generate_mock_pdfs.py     # Matching PDF invoice generator
│
├── tests/
│   ├── test_multi_tenancy.py   # 22 tenant isolation tests
│   ├── test_domain_models.py
│   ├── test_gap_detector.py
│   └── test_pdf_generator.py   # 8 compliance report tests
│
├── ARCHITECTURE.md             # Full system architecture & agent contracts
├── IMPLEMENTATIONS.md          # Technical changelog (current)
├── IMPLEMENTATIONS_ARCHIVE.md  # Historical changelog (pre-Feb 2026)
├── AI_INSTRUCTIONS.md          # AI agent persona & coding rules
├── PRODUCTION_CHECKLIST.md     # Pre-production deployment tracker
└── pyproject.toml
```

---

## Prerequisites

| Requirement | Version | Installation |
|-------------|---------|--------------|
| **Python** | 3.13+ | [python.org](https://www.python.org/downloads/) |
| **uv** | Latest | [docs.astral.sh/uv](https://docs.astral.sh/uv/getting-started/installation/) |
| **Node.js** | 20+ | [nodejs.org](https://nodejs.org/) |
| **Google Cloud SDK** | Latest | [cloud.google.com/sdk](https://cloud.google.com/sdk/docs/install) |

### Google Cloud Setup

```bash
# Authenticate with Application Default Credentials
gcloud auth application-default login

# Set your project
gcloud config set project YOUR_GCP_PROJECT_ID
```

Required GCP services: **Vertex AI**, **Cloud Document AI**, **Cloud Storage** (European region).

---

## Installation & Launch

### Backend

```bash
# Install dependencies with uv
uv sync

# Configure environment
cat > .env << EOF
GCP_PROJECT_ID=your-gcp-project-id
GCP_REGION=europe-west1
ADEME_CSV_PATH=data/base_carbone.csv
# Optional for persistent state (falls back to in-memory):
# DATABASE_URL=postgresql://user:password@localhost/decarbonai
EOF

# Start the backend
uv run uvicorn src.api.app:app --reload --host 0.0.0.0 --port 8000
```

API available at **http://localhost:8000** — interactive docs at **http://localhost:8000/docs**

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend available at **http://localhost:3000**

### Demo Credentials (POC)

| Role | Username | Password | Redirects to |
|------|----------|----------|--------------|
| Consultant | `consultant` | `consultant` | `/consultant` |
| SME Client | `sme` | `sme` | `/sme/funding` |

---

## Running the Demo Pipeline

### 1. Generate demo data

```bash
# Generate the DGFiP FEC accounting file
uv run python scripts/generate_fec.py

# Generate the matching PDF invoices
uv run python scripts/generate_mock_pdfs.py
```

### 2. Trigger the pipeline via API

```bash
# Required headers: X-Tenant-ID and X-Client-ID for multi-tenant isolation
curl -X POST "http://localhost:8000/trigger" \
  -H "Content-Type: application/json" \
  -H "X-Tenant-ID: demo_tenant" \
  -H "X-Client-ID: bouttemy_sas" \
  -d '{
    "file_uris": ["data/bouttemy_fec.csv", "data/input_mocks/EDF_01-06-2026_0.2.pdf"],
    "sector": "agri_food"
  }'
```

### 3. Run the full script

```bash
uv run python scripts/run_bouttemy_pipeline.py
```

---

## API Reference

### Multi-Tenant Headers (required on all endpoints)

```
X-Tenant-ID: <consulting_firm_id>
X-Client-ID: <sme_client_id>
```

### Core Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/upload` | Upload PDF/FEC for processing |
| `POST` | `/trigger` | Start the analysis pipeline |
| `GET` | `/pipeline/stream` | SSE stream of pipeline progress |
| `GET` | `/api/viz/sankey` | Sankey diagram data |
| `GET` | `/api/viz/scopes` | Emissions by Scope → Category → Process |
| `GET` | `/api/gaps` | List processes with missing data |
| `GET` | `/api/gaps/{id}/questions` | AI-generated gap questions |
| `POST` | `/api/gaps/{id}/propose` | Generate AI proposal for a gap |
| `POST` | `/api/gaps/{id}/validate` | Accept / edit / discard gap proposal |
| `GET` | `/api/funding/{tenant_id}/{client_id}` | Matched funding opportunities |
| `POST` | `/api/chat/ask` | Query the Analyst AI |
| `GET` | `/report/audit-pack` | Download traceability CSV |
| `GET` | `/report/pdf/{tenant_id}/{client_id}` | Generate ISO 14064 / Bilan Carbone® PDF |

---

## Agent Pipeline

```
Documents (PDF/FEC)
        │
        ▼
┌───────────────────────────────────────────────────────┐
│  IngestionAgent  ←─ MCP Provider (Local / GCS)        │
│  FEC Parser + Gemini Vision                           │
└──────────────────────┬────────────────────────────────┘
                       │  typed: LedgerTransaction / SalesFlow / PhysicalDocument
                       ▼
┌───────────────────────────────────────────────────────┐
│  ModelerAgent  ←─ SectorBlueprint (data/blueprints/)  │
│  Bilan Carbone® scope & process classification        │
└──────────────────────┬────────────────────────────────┘
                       │  ResourceNode + ProcessNode + FunctionalUnitNode
                       ▼
┌───────────────────────────────────────────────────────┐
│  MapperAgent  ←─ ADEME Base Carbone                   │
│  Semantic EF matching + confidence scoring            │
└──────────────────────┬────────────────────────────────┘
                       │  EmissionFactorNode + MappedEdge
                       ▼
┌───────────────────────────────────────────────────────┐
│  AuditorAgent                                         │
│  Carbon calculation, Sankey prep, anomaly detection   │
└──────────────────────┬────────────────────────────────┘
                       │
          ┌────────────┼────────────┐
          ▼            ▼            ▼
  GapDetectorAgent  FundingAgent  AnalystAgent
  (missing data)   (grants/sub)  (chat Q&A)
```

---

## Adding a New Sector

No Python code changes required. Simply:

1. Create `data/blueprints/<sector_id>.json` following the `SectorBlueprint` schema
2. Trigger the pipeline with `"sector": "<sector_id>"`

See `data/blueprints/agri_food.json` for a complete example (5 processes: Culture, Forçage, Conditionnement, Logistique, Structure).

---

## Testing

```bash
# Run all tests
uv run pytest tests/ -v

# Multi-tenant isolation (22 tests)
uv run pytest tests/test_multi_tenancy.py -v

# PDF compliance report (8 tests)
uv run pytest tests/test_pdf_generator.py -v

# Coverage report
uv run pytest tests/ --cov=src
```

---

## Production Deployment

See [`PRODUCTION_CHECKLIST.md`](./PRODUCTION_CHECKLIST.md) for the complete pre-production task list covering:
- Cloud SQL (PostgreSQL) for LangGraph state persistence
- GCS bucket setup for file ingestion
- Required environment variables
- Auth-based tenant context (Clerk / NextAuth integration)
- Security hardening

---

## Documentation

| Document | Description |
|----------|-------------|
| [ARCHITECTURE.md](./ARCHITECTURE.md) | Full system architecture, agent behaviors, graph schema, API contracts |
| [IMPLEMENTATIONS.md](./IMPLEMENTATIONS.md) | Technical changelog (current sessions) |
| [IMPLEMENTATIONS_ARCHIVE.md](./IMPLEMENTATIONS_ARCHIVE.md) | Historical changelog (pre-Feb 2026) |
| [PRODUCTION_CHECKLIST.md](./PRODUCTION_CHECKLIST.md) | Pre-production deployment tracker |
| [AI_INSTRUCTIONS.md](./AI_INSTRUCTIONS.md) | AI agent persona and coding standards |

---

## License

This project was developed as part of the **Albert School × Google Cloud Hackathon 2025**.

---

## Authors

- Samuel Duflot — sduflot@albertschool.com
- Hugo Leduc — hleduc@albertschool.com
- Rudy Causel — rcausel@albertschool.com
