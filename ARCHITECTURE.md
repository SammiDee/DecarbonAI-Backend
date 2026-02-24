# ARCHITECTURE.md — DecarbonAI Carbon Accounting Platform

> **Mission Statement:** Build an auditable carbon accounting system powered by a Knowledge Graph.  
> **Core Principle:** No carbon result without complete traceability (Source → Flow → Emission Factor → Carbon Impact).

---

## 1. Vision & Design Principles

**Objective:** Construct an auditable "Carbon Intelligence Engine" that transforms raw financial and operational data into verified carbon emissions calculations.

**Design Philosophy:** *"No magic numbers."* Every carbon result is a traversable view of a graph of evidence.

### Golden Rules

1. **Graph-First Architecture:** No agent communicates a figure directly. Agents write to the Knowledge Graph; the UI reads from the Graph.
2. **No Orphan Calculations:** Every computation must have a traceable edge to its source document (Invoice/Entry) and its calculation rule (Emission Factor used).
3. **Auditability by Design:** System state is append-only—data is versioned, never overwritten.
4. **Defensive Data Programming:** External data sources (ADEME Base Carbone) are never assumed to be complete. Explicit fallback mechanisms are mandatory.

---

## 2. Technical Stack

### Infrastructure & AI (Google Cloud Platform)

| Component | Technology | Purpose |
|-----------|------------|---------|
| Cloud Platform | GCP (Google Cloud Platform) | Core infrastructure |
| LLM Backbone | Vertex AI (Gemini 1.5 Pro/Flash) | Complex reasoning & rapid classification |
| Document Processing | Google Cloud Document AI | Invoice parsing & custom extraction |
| File Storage | Google Cloud Storage (GCS) | Immutable proof document storage |

### Core Backend

| Component | Technology | Purpose |
|-----------|------------|---------|
| Language | Python 3.13+ | Core application logic |
| Web Framework | FastAPI | Async REST API |
| Agent Orchestration | LangGraph | Stateful multi-agent workflows |
| Graph Engine | NetworkX | In-memory knowledge graph |
| Data Validation | Pydantic V2 | Strict type enforcement |
| Data Processing | Pandas | Tabular data manipulation |
| Testing | Pytest | Unit & integration testing |

### Frontend

| Component | Technology | Purpose |
|-----------|------------|---------|
| Framework | Next.js 15 (App Router) | React-based web application |
| Language | TypeScript | Type-safe frontend development |
| Styling | Tailwind CSS v4 | Utility-first CSS framework |
| Sankey Diagrams | @nivo/sankey | Carbon flow visualization |
| Graph Visualization | react-force-graph-2d | Knowledge graph exploration |
| Charts | Recharts | KPI and analytics charts |

---

## 3. Directory Structure

```text
/
├── data/                       # Local data storage & proof documents
│   ├── blueprints/             # Sector blueprint JSON files (Priority 4)
│   │   └── agri_food.json      # Agri-food pilot blueprint (Bilan Carbone® v8)
│   ├── input_mocks/            # Sample input documents (PDF invoices)
│   └── *.csv, *.json, *.pkl    # Processed data artifacts
├── src/
│   ├── api/                    # FastAPI routes & application entry
│   │   ├── app.py              # FastAPI application instance
│   │   └── routes.py           # API endpoint definitions
│   ├── core/                   # Core system modules
│   │   ├── config.py           # Environment configuration
│   │   ├── gcp.py              # GCP client wrappers (Vertex AI, GCS)
│   │   ├── graph.py            # NetworkX wrapper & traversal logic
│   │   ├── graph_manager.py    # Singleton for graph management
│   │   ├── mcp.py              # Model Context Protocol providers
│   │   ├── progress.py         # Pipeline progress tracking
│   │   ├── state.py            # LangGraph state definitions
│   │   └── workflow.py         # Agent workflow orchestration
│   ├── domain/                 # Domain models (Ubiquitous Language)
│   │   ├── models.py           # ActivityData, Flow, CarbonResult, BlueprintProcess, SectorBlueprint
│   │   ├── graph_schema.py     # Node & Edge type definitions
│   │   └── viz_schemas.py      # Visualization data schemas
│   ├── agents/                 # AI Agent implementations
│   │   ├── ingestion.py        # Document AI handler
│   │   ├── modeler.py          # Flow builder & scope mapper
│   │   ├── mapper.py           # Emission factor resolution
│   │   ├── auditor.py          # Quality validation & reporting
│   │   ├── analyst.py          # Conversational AI interface
│   │   └── gap_detector.py     # Data gap identification
│   └── utils/                  # Shared utilities
│       └── reporting/          # Priority 5: PDF compliance report engine
│           ├── __init__.py     # Public: generate_compliance_report()
│           └── pdf_generator.py# ReportLab PDF builder (5 sections)
├── frontend/                   # Next.js frontend application
│   ├── app/                    # App Router pages
│   ├── components/             # React components
│   └── public/data/            # Static data for frontend
├── scripts/                    # Utility & debugging scripts
├── tests/                      # Test suite
├── ARCHITECTURE.md             # This document
└── pyproject.toml              # Python project configuration (uv)
```

---

## 4. Domain Glossary (Ubiquitous Language)

| Term | Definition |
|------|------------|
| **Activity Data Object** | Raw ingested data object with source file traceability (URI). |
| **LedgerTransaction** | Accounting ledger entry (Date, Amount, Description) from the General Ledger. |
| **EnergyBill** | Energy invoice (kWh, Period, Type) extracted via Document AI OCR. |
| **AgriculturalSurface** | Land parcel data (Hectares, Crop Type) from agricultural declarations. |
| **SalesFlow** | Sales data (Tonnes, Destination) for downstream transport calculations. |
| **Flow** | Validated physical reality in the Graph. Connects one Process to another. *Example: "3,000 kWh of electricity"* |
| **Emission Factor (EF)** | External reference (ADEME) converting a Flow into carbon impact. Must be versioned (UUID). |
| **Carbon Node** | Result node carrying the **kgCO2e** value (CO2 equivalent), linked to a Flow and an EF. |
| **Audit Trace** | Immutable history: "Who transformed Candidate A into Flow B using EF C?" |
| **Knowledge Gap** | Process or Resource lacking sufficient flow data (orphan in the graph). |
| **Data Quality** | Reliability level of a flow: `PHYSICAL_PROOF` > `USER_INPUT` > `AI_ESTIMATE` > `BENCHMARK`. |
| **Smart Question** | AI-generated question to fill a gap—progressive and contextualized. |
| **AI Enrichment** | AI estimation based on sector benchmarks, with explicit uncertainty margins. |

---

## 5. Data Flow & State Management

The system operates as a **LangGraph state graph** with clean separation between serializable state and graph storage.

### Design Principles

1.  **Serializable State:** All state fields are JSON-serializable for checkpoint persistence
2.  **External Graph Management:** The Knowledge Graph is managed by a singleton (`GraphManager`) outside the state
3.  **Parallel Execution:** Ingestion uses Map/Reduce pattern for concurrent processing
4.  **Persistence-Ready:** Supports Postgres checkpointer for long-running workflows

### Agent State Structure

```python
class AgentState(TypedDict):
    # --- Multi-tenant Identifiers (REQUIRED) ---
    tenant_id: str                         # White-label partner ID (e.g. "acme_corp")
    client_id: str                         # SME end-client ID (e.g. "bouttemy_sas")
    
    # --- Input Sources ---
    gcs_file_uris: List[str]              # GCS URIs or local paths to proof documents
    
    # --- Structured Data by Type ---
    ledger_transactions: List[LedgerTransaction]
    physical_documents: List[PhysicalDocument]
    surfaces: List[AgriculturalSurface]
    sales: List[SalesFlow]
    
    # --- Error Handling ---
    processing_errors: List[str]
    
    # --- Graph References (Serializable) ---
    graph_id: str                          # Logical graph UUID in GraphManager
    active_node_ids: List[str]             # Node IDs added/modified in current step
    current_process_id: Optional[str]      # Active ProcessNode context
    
    # --- Agent Outputs ---
    viz_ready_data: Any                    # AuditorOutput for UI
    gap_reports: List[Any]                 # Gap detection results
```

### GraphManager Singleton

The `GraphManager` class manages CarbonGraph instances externally:

```python
class GraphManager:
    @classmethod
    def get_instance(cls) -> "GraphManager": ...
    def create_graph(self, graph_id: str = None,
                     tenant_id: str = "default",
                     client_id: str = "default") -> str: ...
    def get_graph_for_tenant(self, tenant_id: str, client_id: str,
                              graph_id: str) -> CarbonGraph: ...
    def list_graphs_for_tenant(self, tenant_id: str, client_id: str) -> List[str]: ...
    def serialize_graph_for_tenant(self, tenant_id: str, client_id: str,
                                    graph_id: str) -> Dict: ...
```

**Composite Key**: Graphs are stored under `{tenant_id}_{client_id}_{graph_id}`,
constructed via `make_composite_key()`. This prevents any cross-tenant graph access.

### Workflow Pipelines

1.  **Core Pipeline (Parallel Ingestion):**

    ```
    START
      │
      ├──> ingest_documents (PDF/images) ──┐
      │                                    ├──> sync_ingestion ──> modeler ──> mapper ──> auditor ──> gap_detector ──> END
      └──> ingest_tabular (CSV/Excel) ────┘
    ```

2.  **Visualization Sync:**  
    The `AuditorAgent` generates a "Read Model" (optimized JSON) stored for UI consumption.

3.  **Interaction Loop (Chat):**  
    `User Query` → `API Gateway` → `AnalystAgent (Read-Only)` → `Response`

4.  **Gap Resolution Loop (with Persistence):**  
    `GapDetector` → `SmartProposals` → **[interrupt_before]** → `UserResponse` → `GraphUpdate`

### Persistence Configuration

```python
# Compile workflow with Postgres checkpointer
# DATABASE_URL env var required; graceful MemorySaver fallback if absent
from langgraph.checkpoint.postgres import PostgresSaver

# Thread ID = composite tenant key for full isolation in checkpoint store
composite = make_composite_key(tenant_id, client_id, graph_id)
config = {"configurable": {"thread_id": composite}}

checkpointer = PostgresSaver.from_conn_string(DATABASE_URL)
checkpointer.setup()  # idempotent schema creation
app = compile_workflow()  # picks up DATABASE_URL automatically

result = app.invoke(initial_state, config=config)
```

---

## 6. Agent Architecture

Agents are not simple functions—they are autonomous entities with strict responsibilities and bounded contexts.

### A. Ingestion Agent

**Role:** Clean, identify, map, and normalize heterogeneous input data via **MCP (Model Context Protocol)** abstraction.

**Architecture:**

The Ingestion Agent uses the MCP pattern for data source abstraction, enabling future integration with Google Drive, ERPs, or GCS without code changes.

```python
class MCPProvider(ABC):
    def list_resources(self, path: str) -> List[MCPResource]: ...
    def read_resource(self, uri: str) -> BinaryIO: ...

class LocalFileMCPProvider(MCPProvider): ...  # POC implementation
class GCSMCPProvider(MCPProvider): ...        # Future GCS support
```

**Parallel Execution:**

Ingestion runs in parallel branches based on source type:

| Branch | File Types | Processing Method |
|--------|------------|-------------------|
| `ingest_documents` | PDF, JPG, PNG | LLM Vision (Gemini) |
| `ingest_tabular` | CSV, XLSX, XLS | LLM Schema Mapper |

Both branches merge at `sync_ingestion` (Reduce step) before downstream processing.

**Pipeline:**

1.  **MCP Resource Access:**
    -   Read data via `mcp.read_resource(uri)` instead of direct file I/O
    -   Determine MIME type for routing

2.  **Sanitization (Pandas):**
    -   **Header Detection:** Locate the actual header row (highest non-empty string density)
    -   **Noise Removal:** Drop 100% empty columns and rows
    -   **Footer Removal:** Detect and remove \"Total\" or \"Page X/Y\" summary rows

3.  **Routing & Classification:**
    -   PDF documents → **LLM Vision** (Gemini 2.5 Flash)
    -   Tabular data (CSV/XLS) → **LLM Schema Matcher**

4.  **LLM Schema Matcher:**
    -   **Input:** Headers + first 5 rows (Markdown format)
    -   **Process:** Vertex AI Flash analyzes samples to identify column mappings
    -   **Output:** Mapping dictionary `{ \"target_field\": \"source_column_name\" }`

5.  **Extraction & Validation:**
    -   Apply identified mapping to full DataFrame
    -   Type conversion (String → Float, String → ISO Date)
    -   **Pydantic Validation:** Instantiate typed objects; invalid rows are rejected

**Output:** Typed lists (`ledger_transactions`, `physical_documents`, etc.)

### B. Modeler Agent (Scope Mapper)

**Role:** Translate "Accounting/Supplier" language into "Physical/Carbon" language following the Bilan Carbone® methodology.

**Priority 4 — Blueprint-Driven Architecture:**

All hardcoded agricultural rules have been removed. The agent now:

1. **Reads `state["sector_blueprint"]`** — a `SectorBlueprint` dict injected by the API layer.
2. **Falls back to `data/blueprints/agri_food.json`** if no blueprint is provided (backward compatible).
3. **Builds Gemini prompts dynamically** from the blueprint, listing every `BlueprintProcess` with its Bilan Carbone® v8 posts, expected inputs, scope, and classification keywords.
4. **Validates LLM output** — process labels returned by Gemini must exist in the blueprint's process list.
5. **Creates deterministic `ProcessNode` UUIDs** via `uuid5(NAMESPACE_PROCESS, "sector_id.process_id")`.

**Strategy: Investigation Pipeline**

1.  **Blueprint Resolution:**
    -   `_resolve_blueprint()` reads `sector_blueprint` from state or loads from disk

2.  **Process Initialisation:**
    -   `_init_blueprint_processes()` creates `ProcessNode` entities from blueprint

3.  **Reconciliation Check:**
    -   Attempt to link each `LedgerTransaction` to a physical proof (`EnergyBill`, `SalesFlow`)
    -   **Match:** Create Physical Flow with high precision (Source: Invoice)
    -   **No Match:** Create Estimated Flow (Source: € Amount), flagged as `data_quality="MONETARY_ESTIMATE"`

4.  **LLM Classification (Blueprint-Grounded):**
    -   `_build_classification_prompt()` constructs a prompt with the full process list from blueprint
    -   Analyze context (Vendor, Description, Account Code) via Vertex AI
    -   Determine **Bilan Carbone® Emission Category** from `BlueprintProcess.bilan_carbone_posts`
    -   LLM **cannot** invent process names — strictly constrained to blueprint labels

5.  **Graph Wiring:**
    -   `_wire_resource_to_process()` creates `ResourceNode` → `ProcessNode` flow edges
    -   Blueprint-aware fallback to `default_fallback_process_id` when LLM response is invalid

**Adding a New Sector:**
1. Create `data/blueprints/<sector_id>.json` following `SectorBlueprint` schema
2. `POST /trigger` with `{"file_uris": [...], "sector": "<sector_id>"}`
3. No Python code changes required

### C. Emission Mapper Agent

**Role:** Select the most scientifically probable Emission Factor (EF), not merely the semantically closest.

**Resolution Algorithm:**

1.  **Hard Filters (Mandatory Exclusion):**
    -   **Geographic Incompatibility:** Exclude EFs whose location contradicts the graph context
    -   **Dimensional Incompatibility:** Immediate rejection if EF unit is mathematically incompatible with Flow unit

2.  **Scope Check (Life Cycle):**
    -   Verify EF includes "Upstream + Combustion" (full life cycle)
    -   If incomplete: flag `warning="INCOMPLETE_SCOPE"`

3.  **Semantic Ranking & Contextual Re-ranking:**
    -   **Vector Search:** Base score (Cosine Similarity)
    -   **Geographic Boost:** Prioritize EFs matching audited entity's country
    -   **Temporal Boost:** Prioritize EF year closest to audit year (without exceeding)
    -   **Domain Boost:** Priority to specialized databases (e.g., "Agribalyse" for agricultural inputs)

4.  **Sparsity Handling:**
    -   If EF `Uncertainty` field is empty: **Never fabricate values**
    -   Action: Inject default uncertainty from `config.py` and mark node as `System_Estimate`

**Output:** `MAPPED_TO` edge with attributes: `source_db_version`, `matching_logic`, `confidence_score`

### D. Auditor Agent

**Role:** Final validation, methodological compliance, and visualization data preparation.

**Responsibilities:**

1.  **Unit Conversion Logic:**
    -   Convert monetary values (€) to physical units (kWh, Liters) using configurable price references
    -   Standardize all flows to `kgCO2e`

2.  **Sankey Tagging:**
    -   Assign explicit flow categories (`Source`, `Site`, `Emission`) to nodes for Sankey diagram construction

3.  **Drill-Down Preparation:**
    -   Verify data hierarchy (Scope > Category > Subcategory) for interactive chart compatibility

4.  **Anomaly Detection:**
    -   Flag statistical outliers and mapping uncertainties

**Output:**
-   Internal anomaly report
-   Static JSON files for Frontend ("Read Model")
-   Audit Pack CSV for complete traceability

### E. Analyst Agent

**Role:** Conversational ESG assistant for end-users.

**Constraints:**
-   **Strict Read-Only:** Reads JSON produced by Auditor but has no write access to the Graph
-   **Context Injection:** Receives current user view (displayed JSON) for contextual responses

**Input:** User prompt + Data context (JSON)  
**Output:** Explanatory text response + Action suggestions

### F. Gap Detector Agent

**Role:** Proactively scan the Knowledge Graph for data gaps and orchestrate their resolution.

**Key Principle:** The AI performs **95% of the work**; users only answer simple confirmation questions.

**Workflow:**

1.  **Graph Scanning:**
    -   Calculate "coverage score" for each `ProcessNode`
    -   Identify **orphan processes** (0 incoming flows)
    -   Prioritize by estimated impact (energy-intensive processes first)

2.  **Gap Classification:**
    -   `ENERGY`: Electricity, Gas, Fuel
    -   `MATERIALS`: Inputs, Packaging
    -   `TRANSPORT`: Upstream/downstream freight
    -   `SERVICES`: External services

3.  **Smart Question Generation:**
    -   Progressive questions (simple to precise)
    -   Contextual hints with sector benchmarks

**Output:** List of `GapReport` objects with prioritized questions

---

## 7. Knowledge Graph Schema

The graph enforces strict typing via Pydantic polymorphism.

### Node Types

All classes inherit from `BaseNode` (id, label, metadata).

| Type | Description | Example |
|------|-------------|---------|
| `ProcessNode` | Physical process step | "Forcing", "Upstream Transport" |
| `ResourceNode` | Physical object | "Electricity", "Cardboard" |
| `EmissionFactorNode` | External reference | ADEME UUID |
| `SiteNode` | Physical location | "Main Facility" |
| `CarbonNode` | Calculated impact | kgCO2e result |
| `FunctionalUnitNode` | Total production volume | "Tonnes of Endives Produced" |
| `FundingNode` | Public funding scheme | "ADEME – Diag Éco-Flux" |

### Edge Types

All relationships inherit from `BaseEdge` (source, target, properties).

| Type | Description | Required Properties |
|------|-------------|---------------------|
| `FLOWS_TO` | Physical flow | `quantity`, `unit` |
| `EMITS` | Carbon impact | `kgCO2e` |
| `MAPPED_TO` | Calculation link | `confidence_score`, `matching_logic` |
| `ELIGIBLE_FOR` | Funding match | `confidence_score`, `rationale` |

### Data Quality Levels

| Level | Icon | Uncertainty | Source | Upgradable |
|-------|------|-------------|--------|------------|
| `PHYSICAL_PROOF` | ✅ | 5-10% | Uploaded Invoice/BL | No (maximum) |
| `USER_INPUT` | ✏️ | 15-20% | Validated user entry | Yes → PHYSICAL_PROOF |
| `AI_ESTIMATE` | 🤖 | 25-40% | AI benchmark estimation | Yes → USER_INPUT |
| `BENCHMARK` | 📊 | 30-50% | ADEME sector ratio | Yes → AI_ESTIMATE |
| `MISSING` | ❌ | 100% | No data | Yes → BENCHMARK |

---

## 8. Development Guidelines

### A. Unit Management

-   **Prohibited:** Manual string matching or ad-hoc calculations
-   **Required:** Use normalization library at ingestion. All flows must have normalized units (kWh, kg, t.km)

**Unit Normalization Groups:**
-   *Mass:* `['kg', 't', 'tonne', 'g']`
-   *Energy:* `['kwh', 'mwh', 'gje']`
-   *Unit:* `['u', 'unit', 'pce', 'piece']`
-   *Currency:* `['eur', 'k€']` (monetary EFs only)

### B. Auditability

-   Never modify values in-place without logging
-   Every EF selection must include confidence score and matching rule (`matching_rule`)

### C. Similarity Thresholds

-   Cosine Similarity < **0.75**: **Automatic Rejection**
-   Action: Leave node unmapped for human arbitration rather than create false positives

---

## 9. API Contract

The backend is UI-agnostic and exposes the following endpoints via FastAPI.

### Ingestion Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/upload` | Accept PDF/Images, return JobID |
| `GET` | `/candidates/{job_id}` | Return `ActivityDataCandidates` for validation |

### Graph Interaction

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/graph/visualize` | Return graph as JSON (Nodes + Edges) |
| `PATCH` | `/graph/node/{id}` | Human correction (triggers recalculation) |

### Reporting

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/report/audit-pack` | Download traceability CSV |
| `GET` | `/report/abc-23` | Return aggregated JSON by Bilan Carbone categories |
| `GET` | `/report/pdf/{tenant_id}/{client_id}` | **Priority 5** — Generate & stream ISO 14064 / Bilan Carbone® v8 PDF (white-labelled, traceability appendix included) |

### Visualization (Backend for Frontend)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/viz/sankey` | Return `{ nodes: [], links: [] }` for Sankey diagram |
| `GET` | `/api/viz/scopes` | Return nested JSON tree for drill-down charts |
| `GET` | `/api/viz/recommendations` | Return action cards with ROI |
| `POST` | `/api/chat/ask` | Invoke Analyst Agent with Read Model |

### Gap Resolution

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/gaps` | List processes with missing data, sorted by priority |
| `GET` | `/api/gaps/{process_id}/questions` | Generate smart questions for gap |
| `POST` | `/api/gaps/{process_id}/answer` | Record user answer |
| `POST` | `/api/gaps/{process_id}/propose` | AI generates proposal from collected answers |
| `POST` | `/api/gaps/{process_id}/validate` | User confirms/modifies/rejects proposal |
| `POST` | `/api/gaps/{process_id}/upload-proof` | Upload proof document to improve data quality |

---

## 10. Frontend Architecture
 
 The frontend is a **Next.js 15 (App Router)** application. As of **Priority 3**, it is split into two distinct, role-gated interfaces: a **Consultant Cockpit** and an **SME Funding Dashboard**.
 
 ### A. Tech Stack & Design System
 
 - **Framework:** Next.js 15 + TypeScript
 - **Styling:** Tailwind CSS v4 (Utility-first)
 - **Theme:** "Forest & Beige"
   - Primary: `#6fa574` (Forest Green)
   - Accent: `#cec9b3` (Beige/Tan)
   - Cards: Glassmorphism with slate text
 
 ### B. Core Modules & Role Split (Priority 3)
 
  | Role | Route Group | Key Components | Purpose |
  |------|-------------|----------------|---------|
  | **Consultant** | `(consultant)/` | `SankeyChart`, `ValidationQueue`, `TraceTable`, `GapWidget`, `ChatInterface` | Full carbon audit cockpit |
  | **SME** | `(sme)/` | `FundingScanner` | Clean funding dashboard — no technical charts |
  | **Shared** | `login/` | Login form with credential hints | Auth entry point |
 
 ### C. Data Fetching Strategy
 
 1. **Real-Time Pipeline Updates (SSE):**
    - The `PipelineProgress` component subscribes to `/api/pipeline/stream` via `EventSource`.
    - Updates are pushed from the backend `ProgressManager`.
 
 2. **SWR for Revalidation:**
    - Dashboard data uses `useSWR` for polling/revalidation on focus.
    - Ensures UI reflects latest graph state after gap resolution.
 
 3. **Server Actions:**
    - Form submissions (Upload, Chat) use Next.js Server Actions for type safety.
 
 ### D. Directory Structure
 
 ```text
  frontend/
  ├── app/
  │   ├── (consultant)/           # 🔒 ROLE_CONSULTANT only
  │   │   ├── layout.tsx          # Shared nav (Dashboard · Graph · Import)
  │   │   ├── page.tsx            # Carbon Audit Dashboard
  │   │   ├── graph/page.tsx      # Knowledge Graph explorer
  │   │   └── import/page.tsx     # Batch ingestion wizard
  │   ├── (sme)/                  # 🔒 ROLE_SME only
  │   │   ├── layout.tsx          # Minimal brand bar + logout
  │   │   └── funding/page.tsx    # Green Funding Dashboard (Server Component)
  │   ├── actions/                # Server Actions (upload.ts, chat.ts, auth.ts)
  │   ├── login/                  # Auth page with credential hints
  │   └── page.tsx                # Role-based redirect (Server Component)
  ├── components/
  │   ├── ValidationQueue.tsx     # Consultant: approve/edit low-confidence mappings
  │   ├── FundingScanner.tsx      # SME: grant action cards (useSWR)
  │   ├── ExportReportButton.tsx  # Priority 5: PDF export with loading/success/error states
  │   └── ...                     # SankeyChart, GapWidget, ChatInterface, etc.
  ├── lib/
  │   ├── api.ts                  # apiFetch() — injects tenant headers
  │   └── auth.ts                 # getSession() / getSessionFromCookies()
  ├── types/                      # TypeScript domain types
  ├── public/data/                # Static assets & mock data
  └── proxy.ts                    # Next.js 16 auth proxy (role-based route guards)
  ```
 
 ---
 
 ## 11. Known Limitations (POC Scope)

| Limitation | Impact | Current Workaround | Future Resolution |
|------------|--------|-------------------|-------------------|
| Incomplete ADEME Factors | ~15% unmapped resources | Monetary estimation (k€) fallback | AI Keyword Generator |
| Complex Units | Potential calculation errors | Hardcoded conversions in Auditor | Unit Conversion Engine |
| Single-Site Only | No multi-facility support | All flows → "Main Site" | Multi-site architecture |
| Fixed Year | 2023 factors only | Year priority rules | Dynamic year selection |
| Orphan Processes | Incomplete data coverage | Manual input | Gap Detection System |

---

## 12. Roadmap

### Phase 1: Human-in-the-Loop (Critical)

- Enable auditors to correct AI-suggested mappings directly from the UI
- Implement continuous learning: AI improves from corrections for future audits

### Phase 2: Security & Multi-Tenant

- Migrate to relational database (PostgreSQL) and vector store (Pinecone)
- Implement secure multi-user authentication (Clerk or Auth0)

### Phase 3: Export & Compliance

- Generate certifiable PDF reports compliant with ADEME (Bilan Carbone®) or ISO 14064
- Year-over-year comparison for decarbonization trajectory tracking

### Phase 4: Advanced Interactivity

- Click-through from Sankey branches to original accounting documents
- Contextual AI ChatBot: "Why did my Gas category increase 20% this month?"

---

## 13. References

- **ADEME Base Carbone:** Official French carbon emission factors database
- **Bilan Carbone® Methodology:** ABC (Association Bilan Carbone) guidelines
- **GHG Protocol:** International greenhouse gas accounting standards
- **Agribalyse:** Agricultural life cycle assessment database
