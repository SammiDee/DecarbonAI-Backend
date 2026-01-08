# DecarbonAI — Intelligent Carbon Accounting Platform

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.13+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Next.js-16-000000?style=for-the-badge&logo=next.js&logoColor=white" alt="Next.js">
  <img src="https://img.shields.io/badge/Google_Cloud-4285F4?style=for-the-badge&logo=google-cloud&logoColor=white" alt="GCP">
</p>

<p align="center">
  <a href="https://drive.google.com/file/d/1PYVxgRCPxUbAGefvZ_7frJ_l5jRQM3zn/view?usp=share_link">
    <img src="https://img.shields.io/badge/🎬_Watch_Demo-FF0000?style=for-the-badge" alt="Demo Video">
  </a>
</p>

## Abstract

**DecarbonAI** is an AI-powered carbon accounting system that transforms raw financial and operational data into auditable carbon emissions calculations. Built on a **Knowledge Graph** architecture, the platform ensures complete traceability from source documents (invoices, ledgers) through emission factors to final carbon impact values.

The system implements a multi-agent AI pipeline using **LangGraph** for orchestration and **Google Vertex AI** for intelligent document processing and semantic matching. Every carbon calculation maintains a verifiable audit trail, adhering to the principle: *"No carbon result without complete traceability."*

### Key Features

- **Automated Document Ingestion:** PDF invoices and CSV ledgers are automatically parsed, classified, and normalized
- **Knowledge Graph Engine:** NetworkX-based graph ensuring no orphan calculations
- **Emission Factor Mapping:** Semantic matching against ADEME Base Carbone with confidence scoring
- **Gap Detection System:** AI proactively identifies missing data and guides users through resolution
- **Interactive Visualizations:** Sankey diagrams, force-directed graphs, and drill-down analytics
- **Audit-Ready Exports:** Complete traceability CSV and methodology-compliant reports

---

## Tech Stack

### Backend

| Component | Technology | Version |
|-----------|------------|---------|
| Language | Python | 3.13+ |
| Web Framework | FastAPI | 0.127+ |
| Agent Orchestration | LangGraph | 1.0+ |
| Graph Engine | NetworkX | 3.6+ |
| Data Validation | Pydantic | 2.12+ |
| Data Processing | Pandas | 2.3+ |
| LLM Integration | LangChain Google Vertex AI | 3.2+ |
| Cloud AI | Google Cloud AI Platform | 1.132+ |
| Document OCR | Google Cloud Document AI | 3.7+ |
| File Storage | Google Cloud Storage | 3.7+ |
| ASGI Server | Uvicorn | 0.40+ |

### Frontend

| Component | Technology | Version |
|-----------|------------|---------|
| Framework | Next.js (App Router) | 16.1 |
| Language | TypeScript | 5.x |
| Styling | Tailwind CSS | 4.x |
| Sankey Diagrams | @nivo/sankey | 0.99 |
| Graph Visualization | react-force-graph-2d | 1.29 |
| Charts | Recharts | 3.6 |
| Icons | Lucide React | 0.562 |

### Infrastructure

| Component | Technology |
|-----------|------------|
| Cloud Platform | Google Cloud Platform (GCP) |
| LLM Models | Vertex AI (Gemini 1.5 Pro/Flash) |
| Document Processing | Cloud Document AI |
| Object Storage | Cloud Storage (GCS) |

---

## Project Structure

```
DecarbonAI Backend/
├── data/                           # Data storage & proof documents
│   ├── input_mocks/                # Sample PDF invoices for testing
│   ├── audit_pack.csv              # Generated audit traceability
│   ├── base_carbone.csv            # ADEME emission factors
│   ├── knowledge_graph.json        # Serialized graph state
│   └── latest_state.json           # Persisted agent state
│
├── src/                            # Python backend source
│   ├── api/                        # FastAPI application
│   │   ├── app.py                  # Application instance
│   │   └── routes.py               # API endpoints
│   ├── core/                       # Core system modules
│   │   ├── config.py               # Environment configuration
│   │   ├── gcp.py                  # GCP client wrappers
│   │   ├── graph.py                # NetworkX graph engine
│   │   ├── state.py                # LangGraph state definitions
│   │   └── workflow.py             # Agent workflow orchestration
│   ├── domain/                     # Domain models (Pydantic)
│   │   ├── models.py               # Activity data models
│   │   ├── graph_schema.py         # Node & Edge types
│   │   └── viz_schemas.py          # Visualization schemas
│   ├── agents/                     # AI Agent implementations
│   │   ├── ingestion.py            # Document parsing agent
│   │   ├── modeler.py              # Flow builder agent
│   │   ├── mapper.py               # Emission factor mapper
│   │   ├── auditor.py              # Validation & reporting
│   │   ├── analyst.py              # Conversational AI
│   │   └── gap_detector.py         # Data gap detection
│   └── utils/                      # Shared utilities
│
├── frontend/                       # Next.js frontend application
│   ├── app/                        # App Router pages
│   │   ├── page.tsx                # Dashboard (main)
│   │   ├── graph/page.tsx          # Knowledge graph explorer
│   │   ├── import/page.tsx         # Document upload
│   │   └── login/page.tsx          # Authentication
│   ├── components/                 # React components
│   │   ├── SankeyChart.tsx         # Carbon flow diagram
│   │   ├── ChatInterface.tsx       # AI analyst chat
│   │   ├── GapWidget.tsx           # Gap detection alerts
│   │   ├── GapResolutionModal.tsx  # Gap resolution UI
│   │   ├── DonutChart.tsx          # Scope distribution
│   │   ├── TraceTable.tsx          # Audit trace table
│   │   └── AnomaliesModal.tsx      # Anomaly alerts
│   ├── public/data/                # Static data for frontend
│   └── types/                      # TypeScript type definitions
│
├── scripts/                        # Utility scripts
│   ├── run_bouttemy_pipeline.py    # Main pipeline execution
│   ├── visualize_graph.py          # Graph HTML generation
│   ├── ingest_ademe.py             # ADEME data ingestion
│   └── test_*.py                   # Test scripts
│
├── tests/                          # Test suite
│   ├── test_auditor_manual.py
│   ├── test_domain_models.py
│   ├── test_gap_detector.py
│   └── ...
│
├── ARCHITECTURE.md                 # System architecture documentation
├── pyproject.toml                  # Python project configuration (uv)
└── setup.sh                        # Project scaffolding script
```

---

## Prerequisites

Before running the project, ensure you have the following installed:

| Requirement | Version | Installation |
|-------------|---------|--------------|
| **Python** | 3.13+ | [python.org](https://www.python.org/downloads/) |
| **uv** (Astral) | Latest | [docs.astral.sh/uv](https://docs.astral.sh/uv/getting-started/installation/) |
| **Node.js** | 20+ | [nodejs.org](https://nodejs.org/) |
| **Google Cloud SDK** | Latest | [cloud.google.com/sdk](https://cloud.google.com/sdk/docs/install) |

### Google Cloud Setup

This project requires GCP credentials for Vertex AI and Document AI services:

```bash
# Authenticate with Google Cloud
gcloud auth application-default login

# Set your project ID
export GCP_PROJECT_ID="your-project-id"
```

---

## Installation & Launch

### Backend Setup (Python with uv)

```bash
# Navigate to project root
cd "DecarbonAI Backend"

# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Create virtual environment and install dependencies
uv sync

# Activate the virtual environment
source .venv/bin/activate

# Create .env file with required configuration
cat > .env << EOF
GCP_PROJECT_ID=your-gcp-project-id
GCP_REGION=europe-west1
ADEME_CSV_PATH=data/base_carbone.csv
EOF

# Start the backend server
uv run uvicorn src.api.app:app --reload --host 0.0.0.0 --port 8000
```

The backend API will be available at: **http://localhost:8000**

API documentation: **http://localhost:8000/docs**

### Frontend Setup (Next.js)

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

The frontend will be available at: **http://localhost:3000**

**Default credentials (POC):** `admin` / `admin`

---

## Running the Pipeline

### Option 1: Via API

```bash
# Upload a document for processing
curl -X POST "http://localhost:8000/upload" \
  -F "file=@data/input_mocks/BON_RAJA_15-02-2023_0.2.pdf"

# Check processing status
curl "http://localhost:8000/status"

# Retrieve audit results
curl "http://localhost:8000/api/viz/sankey"
```

### Option 2: Via Script

```bash
# Run the full pipeline on sample data
uv run python scripts/run_bouttemy_pipeline.py
```

---

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/upload` | POST | Upload PDF/CSV for processing |
| `/status` | GET | Check pipeline processing status |
| `/graph/visualize` | GET | Export knowledge graph as JSON |
| `/api/viz/sankey` | GET | Sankey diagram data |
| `/api/viz/scopes` | GET | Emissions by scope (nested JSON) |
| `/api/gaps` | GET | List detected data gaps |
| `/api/chat/ask` | POST | Query the AI analyst |
| `/report/audit-pack` | GET | Download audit CSV |

Full API documentation available at `/docs` when the server is running.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           DecarbonAI Architecture                        │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│   ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐         │
│   │ Ingestion│───▶│ Modeler  │───▶│  Mapper  │───▶│ Auditor  │         │
│   │  Agent   │    │  Agent   │    │  Agent   │    │  Agent   │         │
│   └──────────┘    └──────────┘    └──────────┘    └──────────┘         │
│        │               │               │               │                 │
│        └───────────────┴───────────────┴───────────────┘                 │
│                                │                                         │
│                                ▼                                         │
│                    ┌─────────────────────┐                              │
│                    │   Knowledge Graph   │                              │
│                    │    (NetworkX)       │                              │
│                    └─────────────────────┘                              │
│                                │                                         │
│              ┌─────────────────┼─────────────────┐                      │
│              ▼                 ▼                 ▼                       │
│       ┌──────────┐      ┌──────────┐      ┌──────────┐                 │
│       │  Sankey  │      │  Analyst │      │   Gap    │                 │
│       │   View   │      │   Chat   │      │ Detector │                 │
│       └──────────┘      └──────────┘      └──────────┘                 │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

For detailed architecture documentation, see [ARCHITECTURE.md](./ARCHITECTURE.md).

---

## Testing

```bash
# Run all tests
uv run pytest tests/

# Run specific test file
uv run pytest tests/test_domain_models.py -v

# Run with coverage
uv run pytest tests/ --cov=src
```

---

## Documentation

| Document | Description |
|----------|-------------|
| [ARCHITECTURE.md](./ARCHITECTURE.md) | Complete system architecture, agent behaviors, and API contracts |
| [frontend/FRONTEND_SUMMARY.md](./frontend/FRONTEND_SUMMARY.md) | Frontend implementation details and component reference |

---

## License

This project was developed as part of the **Albert School x Google Cloud Hackathon 2025**.

---

## Authors

Samuel Duflot - sduflot@albertschool.com
Hugo Leduc - hleduc@albertschool.com

