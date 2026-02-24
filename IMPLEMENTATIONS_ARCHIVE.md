# IMPLEMENTATIONS_ARCHIVE.md — DecarbonAI Technical Historical Changelog

This document serves as an archive for older technical implementations, architecture decisions, and bug fixes made to the DecarbonAI platform prior to February 2026. For active and recent development, refer to `IMPLEMENTATIONS.md`.

---

## Pre-existing Implementation (Before 2026-01-15)

### Core Architecture
| Component | File(s) | Description |
|-----------|---------|-------------|
| **FastAPI Backend** | `src/api/app.py`, `src/api/routes.py` | REST API for document upload, pipeline trigger, and data visualization |
| **LangGraph Workflow** | `src/core/workflow.py` | Multi-agent pipeline orchestration |
| **Knowledge Graph Engine** | `src/core/graph.py` | NetworkX-based `CarbonGraph` wrapper for nodes and edges |
| **Domain Models** | `src/domain/models.py`, `src/domain/graph_schema.py` | Pydantic models for transactions, documents, and graph nodes |
| **State Definition** | `src/core/state.py` | `AgentState` TypedDict for LangGraph |

### Agents
| Agent | File | Purpose |
|-------|------|---------|
| **IngestionAgent** | `src/agents/ingestion.py` | Parses CSV ledgers and PDF invoices using Gemini |
| **ModelerAgent** | `src/agents/modeler.py` | Builds ResourceNodes and links to ProcessNodes |
| **EmissionMapperAgent** | `src/agents/mapper.py` | Matches resources to ADEME emission factors |
| **GapDetectorAgent** | `src/agents/gap_detector.py` | Identifies missing data and generates smart proposals |
| **AuditorAgent** | `src/agents/auditor.py` | Calculates carbon emissions and validates data |
| **AnalystAgent** | `src/agents/analyst.py` | Conversational AI for answering user questions |

### Frontend
| Component | File(s) | Description |
|-----------|---------|-------------|
| **Next.js App** | `frontend/app/` | Dashboard, graph explorer, import wizard |
| **SankeyChart** | `frontend/components/SankeyChart.tsx` | Carbon flow visualization |
| **GapResolutionModal** | `frontend/components/GapResolutionModal.tsx` | Interactive gap resolution UI |

### Scripts
| Script | Purpose |
|--------|---------|
| `scripts/run_bouttemy_pipeline.py` | End-to-end pipeline for Bouttemy endives use case |
| `scripts/visualize_graph.py` | Generates interactive HTML visualization of the Knowledge Graph |
| `scripts/ingest_ademe.py` | Ingests ADEME Base Carbone CSV into structured format |

---

## Session: 2026-01-15

### Theme: Architecture Refactoring for Scalability
Addressed structural issues in state management, parallel execution, and data source abstraction to prepare for production deployment.

### 1. State Management Refactoring
**Problem:** `AgentState` contained a non-serializable `nx.Graph` object, breaking LangGraph persistence.
| Change | File | Technical Description |
|--------|------|----------------------|
| Removed `graph_snapshot: Any` | `src/core/state.py` | Eliminated non-serializable graph from state |
| Added lightweight references | `src/core/state.py` | Added `graph_id`, `active_node_ids`, `current_process_id` |
| Created `create_initial_state()` | `src/core/state.py` | Factory function for consistent state initialization |

### 2. GraphManager Singleton
**Problem:** Graph management was coupled to agent state, causing serialization and concurrency issues.
| Change | File | Technical Description |
|--------|------|----------------------|
| Created `GraphManager` class | `src/core/graph_manager.py` | Thread-safe singleton for managing `CarbonGraph` instances |
| Methods implemented | — | `create_graph()`, `get_graph()`, `has_graph()`, `delete_graph()`, `serialize_graph()`, `clear_all()` |
| Helper function | — | `get_graph_manager()` for easy access |

### 3. MCP (Model Context Protocol) Abstraction
**Problem:** `IngestionAgent` was tightly coupled to local file paths, preventing cloud storage integration.
| Change | File | Technical Description |
|--------|------|----------------------|
| Created `MCPProvider` ABC | `src/core/mcp.py` | Abstract interface for data source access |
| Created `MCPResource` model | `src/core/mcp.py` | Pydantic model for resource metadata |
| Implemented providers | `src/core/mcp.py` | Concrete provider for local file system & stub for GCS |
| Updated `IngestionAgent` | `src/agents/ingestion.py` | All file I/O now uses `mcp_provider` interface |

### 4. Parallel Ingestion Workflow
**Problem:** Documents were processed sequentially, creating a bottleneck.
| Change | File | Technical Description |
|--------|------|----------------------|
| Added `route_by_source_type()` | `src/core/workflow.py` | Conditional branching using LangGraph `Send()` |
| Added parallel execution | `src/core/workflow.py` | Document vs Tabular branches + `sync_ingestion()` map/reduce merge |

### 5. Downstream Agent Updates & API Refactoring
**Problem:** Agents and routes directly accessed `state["graph_snapshot"]` which no longer exists.
| Change | File | Technical Description |
|--------|------|----------------------|
| Updated graph access | Affected Agents | `src/agents/*.py` use `get_graph_manager().get_graph()` pattern |
| API Routes Refactoring | `src/api/routes.py` | Updated all endpoints to use `CURRENT_GRAPH_ID` and new GraphManager |

---

## Session: 2026-01-15 (Evening)

### Theme: Real-Time Pipeline Progress Visualization
Added Server-Sent Events (SSE) streaming to show users what agents are doing during analysis.

### 1. Progress Manager Module
**Problem:** Users had no visibility into pipeline progress beyond "Analyzing..."
| Change | File | Technical Description |
|--------|------|----------------------|
| Created `ProgressManager` class | `src/core/progress.py` | Thread-safe singleton with event queue for SSE |
| SSE subscription | `src/core/progress.py` | `subscribe()` / `unsubscribe()` for async consumer queues |
| Agent Integration | Agents | Emitting stage start/complete and granular "thinking" messages |
| Added `/pipeline/stream` | `src/api/routes.py` | SSE endpoint returning real-time progress events |

### 2. Frontend Pipeline Progress Component
| Change | File | Technical Description |
|--------|------|----------------------|
| Created `PipelineProgress.tsx` | `frontend/components/PipelineProgress.tsx` | Visual stage progression with animations and SSE client |
| API Route Updates | `frontend/app/import/page.tsx` | Disabled UI buttons until pipeline complete |

### 3. Critical Bug Fixes (Session End)
**Problem 1:** `LangGraph InvalidUpdateError` during parallel ingestion branches.
**Problem 2:** API freezing during pipeline execution because of main-thread blocking.
| Fix | File | Technical Details |
|-----|------|-------------------|
| **Parallel Execution State** | `src/core/state.py` | Added `Annotated[List, operator.add]` modifiers to all list fields |
| **Non-Blocking Execution** | `src/api/routes.py` | Switched from `BackgroundTasks` to `ThreadPoolExecutor` |

---

## Session: 2026-01-20

### Theme: Critical Bug Fixes - Production Blocking Issues
Senior code review identified and resolved critical bugs preventing the application from functioning end-to-end.

### 1. LangGraph Routing Failure
**Problem:** Pipeline never started after upload. `route_by_source_type()` returned empty `Send` list causing silent failure.
| Fix | File | Technical Details |
|-----|------|-------------------|
| Validation error handling | `src/core/workflow.py`, `routes.py` | Raises explicit `ValueError` caught and surfaced via ProgressManager |

### 2. SSE Race Condition & Navigation Loss
**Problem:** SSE connected after start missing early events. Navigating away from import destroyed state.
| Fix | File | Technical Details |
|-----|------|-------------------|
| Eager SSE connection | `frontend/app/page.tsx` | Connects on mount, replaying buffered events |
| UI State Restoration | `frontend/app/import/page.tsx` | Fetch backend `/api/status` on mount to resume pending analysis UI |

---

## Session: 2026-01-20 (Afternoon)

### Theme: Architecture Fixes & Code Quality Improvements
Addressed thread safety, environment variables, and remaining issues from code review.

### 1. Thread Safety for Global State
**Problem:** `LATEST_STATE` and `CURRENT_GRAPH_ID` globals were accessed without locks.
| Fix | File | Technical Details |
|-----|------|-------------------|
| Added `STATE_LOCK` | `src/api/routes.py` | Wrapped file I/O, `LATEST_STATE` updates, and endpoints in `threading.Lock()` |

### 2. Configuration & Quality Updates
| Fix | File | Technical Details |
|-----|------|-------------------|
| API_URL handling | Frontend files | Moved hardcoded URLs to `NEXT_PUBLIC_API_URL` / `BACKEND_URL` env vars |
| File Validation | `src/core/workflow.py` | `validate_file_exists()` before routing |
| Enum usage | `src/core/workflow.py` | Magic strings replaced with `AgentStage.*.value` |

---

## Session: 2026-01-27

### Theme: Senior Bug Fixes - Comprehensive UI/Backend Integration
Systematic fix of all remaining bugs preventing the UI from consistently working with the backend.

### 1. UI SSE & State Fixes
**Problem:** Duplicate SSE connections and inconsistent backend API URL references.
| Fix | File | Technical Details |
|-----|------|-------------------|
| Normalized API URLs | All Frontend | Standardized fallbacks to `http://localhost:8000` |
| Master SSE Tracker | `frontend/components/PipelineProgress.tsx`| Unified SSE connection into one component, removed independent homepage tracker |
| Added CHECKING state | `frontend/app/import/page.tsx` | Robust handling of 'processing', 'completed', 'failed', 'idle' navigation syncs |

### 2. CRITICAL API & ProgressManager Deadlocks
**Problem:** Deadlocks in SSE progress loop. Gap Resolution sometimes failed mapping updates.
| Fix | File | Technical Details |
|-----|------|-------------------|
| Deep `Thread_Lock` on Gap Update| `src/api/routes.py` | Re-fetches `LATEST_STATE["gap_reports"]` inside lock before updates + handles 500 cleanly |
| Reentrant deadlock fix | `src/core/progress.py` | Extracted non-locking `_reset_internal()` logic so `start_pipeline()` lock didn't double-acquire `reset()` lock |
| Cloud Config consistency | `src/agents/*.py`, `config.py`| Centralized `LOCATION="us-central1"` for Gemini reliability |

### 3. Gap Analysis / Carbon Enhancements Documented
Created `CARBON_EXPERT_FIXES.md` after audit results identified missing domain context ("Huile hydraulique" mapped as "Huile d'avocat"). Required future action for `PRIORITY_MAPPINGS`.
