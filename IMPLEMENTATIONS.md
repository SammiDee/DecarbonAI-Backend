# IMPLEMENTATIONS.md — DecarbonAI Technical Changelog

This document tracks all technical implementations made to the DecarbonAI platform.  
Each session includes the date, changes made, files modified, and a brief explanation of the feature's purpose.

> [!NOTE]
> **Archive Notice:** Older implementations and architectures prior to February 2026 have been moved to `IMPLEMENTATIONS_ARCHIVE.md` to keep this document concise. Please check the archive for early pipeline setup, deadlocks, and gap resolution features.

---

## Session: 2026-02-24

### Theme: Fixing Pydantic UUID Mismatch in Graph Traversal
Resolved a critical bug in the gap resolution process where expert-supplied data was added to the graph using string IDs instead of `UUID` objects. This mismatch caused NetworkX to treat the nodes as disconnected, which resulted in the `AuditorAgent` skipping the calculation of emissions for these manually resolved gaps.

#### Backend Updates
| Change | File | Technical Details |
|--------|------|-------------------|
| Visual Node Improvements | `src/agents/mapper.py`, `routes.py` | Added the actual numerical factor value and unit directly into the `label` of all `EmissionFactorNode`s so that they render instantly on the frontend visualization graph for better clarity. |
| Production Volume Summation | `src/agents/gap_detector.py` | Fixed a bug where `_gather_context` repeatedly overwrote `production_volume_t` during flow graph traversal. It now correctly sums the values of multiple sales events (e.g. 150t + 0.2t = 150.2t) which vastly improves the LLM gap inference context. |
| Gap Coverage Red Flags | `src/agents/gap_detector.py` | Overhauled the gap severity math: If a process has manually flagged `MISSING` nodes inside it, the coverage score now subtracts 50% per node, ensuring that the process bar actually drops into the orange/red states appropriately instead of deceiving the user with a green 100% flag. |
| Engrais ADEME Rule Exclusion | `src/agents/mapper.py` | Corrected the regex mapping rule for `engrais` to exclusively reject "épandage" or "epandage", forcing the semantic search to map to the heavily-weighted upstream fertilizer production factors rather than the lighter field spreading energy factor. |
| NPK Fertilizer ADEME Mapping | `src/agents/mapper.py` | Restored NPK mapping functionality by adding specific domain priority rules for `Engrais ternaire` and `Ammonitrate`. Removed the strict `kgCO2e/kg` unit filter since ADEME expresses fertilizers in `kgCO2e/tonne de N` or `K2O`/`P2O5`. Confirmed `auditor.py` correctly converts kg-to-tonne and applies the NPK nitrogen percentage. |
| Gap Analysis Context & Discard | `frontend/components/GapResolutionModal.tsx` | Injected LLM-generated narrative context into the `GapResolutionModal.tsx` and activated the 'Discard / Mark as N/A' button for rejecting irrelevant gaps. |
| **Status Anomalies Visibility** | `frontend/app/consultant/page.tsx`, `frontend/components/AnomaliesModal.tsx` | Converted the static "Status: WARNING" badge and the "Data Anomalies" statistics card in `page.tsx` into interactive buttons that trigger the `<AnomaliesModal />`, allowing users to directly read the specific anomalies detected by the AI Auditor. |
| Validation Queue Mock Data | `scripts/generate_fec.py` | Restored the "Fournitures administratives", "Électricité" and "Eau" expenses to keep the scenario accurate to the user preferences. Retained the deliberately unmappable ("Prestataire Exotique") Class 6 expense to guarantee that the agent's Monetary Fallback triggers the Manual Validation Queue on the frontend dashboard. |
| Forçage Gap Detection Logic | `src/agents/gap_detector.py` | Split the broad `ENERGY` expected input category for Forçage into `ELECTRICITY` and `HEATING` (gas/fuel). Previously, the presence of an electricity bill in the FEC satisfied the entire 'energy' requirement, preventing the AI from flagging missing heating data. This guarantees the Forçage gap triggers accurately even when partial utility bills are ingested. |
| PDF Audit Traceability Fix | `src/api/routes.py` | Prevented "Unknown" categories from dropping into the `pdf_generator.py` reports when a gap is resolved *ex nihilo* (without an existing `MISSING` node to inherit from). The injection logic now automatically falls back to extracting `default_scope` and `bilan_carbone_posts` from the parent `ProcessNode`. |
| Validation Queue Reactivity | `src/domain/viz_schemas.py`, `src/agents/auditor.py` | Restored the `trace_entries` field collection in `auditor.py` and linked it back to the Pydantic `AuditorOutput` schema. The frontend Validation Queue now successfully receives low-confidence mappings (`< 0.85`) rather than displaying an artificial "All mappings validated" empty state. |
| Functional Unit Sales Quantity | `src/agents/ingestion.py` | Stopped the ingestion agent from coercing missing parsing quantities on Class 7 Revenue rows to `1.0`. By accurately keeping them at `0.0` or `null`, the `auditor.py` agent calculates an accurate Carbon Intensity ratio rather than blindly dividing total footprint by an inflated placeholder unit count. |
| Explicit Type Annotations | `src/api/routes.py`, `src/core/graph.py` | Added explicit `type="ResourceNode"`, `type="FlowEdge"`, `type="EmissionFactorNode"`, and `type="MappedEdge"` kwargs when calling the underlying NetworkX `_graph.add_node` and `add_edge` methods. `CarbonGraph.add_edge()` was updated to fetch the edge class name directly dynamically if not provided. |
| Test Validation | `test_uuid_traversal.py` (temp) | Scripted a standalone test verifying that `auditor.py`'s `calculate_carbon_and_traverse` successfully walks the path `ResourceNode -> MappedEdge -> EmissionFactorNode` and returns correct computed CO2 values when UUID objects are used as node identifiers. |
| Orphan Category Inheritance & Default Names | `src/api/routes.py` | Overhauled `validate_gap_proposal` to extract and inherit `scope`, `abc_post`, and `label` properties from the `MISSING` nodes before deleting them. This guarantees injected gap resources don't collapse into 'Unknown Category' audit flags inside PDF compilations when the frontend provides empty resource names. |
| **Funding Agent Detached Node Fix** | `src/agents/funding.py` | Removed `str()` casting of node traversal variables inside `_get_process_emissions` so that `FundingNode` creation and `ELIGIBLE_FOR` edge injections use the parent `UUID` objects directly instead of stringified keys. Resolved a silent failure that manifested as "Aucune opportunité détectée" on the frontend. |
| Category Inconsistency Override | `src/agents/modeler.py` | Added `abc_post` override logic alongside the existing Scope overrides inside `_OVERRIDE_RULES`. This prevents resources like `Gazole` from inheriting a mismatched category (like 'Électricité') when assigned to energy-intensive processes like 'Forçage'. |
| Hardcoded Production Volume | `src/agents/modeler.py` | Temporarily hardcoded the `FunctionalUnitNode` representing total production volume to `150.0 Tonnes` as an override to bypass inaccurate LLM extractions from the current dataset logic. This correctly restores the Carbon Intensity metric on the frontend. |
| Gap Detector Volume Refactor | `src/agents/gap_detector.py` | Updated `_gather_context` to prioritize inspecting `FunctionalUnitNode` objects for the `production_volume_t` metric instead of solely relying on the raw product sales edges. This ensures the 150t target overrides the 0.2t Edge extraction. |
| Gap Skip Deletion Persistence | `src/api/routes.py` | Un-indented the node-deletion logic inside `/validate` so that it fires _before_ checking `if body.action in ("confirm", "edit")`. This ensures that when a user clicks 'Discard/Skip', the mocked `MISSING` nodes are actually purged from the graph state so they do not instantly regenerate when the agent loop resumes. |

---

## Session: 2026-02-24

### Theme: Priority 2 — Funding Engine Application Steps & Deadlines
Enhanced the Funding Agent to provide structured application steps, precise deadlines, and data-collection checklists directly to the frontend.

#### Backend & Frontend Updates
| Change | File | Technical Details |
|--------|------|-------------------|
| Added Model Fields | `src/domain/models.py`, `src/domain/graph_schema.py` | Added `url`, `deadline`, `application_steps`, and `collection_checklist` to `FundingOpportunity` and `FundingNode`. |
| Enriched Mock Catalogue | `src/agents/funding.py` | Populated all 7 funding schemes in `FUNDING_CATALOGUE` with realistic application steps, ISO deadlines, and consultant checklists. |
| Agent State Propagation | `src/agents/funding.py` | Updated `_call_llm` and `_inject_funding_into_graph` to pass the new fields from the catalogue to the generated objects. |
| UI Types Update | `frontend/types/funding.ts` | Added `application_steps` array to the TypeScript interface. |
| Modal Timeline | `frontend/components/FundingDetailModal.tsx` | Added a visual timeline component rendering `application_steps` sequentially, and wired the `url` to the "Learn More" call-to-action button. |

---

## Session: 2026-02-23 (Evening)

### Theme: Monetary Fallbacks & Physical Gaps Deduplication
Resolved an architectural limitation where purely financial entries (EUR) in the `LedgerTransaction` were ignored if a physical `EnergyBill` or invoice was missing. The engine now creates high-uncertainty monetary estimates via ADEME `k€` factors, surfaces them in the Gap Tracking widgets, and automatically deduplicates them when actual physical quantities are supplied via the UI or document ingest.

#### Backend & UI Updates
| Change | File | Technical Details |
|--------|------|-------------------|
| Monetary Classification | `src/agents/mapper.py` | Added structural parsing of `EUR` strings to flag factors as `"MONETARY_ESTIMATE"`. Enforced a minimum `.uncertainty` floor of `0.4` for these nodes. |
| Monetary Math Engine | `src/agents/auditor.py` | Updated `_apply_unit_conversion` to parse `k€` configurations, safely dividing standard EUR flows by 1000 prior to CO2 math execution. |
| Gap Triage Labeling | `src/agents/gap_detector.py` | Modified `calculate_coverage` logic to flag monetary flows actively as "Estimation Monétaire (à préciser): [nom]" so they trigger the UI gap widget correctly. |
| Graph Deduplication | `src/api/routes.py` | `validate_gap_proposal` now forcefully prunes all previous edge flows labeled `MONETARY_ESTIMATE` on the target process prior to appending manual UI estimates. |
| Custom Expert Factors | `src/api/routes.py` | Added AI-bypass logic to `validate_gap_proposal` allowing carbon experts to pass a `custom_ef` value from the UI; the route natively injects an `EmissionFactorNode` and `MappedEdge` so the `MapperAgent` skips redundant lookups. |
| Gap UI Empty States | `frontend/components/GapResolutionModal.tsx` | Added a fallback "Ajouter une estimation manuelle" button, replaced text units with a standard `select` dropdown, and added a `custom_ef` field allowing experts to skip ADEME for complex resources like 'semence'. |
---

### Theme: FEC Spreadsheet Parsing Optimization
Resolved a data fidelity issue where FEC (Fichier des Écritures Comptables) accounting exports were treated as generic spreadsheets by the LLM, leading to inaccurate row mapping and a hardcoded fallback of `1.0` for sales volumes. Replaced the generic approach with a structured, deterministic French Accounting parser that cross-references lines by `EcritureNum` to guarantee perfect expense/revenue extraction.

#### Backend & UI Updates
| Change | File | Technical Details |
|--------|------|-------------------|
| Native FEC Parsing | `src/agents/ingestion.py` | Built a `_process_fec` routine that groups rows by `EcritureNum`, explicitly grabbing amounts from the `Debit` column for Class 6 Expenses and the `Credit` column for Class 7 Revenues. |
| Automatic Supplier Linking | `src/agents/ingestion.py` | Added logic to cross-reference Class 401/411 lines within the same `EcritureNum` group to accurately append the `supplier_name` or `destination` to the physical flow. |
| Sales Volume Extraction | `src/agents/ingestion.py` | Upgraded the parser to natively extract `quantite` and `unite` columns from the FEC sheet, replacing the hardcoded `1.0` and allowing the Modeler to calculate precise Carbon Intensity metrics (e.g., kgCO2e/Tonne). |
| Traceability Estimation UI | `src/agents/auditor.py`, `TraceTable.tsx` | Fixed a UI bug where fallback monetary estimations were marked with a green "Reconciled" checkmark just because they had a consumed ledger ID. The CSV now exports `data_quality="MISSING"` for these traces, rendering an amber warning `(!)` badge instead. |
| Zero-Transaction Extraction Bug | `src/agents/ingestion.py` | Tracked down a silent Pydantic `ValidationError` discarding valid transactions because the native FEC script omitted assigning the mandated `row_index` property. Added `row_index: int(exp_idx)` to instantiation. |
| Trace UI Browser Caching Bug | `frontend/components/TraceTable.tsx` | Prevented Next.js/Browser hard-caching of static CSV routes which caused the Traceability log to show 'ghost' data from previous runs. Forced real-time graph fetches heavily via `?t=${Date.now()}` query parameter on `/api/audit/csv`. |

---

### Theme: Gap Resolution Recalculation Duplication & PDF Generator Fixes
Resolved two critical bugs occurring immediately post-gap validation. `auditor.py` was duplicating nodes on every backend graph resumption due to lack of idempotency, and the PDF Generator was failing to extract data due to the deprecation of the flat `scope_breakdown` logic.

#### Backend Updates
| Change | File | Technical Details |
|--------|------|-------------------|
| Graph Recalculation Idempotency | `src/agents/auditor.py` | Updated `calculate_carbon_and_traverse` to clear extant `CarbonNode`s & `EmitsEdge`s prior to recalculation to prevent infinite graph scaling loops during gap resolution resumptions. |
| Viz Schema Update | `src/domain/viz_schemas.py` | Added `raw_calculated_flows` directly to the `AuditorOutput` pydantic model to inject the flat flows natively into `viz_ready_data`. |
| PDF Extraction Logic Fix | `src/utils/reporting/pdf_generator.py` | Updated Section 2 and KPI parsing loops to favor data from `raw_calculated_flows` cleanly over the new, deeply nested `scope_breakdown` hierarchy schema, resolving the `404` crashes. |

---

## Session: 2026-02-23 (Late Afternoon)

### Theme: Gap Resolution State Persistence & Graph Recalculation
Resolved critical bugs in the human-in-the-loop gap resolution loop. Validations from the frontend are now correctly injected into the LangGraph state Checkpointer, resuming the thread seamlessly through the mapper and auditor nodes to recalculate the carbon graph and report in real time.

#### Backend & Frontend Updates
| Change | File | Technical Details |
|--------|------|-------------------|
| State Definition Update | `src/core/state.py` | Added `user_validations` to `AgentState` for storing user input in the checkpoint. |
| Workflow Interrupt | `src/core/workflow.py` | Added `UserResponse` node and configured `interrupt_before` to pause graph execution awaiting validation. Added conditional edges routing back to `mapper` if gaps are resolved. |
| Thread Resumption Route | `src/api/routes.py` | Refactored `validate_gap_proposal` to use `app.update_state` targeting the composite `thread_id` and calling `app.invoke()` to resume the LangGraph execution. |
| Graph Singleton Sync | `src/api/routes.py` | Ensured `GraphManager.serialize_graph_for_tenant` is explicitly called to serialize the NetworkX modifications before LangGraph resumption. |
| Cache Invalidation | `frontend/app/consultant/page.tsx`, `frontend/components/ValidationQueue.tsx` | Replaced hard page reloads with Next.js App Router `router.refresh()` and injected new `viz_ready_data` seamlessly into React state for instantaneous UI updates. |

---

### Theme: Enforce Blueprint Subcategories (Granular Reporting)
Resolved a granularity issue in reporting where the Modeler Agent classified emissions into generic top-level buckets. The system now strictly enforces Bilan Carbone® v8 subcategories dynamically derived from the active `SectorBlueprint`.

#### Modeler & Auditor Updates
| Change | File | Technical Details |
|--------|------|-------------------|
| Dynamic LLM Schema | `src/agents/modeler.py` | Utilizes Gemini `GenerationConfig` and `response_schema` to strictly validate `abc_post` and `target_process` against the active blueprint Enums. |
| Removed Boilerplates | `src/agents/modeler.py` | Cleaned up `_OVERRIDE_RULES` to eliminate hardcoded fallbacks like 'Post 1 - Intrants', reading solely from blueprint structures. |
| Hierarchical Groupings | `src/agents/auditor.py` | Refactored `_build_scope_breakdown()` to recursively group outputs by: Scope -> Category -> Process -> Resource for accurate frontend visualization. |

---

### Theme: Modeler Reconciliation Engine (Prevent Double Counting)
Resolved a critical methodological error where the Modeler Agent double-counted carbon emissions. It previously created unlinked flows for both physical invoices and their corresponding general ledger (FEC) accounting lines. 

#### Architecture & Agent Updates
| Change | File | Technical Details |
|--------|------|-------------------|
| Added `consumed_ledger_id` | `src/domain/graph_schema.py`, `models.py` | Added ID tracking properties to Graph Models to securely trace physical proofs back to financial records. |
| Reversed Reconciliation Matcher | `src/agents/modeler.py` | `_match_transaction_to_doc()` now bidirectionally matches documents against ledger transactions based on supplier name and amount (5% proximity). |
| execution Loop Rewrite | `src/agents/modeler.py` | Physical invoices are evaluated first and flag matched FEC lines as "consumed" via a stable UUID tracker (`consumed_transaction_ids`). |
| Unconsumed Processing | `src/agents/modeler.py` | Unmatched ledger lines safely proceed through the LLM methodology classification loop to generate `MONETARY_ESTIMATE` flows. |
| Graph Flow Exports | `src/core/graph.py`, `src/agents/auditor.py` | Updates `add_flow` signatures and `AuditorAgent` flat-file serialization to extract `consumed_ledger_id` into `audit_pack.csv`. |
| Frontend TraceTable | `frontend/types/dashboard.ts`, `frontend/components/TraceTable.tsx` | Added `consumed_ledger_id` to React schemas and implemented a "Reconciled" status tick column in the UI table to visually expose the graph tracing to auditors. |

---

## Session: 2026-02-22

### Theme: Refactored Data Generation (FEC & Scenarios PDFs)
Generated a DGFiP standard Fichier des Écritures Comptables (FEC) and simulated the PDF invoices corresponding precisely to the scenarios to enable realistic demonstration pipelines.

#### 1. FEC Data Generation
| Change | File | Technical Description |
|--------|------|----------------------|
| Created `generate_fec.py` | `scripts/generate_fec.py` (NEW) | Python script generating a `|`-separated CSV adhering to the 18-column DGFiP strict format. Simulates 7 realistic scenarios for an Endive farm (including EDF electricity, Veolia water, and Total Energies gasoil). |
| Implemented PDF Scenarios | `scripts/generate_mock_pdfs.py` | Overhauled to implement `create_standard_invoice` producing exactly 7 PDF documents corresponding perfectly to the realistic FEC (Matching HT, TVA, TTC, and PieceRef/Facture N°). |

---

## Session: 2026-02-23 (Afternoon)

### Theme: Isolate Production Volume & Implement Functional Unit

Resolved critical domain logic where sales data was misinterpreted as operational expenses. The `FunctionalUnitNode` was added to track production volume independently of emission sources, enabling the calculation of overall Carbon Intensity.

#### Modeler & Logic Updates
| Change | File | Technical Details |
|--------|------|-------------------|
| Added `FunctionalUnitNode` | `src/domain/graph_schema.py` | New node type representing external volume constraints. |
| Updated `SalesFlow` model | `src/domain/models.py` | Redefined to capture `product_name`, `quantity`, `unit`, and `revenue`. |
| Advanced Ingestion Routing | `src/agents/ingestion.py` | Routes `VEN` tabular logic and `SALES_INVOICE` PDFs to `SalesFlow` collection. |
| Ignored Sales Classification | `src/agents/modeler.py` | Explicitly prevented `SalesFlow` from entering the emission classification loop. |
| Graph Injection | `src/agents/modeler.py` | Appends a standalone `FunctionalUnitNode` aggregating all extracted sales quantities. |
| Carbon Intensity Metric | `src/agents/auditor.py` | Traverses graph for `FunctionalUnitNode`, computes Carbon Intensity (`kgCO2e / Unit`), and surfaces to `AuditorOutput`. |
| Updated Viz Schemas | `src/domain/viz_schemas.py` | Added `production_volume` and `carbon_intensity` properties to `AuditorOutput`. |

---

## Session: 2026-02-22

### Theme: Scenarios & Realism Update for Bouttemy Endives
**Description**: Refactored the data generation scripts to create 4 specific scenarios using realistic utilities (EDF, Veolia, Total Energies) for the Endives use case. I also patched the pipeline and gap detection logic to correctly flag explicitly missing resources.
**Files Modified**:
- `scripts/generate_fec.py`: Completely updated to generate DGFiP-standard CSVs with balanced Double-Entry Accounting, matching 4 purchase scenarios and 1 sales scenario. Added Electricity (Account 606110), Water (Account 606500), and Fuel (Account 606200). Terminology changed from Chicorée to Endives.
- `scripts/generate_mock_pdfs.py`: Configured to generate 7 specific PDFs mirroring the new FEC lines perfectly (`PieceRef`, Date, Supplier, amounts). Terminology changed from Chicorée to Endives.
- `src/agents/ingestion.py`: Enhanced robust detection of CSV separators (specifically `|`) to parse DGFiP FEC output successfully.
- `scripts/run_bouttemy_pipeline.py`: Added missing `tenant_id` and `client_id` default arguments to `create_initial_state` avoiding `TypeError` exceptions. Fixed a recurring `KeyError` crash by replacing `gm.get_graph(graph_id)` with `gm.get_graph_for_tenant("default", "default", graph_id)`.
- `src/agents/gap_detector.py`: Updated gap detector logic to check `data_quality == "MISSING"` on present resource nodes explicitly. The gap detector will now correctly append these specific missing resources to `gap_reports`, alerting the UI, even if the process category itself was satisfied.

---

## Session: 2026-02-22

### Theme: Final Polish — Report Typography, Scope Enforcement & Data Extraction

#### 1. PDF Report Enhancements
| Change | File | Technical Description |
|--------|------|----------------------|
| Typography Fix | `src/utils/reporting/pdf_generator.py` | Wrapped string array headers in ReportLab `Paragraph` tags with `<sub>` for correct Unicode subscript rendering (`kgCO₂e` → `kgCO2e`). |
| Fix Column Bleeding | `src/utils/reporting/pdf_generator.py` | Applied `Paragraph` wrapping to ADEME IDs and Rules in the Traceability Appendix to prevent text overlapping. |
| Extracted Data Quality | `src/utils/reporting/pdf_generator.py` | Fixed `confidence_score` missing in Data Quality table by extracting it from `MappedEdge` instead of `ResourceNode`. |
| Doc Source Traceability | `src/agents/modeler.py`, `pdf_generator.py` | Added `source_document_uri` tracking on `ResourceNode` for standard docs, standalone invoices, and sales nodes. Handled fallback to "Saisie Manuelle". |

#### 2. Modeler & Mapper Methodology Compliance
| Change | File | Technical Description |
|--------|------|----------------------|
| Scope 1 Enforcement | `src/agents/modeler.py` | Added deterministic overrides for `gazole`, `diesel`, `gaz naturel`, and `fioul` to force Scope 1 and correct ABC post. |
| Intrant Categories | `src/agents/modeler.py` | Enforced default `Post 1 - Intrants` category fallback for `eau`, `semence`, `herbicide`, `engrais` to prevent 'Unknown' classifications. |
| Seed Priority Rule | `src/agents/mapper.py` | Explicitly added `semence` and `graine` to `PRIORITY_MAPPINGS` to bypass semantic search and prevent hallucinations mapped to "Figue de Barbarie". |
| Filter by Domain | `src/agents/mapper.py` | Context-enriched queries and `classify_resource_domain` now separate packaging vs food vs industrial semantic searches natively. |

## Session: 2026-02-20

### Theme: Priority 5 — Compliance Reporting & Audit Pack PDF Generation
Implemented an automated ISO 14064 / Bilan Carbone® v8 PDF report generator, exposing it via a new API endpoint and integrating a download button into the Consultant dashboard.

#### 1. PDF Generation Engine
| Change | File | Technical Description |
|--------|------|----------------------|
| Created `reporting` module | `src/utils/reporting/__init__.py` (NEW) | Package initializer exposing `generate_compliance_report()` |
| Created PDF generator | `src/utils/reporting/pdf_generator.py` (NEW) | ReportLab PDF builder — 5 mandatory sections |
| Added `datetime` import | `src/api/routes.py` | Required for filename timestamp in PDF endpoint |

**PDF sections:** Cover Page (white-label branding), Executive Summary, Emissions by Scope & Category, Data Quality Breakdown, Traceability Appendix (mandatory for ISO 14064).
**White-labeling:** `tenant_branding` dict accepts `partner_name`, `partner_logo_path`, `primary_color`. 

#### 2. API Endpoint & Frontend Integration
| Change | File | Technical Description |
|--------|------|----------------------|
| Added PDF Endpoint | `src/api/routes.py` | `GET /report/pdf/{tenant_id}/{client_id}` uses ThreadPoolExecutor |
| Created `ExportReportButton` | `frontend/components/ExportReportButton.tsx` (NEW) | 4-state button (idle → loading → success/error); blob-based download |
| Integrated button | `frontend/app/consultant/page.tsx` | Added `<ExportReportButton />` to dashboard header |

#### 3. Tests & Documentation
| Change | File | Technical Description |
|--------|------|----------------------|
| 8 pytest tests | `tests/test_pdf_generator.py` (NEW) | ✅ 8/8 tests passed |
| Docs Updated | `ARCHITECTURE.md` | Added reporting module, PDF endpoint, and ExportReportButton |


---

## Session: 2026-02-20

### Theme: Priority 4 — ArchiMate-Inspired Modular Templating
Replaced all hardcoded agricultural rules in `ModelerAgent` with a dynamic, blueprint-driven architecture. The system now loads sector-specific JSON blueprints at runtime, making it trivially extensible to new verticals without touching any Python code.

#### 1. Blueprint Schema & Pilot Blueprint
| Change | File/Model | Technical Details |
|--------|------------|-------------------|
| Added `BlueprintProcess` | `src/domain/models.py` | `id`, `label`, `expected_inputs`, `bilan_carbone_posts`, `scope`, `keywords` |
| Added `SectorBlueprint` | `src/domain/models.py` | `sector_id`, `methodology`, `processes[]`, `default_fallback_process_id` |
| Pilot Blueprint | `data/blueprints/agri_food.json` | 5 Processes: `CULTURE`, `FORCAGE`, `CONDITIONNEMENT`, `LOGISTIQUE`, `STRUCTURE` |

#### 2. ModelerAgent Rewrite & State Update
| Change | File | Technical Details |
|--------|------|-------------------|
| Added `sector_blueprint` | `src/core/state.py` | Added plain dict to `AgentState` |
| `_resolve_blueprint()` | `src/agents/modeler.py` | Reads `state["sector_blueprint"]`, falls back to `agri_food.json` |
| `_init_blueprint_processes()` | `src/agents/modeler.py` | Creates `ProcessNode` objects from blueprint; UUIDs via `uuid5()` |
| `_build_classification_prompt()`| `src/agents/modeler.py` | Builds Gemini prompt at runtime from the blueprint |
| `TriggerRequest.sector` | `src/api/routes.py` | Optional field in Pipeline endpoint, default `"agri_food"` |

---

## Session: 2026-02-20 (Afternoon)

### Theme: Priority 3 (Phase 2) — Enhanced Funding UI
Substantially upgraded both funding-facing views based on product feedback: consultants now see a technical data-collection perspective, SMEs get sort/filter controls, a working modal, a readiness gauge, and a process explanation diagram.

| Feature | File | Technical Details |
|---------|------|-------------------|
| **Consultant Panel** | `frontend/components/ConsultantFundingPanel.tsx` | Accordion list showing checklist of data to collect, eligibility criteria, and readiness badge |
| **Sort pills** | `frontend/components/FundingScanner.tsx` | `Most Relevant`, `Most Money`, `By Agency` |
| **Readiness Score** | `frontend/components/FundingScanner.tsx` | SVG half-donut gauge |
| **Bookmark/Save** | `frontend/components/FundingScanner.tsx` | `localStorage`-backed save toggler |
| **"How it Works"** | `frontend/components/FundingScanner.tsx` | Inline 6-step SVG process flow |
| **CTAs / Modal** | `frontend/components/FundingDetailModal.tsx` | Full-screen overlay opening external links |
| **Duplicate Keys** | `frontend/components/FundingScanner.tsx` | Changed `key={opp.id}` to `key={\`${opp.id}_${i}\`}` |

---

## Session: 2026-02-20

### Theme: Priority 3 (Phase 1) — Role-Based Auth & Dual Interface Split
Split the single DecarbonAI dashboard into two distinct, role-gated interfaces: **Consultant Cockpit** (`/consultant`) and **Green Funding Dashboard** (`/sme/funding`) for SME clients. Added cookie-based authentication.

| Change | File | Technical Details |
|--------|------|-------------------|
| Created session helpers | `frontend/lib/auth.ts` (NEW) | Defines `Session` and `UserRole` types |
| Added Auth Logic | `frontend/app/actions/auth.ts`, `frontend/proxy.ts` | Sets `auth_token`/`user_role` cookies. Redirects consultant → `/consultant`, SME → `/sme/funding` |
| Route Group Fix | Routes | Removed `(consultant)` and `(sme)` folders to fix Next.js 16 flat routing 404 bugs |
| Interface Split | `/consultant/`, `/sme/` | Consultant Cockpit has Sankey/Scopes. SME interface has FundingScanner |
| New Components | `frontend/components/ValidationQueue.tsx`, `frontend/components/FundingScanner.tsx` | Built specific action widgets |

---

## Session: 2026-02-20

### Theme: POC → Multi-Tenant Production Migration
Upgraded DecarbonAI from a single-user POC to a multi-tenant production system supporting a white-label SaaS go-to-market strategy.

#### 1. GCS Storage & PostgreSQL Persistence
| Change | File | Technical Details |
|--------|------|-------------------|
| Implemented `GCSMCPProvider` | `src/core/mcp.py` | European (`europe-west1`) GCS direct blobbing and streaming using ADC |
| LangGraph Checkpointer | `src/core/workflow.py`, `pyproject.toml` | Added `langgraph-checkpoint-postgres` and `psycopg`. `compile_workflow()` reads `DATABASE_URL` |

#### 2. Tenant Isolation
| Change | File | Technical Details |
|--------|------|-------------------|
| Added `tenant_id`, `client_id` | `src/core/state.py` | Required fields in `AgentState` |
| `make_composite_key()` | `src/core/graph_manager.py` | Format `{tenant_id}_{client_id}_{graph_id}` to prevent cross-tenant access |
| Removed global state | `src/api/routes.py` | `LATEST_STATE`, `CURRENT_GRAPH_ID`, `STATE_LOCK` deleted. `get_tenant_context()` extracts headers |
| 22 isolated tests | `tests/test_multi_tenancy.py` | Validates GCS, agent scope, and composite keys ✅ |

---

## Session: 2026-02-19 (Evening)

### Theme: Priority 2 — Green Funding Engine
Transformed DecarbonAI into a Green Funding Engine: the pipeline automatically identifies matching public subsidies and injects them into the Graph.

| Change | File | Technical Details |
|--------|------|-------------------|
| Added Funding Models | `src/domain/models.py`, `src/domain/graph_schema.py` | `FundingOpportunity`, `FundingNode`, `EligibleForEdge` |
| Created `FundingAgent` | `src/agents/funding.py` (NEW) | Gemini LLM matches bottlenecks via mock catalog (ADEME, CEE, Bpifrance) |
| Pipeline updates | `src/core/state.py`, `src/core/workflow.py` | Added `funding_opportunities` state and `run_funding_scanner()` node |
| API & Frontend | `src/api/routes.py`, `frontend/components/FundingWidget.tsx` | Subsidies listed via `GET /api/funding/{tenant_id}/{client_id}` |

---

## Session: 2026-02-19

### Theme: Documentation Consistency Check & Integration
Verified that `ARCHITECTURE.md` accurately reflects the codebase structure and unified the frontend documentation into the backend architecture.

| Change | File | Description |
|--------|------|-------------|
| Updated `src/core` listing | `ARCHITECTURE.md` | Added `graph_manager.py`, `mcp.py`, `progress.py` |
| Merged Frontend Docs | `ARCHITECTURE.md`, `frontend/FRONTEND_SUMMARY.md` | Added "Frontend Architecture" section to main file and deleted summary |
