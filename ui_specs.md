# Spécifications UI & API Contract - DecarbonAI

Ce document définit les contracts de données (JSON) pour le Frontend.

> **CRITICAL:** Visualiser la traçabilité complète (Preuve -> Flux -> Impact).

---

## 0. Ingestion & Pipeline Status (Upload Flow)
**Endpoint:** `GET /jobs/{id}`
**Objet:** `JobStatus`

```json
{
  "jobId": "job_123",
  "status": "PROCESSING",
  "step": "MAPPING", // steps: INGESTION, MODELING, MAPPING, AUDITING, COMPLETED
  "progress": 75,
  "logs": [
    { "level": "INFO", "message": "Ingestion: 20 PDFs processed." },
    { "level": "WARN", "message": "Low confidence match for 'Carton' (Score: 0.55)" }
  ]
}
```

---

## 1. Cartographie des Flux (Sankey Diagram)
**Endpoint:** `GET /api/viz/sankey`
**Objet:** `SankeyData`

**Règle UX:**
*   Les nœuds avec `confidence < 0.7` doivent avoir une bordure **ROUGE** (Alerte Visuelle).
*   Tooltip doit afficher la **Règle de Mapping** (ex: "Semantic Search [Monetary]").

```json
{
  "nodes": [
    { "id": "N1", "label": "Fournisseurs Tiers", "category": "SOURCE", "color": "#E0E0E0" },
    { "id": "N4", "label": "Scope 1 (Direct)", "category": "EMISSION", "color": "#E74C3C" }
  ],
  "links": [
    { 
      "source": "N1", "target": "N4", 
      "value": 1500, 
      "unit": "tCO2e", 
      "confidence": 0.55, 
      "tooltip": "Intrants (Score: 0.55 - Monetary Estimate)" 
    }
  ]
}
```

---

## 2. Data Explorer & Correction (Audit View)
**Endpoint:** `GET /api/audit/transactions`
**Objet:** `AuditRow[]`

**Fonctionnel:** Table éditable. Tri par défaut sur `matchScore` (ascendant).

```json
[
  {
    "id": "node_xyz",
    "sourceLabel": "CARTONS D'EMBALLAGE",
    "quantity": 3200,
    "unit": "EUR",
    "mappedFactor": {
      "id": "fe_uuid_123",
      "name": "Service Papier et carton",
      "uncertainty": 0.3
    },
    "matchScore": 0.55,
    "matchRule": "Semantic Search [Monetary]", 
    "status": "NEEDS_REVIEW" // ENUM: VALIDATED, NEEDS_REVIEW, CORRECTED
  }
]
```

**Endpoint Correction:** `PATCH /graph/node/{id}`
```json
{
  "mappedFactorId": "new_fe_uuid_456",
  "comment": "Correction manuelle par l'expert"
}
```

---

## 3. Répartition par Scope (Drill-down)
**Endpoint:** `GET /api/viz/scopes`

```json
{
  "totalEmissions": 5420.5,
  "unit": "tCO2e",
  "breakdown": [
    {
      "scopeId": "scope_1",
      "label": "Scope 1",
      "value": 420.5,
      "categories": [
          { "name": "Combustion Mobile", "value": 120 }
      ]
    }
  ]
}
```

---

## 4. Assistant "Chat with Data"
**Endpoint:** `POST /api/chat/ask`

```json
// Request
{ "question": "Pourquoi le Scope 3 explose ?", "context": "view_dashboard" }

// Response
{ 
  "answer": "Hausse de 15% due au Fret Aérien (Factures DHL du 12/12).", 
  "sources": [{ "label": "Fret Aérien", "value": 500 }] 
}
```

---

## 5. 🆕 Gap Detection & Resolution System (Interactive Data Completion)

> **Principe UX:** L'IA fait 95% du travail. L'utilisateur ne fait que **valider**.
> Les questions vagues ("Utilisez-vous de l'énergie ?") sont interdites.
> On affiche des **propositions pré-calculées** basées sur le contexte.

### User Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         GAP RESOLUTION FLOW                              │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  [Dashboard] ──▶ [Gap Widget] ──▶ [Process Detail] ──▶ [Validation]     │
│                      │                   │                   │           │
│                      ▼                   ▼                   ▼           │
│                 GET /gaps         GET /gaps/{id}      POST /validate     │
│                                                                          │
│  ┌──────────┐    ┌──────────────┐    ┌────────────────┐                 │
│  │ 🔴 3 gaps│───▶│ Process Card │───▶│ Smart Proposal │                 │
│  │ to fill  │    │ + Context    │    │ [✓] [✎] [📎]  │                 │
│  └──────────┘    └──────────────┘    └────────────────┘                 │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

---

### 5.1 List All Gaps (Dashboard Widget)
**Endpoint:** `GET /api/gaps`
**Description:** Returns all processes with missing data, sorted by severity.

**Response: `GapSummary[]`**

```typescript
// TypeScript Interface
interface GapSummary {
  process_id: string;
  process_name: string;
  process_key: string;          // Internal key: FORCAGE, CULTURE, etc.
  severity: "CRITICAL" | "MEDIUM" | "LOW";
  coverage_score: number;       // 0.0 to 1.0 (0 = no data, 1 = complete)
  missing_data_types: string[]; // ["ENERGY", "WATER", "TRANSPORT"]
  proposals_count: number;      // Number of pre-calculated proposals available
}
```

```json
// Response Example
{
  "total_gaps": 3,
  "critical_count": 2,
  "gaps": [
    {
      "process_id": "uuid-forcage-123",
      "process_name": "Forçage Hydroponique",
      "process_key": "FORCAGE",
      "severity": "CRITICAL",
      "coverage_score": 0.0,
      "missing_data_types": ["ENERGY", "WATER"],
      "proposals_count": 3
    },
    {
      "process_id": "uuid-logistique-456",
      "process_name": "Logistique Aval",
      "process_key": "LOGISTIQUE",
      "severity": "CRITICAL",
      "coverage_score": 0.0,
      "missing_data_types": ["TRANSPORT"],
      "proposals_count": 1
    },
    {
      "process_id": "uuid-cond-789",
      "process_name": "Conditionnement",
      "process_key": "CONDITIONNEMENT",
      "severity": "MEDIUM",
      "coverage_score": 0.5,
      "missing_data_types": ["ENERGY"],
      "proposals_count": 1
    }
  ]
}
```

**🎨 UX Guidelines:**
- Display as a **sidebar widget** or **notification badge** on dashboard
- Use color-coded badges: 🔴 CRITICAL, 🟡 MEDIUM, 🟢 LOW
- Show progress bar for `coverage_score` (e.g., "50% complete")
- Primary CTA: "Compléter les données" → opens Process Detail modal

---

### 5.2 Get Process Gap Detail (Smart Proposal View)
**Endpoint:** `GET /api/gaps/{process_id}`
**Description:** Returns full context analysis + pre-calculated proposals for ONE process.

**Response: `GapDetail`**

```typescript
interface GapDetail {
  process_id: string;
  process_name: string;
  severity: "CRITICAL" | "MEDIUM" | "LOW";
  coverage_score: number;
  missing_data_types: string[];
  
  // CONTEXT: What the AI discovered about the company
  inferred_context: {
    production_t: number | null;      // Estimated annual production (tonnes)
    surface_m2: number | null;        // Estimated process surface (m²)
    location: string;                 // Geographic context
    data_sources: string[];           // How values were inferred
    existing_resources: string[];     // Already mapped resources
  };
  
  // PROPOSALS: Pre-calculated estimates ready for validation
  smart_proposal: {
    context_summary: string;          // Human-readable context (markdown)
    proposals: EnergyProposal[];      // List of estimates
    confirmation_text: string;        // The question to show user (markdown)
    response_options: ResponseOption[];
  };
}

interface EnergyProposal {
  id: string;                         // Unique ID for this proposal
  resource: string;                   // "Électricité", "Gaz naturel", etc.
  quantity: number;                   // Estimated value
  unit: string;                       // "kWh/an", "m³/an", "L/an"
  uncertainty: string;                // "±30%"
  source: string;                     // "ADEME - Guide Maraîchage 2023"
  calculation: string;                // "125 m² × 110 kWh/m²/an"
}

interface ResponseOption {
  type: "confirm" | "adjust" | "upload" | "not_applicable";
  label: string;                      // Button text
  action: string;                     // Action to trigger
}
```

```json
// Response Example
{
  "process_id": "uuid-forcage-123",
  "process_name": "Forçage Hydroponique",
  "severity": "CRITICAL",
  "coverage_score": 0.0,
  "missing_data_types": ["ENERGY", "WATER"],
  
  "inferred_context": {
    "production_t": 80,
    "surface_m2": 125,
    "location": "Nord France",
    "data_sources": [
      "Production: 80t (ventes détectées)",
      "Surface forçage estimée: 125m² (basé sur 80t ÷ 640kg/m²/an)"
    ],
    "existing_resources": ["Carton ondulé", "Engrais NPK", "Gazole"]
  },
  
  "smart_proposal": {
    "context_summary": "• Production annuelle: ~80 tonnes d'endives\n• Surface de forçage estimée: ~125 m²\n• Localisation: Nord France",
    
    "proposals": [
      {
        "id": "prop_elec_001",
        "resource": "Électricité",
        "quantity": 13750,
        "unit": "kWh/an",
        "uncertainty": "±32%",
        "source": "ADEME - Guide Maraîchage sous serre 2023",
        "calculation": "125 m² × 110 kWh/m²/an"
      },
      {
        "id": "prop_gas_001",
        "resource": "Gaz naturel",
        "quantity": 20000,
        "unit": "kWh/an",
        "uncertainty": "±25%",
        "source": "ADEME - Chauffage serres Nord France 2023",
        "calculation": "125 m² × 160 kWh/m²/an"
      },
      {
        "id": "prop_water_001",
        "resource": "Eau de réseau",
        "quantity": 400,
        "unit": "m³/an",
        "uncertainty": "±40%",
        "source": "Agribalyse - Légumes hydroponiques",
        "calculation": "80 t × 5 m³/t production"
      }
    ],
    
    "confirmation_text": "🔍 **Analyse effectuée pour 'Forçage Hydroponique'**\n\n📊 **Contexte détecté:**\n• Production annuelle: ~80 tonnes\n• Surface de forçage: ~125 m²\n\n💡 **Estimations basées sur les benchmarks ADEME:**\n\n❓ **Ces estimations correspondent-elles à votre situation ?**",
    
    "response_options": [
      { "type": "confirm", "label": "✓ Oui, ces estimations sont correctes", "action": "validate" },
      { "type": "adjust", "label": "✎ Non, je veux ajuster les valeurs", "action": "edit" },
      { "type": "upload", "label": "📎 J'ai des factures exactes à fournir", "action": "upload" },
      { "type": "not_applicable", "label": "✗ Ce process n'utilise pas ces ressources", "action": "skip" }
    ]
  }
}
```

**🎨 UX Guidelines:**
- Display as a **modal** or **slide-over panel**
- Show context box at top with inferred data + sources
- Display proposals as **editable cards** with:
  - Resource icon + name
  - Quantity input (pre-filled)
  - Unit selector
  - Uncertainty badge
  - Collapsible "calculation details"
- **4 action buttons** at bottom (see response_options)
- Support markdown rendering for `confirmation_text`

**💡 UI Mockup Suggestion:**

```
┌─────────────────────────────────────────────────────────────────┐
│  🔴 Forçage Hydroponique                           Coverage: 0% │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  📊 CONTEXTE DÉTECTÉ                                            │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │ • Production: ~80t/an (source: ventes détectées)           ││
│  │ • Surface forçage: ~125m² (calculé automatiquement)        ││
│  │ • Localisation: Nord France                                 ││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                 │
│  💡 PROPOSITIONS BASÉES SUR BENCHMARKS ADEME                    │
│                                                                 │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │ ⚡ Électricité                                              ││
│  │ [  13,750  ] kWh/an  ±32%                                  ││
│  │ ℹ️ Calcul: 125m² × 110 kWh/m²/an                            ││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                 │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │ 🔥 Gaz naturel                                              ││
│  │ [  20,000  ] kWh/an  ±25%                                  ││
│  │ ℹ️ Calcul: 125m² × 160 kWh/m²/an                            ││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                 │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │ 💧 Eau de réseau                                            ││
│  │ [    400   ] m³/an   ±40%                                  ││
│  │ ℹ️ Calcul: 80t × 5 m³/t production                          ││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                 │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │  [✓ Confirmer]  [✎ Ajuster]  [📎 Facture]  [✗ Non utilisé] ││
│  └─────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────┘
```

---

### 5.3 Submit Validation (Confirm or Adjust)
**Endpoint:** `POST /api/gaps/{process_id}/validate`
**Description:** User confirms, modifies, or rejects the AI proposals.

**Request: `ValidationRequest`**

```typescript
interface ValidationRequest {
  action: "confirm" | "adjust" | "skip";
  
  // Required if action === "confirm" or "adjust"
  validated_proposals?: ValidatedProposal[];
}

interface ValidatedProposal {
  proposal_id: string;              // From the proposal list
  accepted: boolean;                // User accepted this estimate?
  adjusted_quantity?: number;       // If user modified the value
  adjusted_unit?: string;           // If user changed unit
  comment?: string;                 // Optional user note
}
```

```json
// Example 1: User confirms all proposals as-is
{
  "action": "confirm",
  "validated_proposals": [
    { "proposal_id": "prop_elec_001", "accepted": true },
    { "proposal_id": "prop_gas_001", "accepted": true },
    { "proposal_id": "prop_water_001", "accepted": true }
  ]
}

// Example 2: User adjusts one value
{
  "action": "adjust",
  "validated_proposals": [
    { "proposal_id": "prop_elec_001", "accepted": true, "adjusted_quantity": 18000, "comment": "On a des pompes haute pression" },
    { "proposal_id": "prop_gas_001", "accepted": true },
    { "proposal_id": "prop_water_001", "accepted": false }
  ]
}

// Example 3: User says this process doesn't use energy
{
  "action": "skip"
}
```

**Response: `ValidationResult`**

```json
{
  "success": true,
  "message": "3 flux ajoutés au graphe avec qualité 'AI_ESTIMATE'",
  "graph_updated": true,
  "new_nodes": [
    { "id": "node_elec_new", "label": "Électricité (Forçage)", "quantity": 13750, "unit": "kWh", "data_quality": "AI_ESTIMATE" },
    { "id": "node_gas_new", "label": "Gaz naturel (Forçage)", "quantity": 20000, "unit": "kWh", "data_quality": "AI_ESTIMATE" },
    { "id": "node_water_new", "label": "Eau de réseau (Forçage)", "quantity": 400, "unit": "m³", "data_quality": "AI_ESTIMATE" }
  ],
  "new_coverage_score": 1.0,
  "carbon_impact_preview": {
    "added_co2e": 8500,
    "unit": "kgCO2e",
    "breakdown": [
      { "resource": "Électricité", "co2e": 1237 },
      { "resource": "Gaz naturel", "co2e": 4000 },
      { "resource": "Eau de réseau", "co2e": 160 }
    ]
  }
}
```

**🎨 UX Guidelines:**
- After validation, show **success toast** with impact preview
- Animate coverage score increase (e.g., 0% → 100%)
- Offer "Undo" option for 10 seconds
- Redirect to next gap if any remaining

---

### 5.4 Upload Physical Proof (Upgrade Data Quality)
**Endpoint:** `POST /api/gaps/{process_id}/upload-proof`
**Content-Type:** `multipart/form-data`
**Description:** User uploads a PDF/image to replace AI estimate with real data.

**Request:**

```
POST /api/gaps/uuid-forcage-123/upload-proof
Content-Type: multipart/form-data

file: [electricity_bill.pdf]
resource_type: "Électricité"  // Which proposal this proof relates to
```

**Response: `UploadResult`**

```json
{
  "success": true,
  "message": "Facture EDF traitée avec succès",
  "extracted_data": {
    "resource": "Électricité",
    "quantity": 14200,
    "unit": "kWh",
    "period": "2024-01-01 to 2024-12-31",
    "supplier": "EDF",
    "amount_eur": 2130.50
  },
  "data_quality_upgrade": {
    "from": "AI_ESTIMATE",
    "to": "PHYSICAL_PROOF"
  },
  "uncertainty_reduction": {
    "from": "±32%",
    "to": "±5%"
  },
  "requires_confirmation": true  // User should confirm extracted values
}
```

**🎨 UX Guidelines:**
- Drag & drop zone with file type hints (PDF, JPG, PNG)
- Show extraction progress animation
- Display extracted values in **editable preview** before final confirmation
- Highlight quality upgrade badge (🤖 → ✅)

---

### 5.5 Data Quality Indicators (Legend)

Display this legend in the UI to explain data quality levels:

| Badge | Level | Uncertainty | Meaning |
|-------|-------|-------------|---------|
| ✅ | `PHYSICAL_PROOF` | 5-10% | Verified from invoice/document |
| ✏️ | `USER_INPUT` | 15-20% | User entered manually |
| 🤖 | `AI_ESTIMATE` | 25-40% | AI-calculated from benchmarks |
| 📊 | `BENCHMARK` | 30-50% | Industry average ratio |
| ❌ | `MISSING` | 100% | No data available |

**Display Rule:** Show quality badge next to every quantity in the audit view.

---

### 5.6 Gap Widget Component (Dashboard Integration)

**Recommended Component Structure:**

```tsx
// React Component Example
interface GapWidgetProps {
  gaps: GapSummary[];
  onGapClick: (processId: string) => void;
}

function GapWidget({ gaps, onGapClick }: GapWidgetProps) {
  const criticalGaps = gaps.filter(g => g.severity === "CRITICAL");
  
  return (
    <div className="gap-widget">
      <header>
        <h3>📋 Données à compléter</h3>
        {criticalGaps.length > 0 && (
          <span className="badge critical">{criticalGaps.length} critiques</span>
        )}
      </header>
      
      <ul>
        {gaps.map(gap => (
          <li key={gap.process_id} onClick={() => onGapClick(gap.process_id)}>
            <SeverityIcon severity={gap.severity} />
            <span>{gap.process_name}</span>
            <ProgressBar value={gap.coverage_score} />
            <span>{gap.proposals_count} propositions</span>
          </li>
        ))}
      </ul>
      
      <button className="primary">Compléter tout</button>
    </div>
  );
}
```

---

### 5.7 State Machine (Frontend Logic)

```
                          ┌─────────────┐
                          │   INITIAL   │
                          └──────┬──────┘
                                 │ GET /gaps
                                 ▼
                          ┌─────────────┐
                 ┌────────│  GAP_LIST   │────────┐
                 │        └─────────────┘        │
                 │ (no gaps)            (has gaps)
                 ▼                               ▼
          ┌─────────────┐               ┌─────────────┐
          │  COMPLETE   │               │ GAP_DETAIL  │◀──┐
          └─────────────┘               └──────┬──────┘   │
                                               │          │
                          ┌────────────────────┼──────────┤
                          │                    │          │
                     [confirm]            [adjust]    [upload]
                          │                    │          │
                          ▼                    ▼          ▼
                   ┌─────────────┐     ┌─────────────┐ ┌─────────────┐
                   │  VALIDATE   │     │   EDITING   │ │  UPLOADING  │
                   └──────┬──────┘     └──────┬──────┘ └──────┬──────┘
                          │                   │               │
                          └───────────────────┴───────────────┘
                                              │
                                              ▼
                                       ┌─────────────┐
                                       │   SUCCESS   │───▶ next gap or COMPLETE
                                       └─────────────┘
```
