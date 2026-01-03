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
