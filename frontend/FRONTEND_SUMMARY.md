# DecarbonAI Frontend - Project Completion Report

This document summarizes the full implementation of the DecarbonAI frontend platform, built to transform raw auditing data into an interactive, AI-enhanced carbon analysis tool.

## 🏗 Architecture & Tech Stack
- **Framework**: Next.js 15 (App Router)
- **Language**: TypeScript
- **Styling**: Tailwind CSS v4 with a custom "Forest & Beige" theme.
- **Visualizations**: 
  - **Sankey Diagrams**: `@nivo/sankey`
  - **Knowledge Graph**: `react-force-graph-2d`
- **Security**: HttpOnly Cookie-based Auth with Next.js Middleware.

---

## 🚀 Implemented Modules

### 1. Dashboard & Emissions Analytics
- **Summary**: Real-time visualization of carbon flows and audit status.
- **Key Features**:
  - Interactive **Sankey Chart** showing emission sources to site processes.
  - **KPI Cards** for total emissions, data anomalies, and status.
  - **Traceability Table** providing granular data for every emission factor used.
- **Files**: `app/page.tsx`, `components/SankeyChart.tsx`, `components/TraceTable.tsx`.

### 2. Gap Detection & Resolution System
- **Summary**: An interactive workflow to resolve missing or uncertain data points.
- **Key Features**:
  - **Gap Widget**: Real-time alerts for missing production or consumption data.
  - **Smart Resolution Modal**: Displays AI-inferred context (production volume, surface area) and allows confirmation of AI-estimated consumption.
- **Files**: `components/GapWidget.tsx`, `components/GapResolutionModal.tsx`, `public/data/gaps.json`.

### 3. Knowledge Graph Visualization
- **Summary**: A physics-based exploration of the full carbon traceability chain.
- **Key Features**:
  - Full-screen **Force-Directed Graph**.
  - Color-coded nodes (Processes, Resources, Sites, Emission Factors).
  - Interactivity: Click to zoom, side panel with metadata.
- **Files**: `app/graph/page.tsx`, `public/data/knowledge_graph.json`.

### 4. File Ingestion & Mock OCR
- **Summary**: A module for importing raw accounting/production documents.
- **Key Features**:
  - **Drag & Drop** interface.
  - **Mock OCR Logic**: Simulated processing delay and audit result generation.
- **Files**: `app/import/page.tsx`, `app/actions/upload.ts`.

### 5. Authentication & Routing
- **Summary**: Secure access control for the platform.
- **Key Features**:
  - **Protection**: Middleware-based redirection for unauthenticated users.
  - **Credentials**: Simple `admin`/`admin` login for POC development.
- **Files**: `app/login/page.tsx`, `middleware.ts`, `app/actions/auth.ts`.

### 6. AI Analyst Integration
- **Summary**: A conversational interface for data insights.
- **Key Features**:
  - Floating **Chat UI** with glassmorphism styling.
  - Response simulation for carbon reduction strategies.
- **Files**: `components/ChatInterface.tsx`.

---

## 🎨 Visual Identity
- **Dark Mode Support**: Fully integrated but defaults to a custom palette.
- **Primary Background**: `#6fa574` (Forest Green)
- **Card Background**: `#cec9b3` (Beige/Tan)
- **Text**: High-contrast slate variants (`text-slate-900` on cards).

---

## 🛠 Running the Application
```bash
cd frontend
npm install
npm run dev
```
Access at: **http://localhost:3000**
