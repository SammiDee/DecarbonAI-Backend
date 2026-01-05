# ARCHITECTURE.md - DecarbonAI POC (Bouttemy Endive)

> **MANDATE:** Construire un système de comptabilité carbone auditable basé sur un Knowledge Graph.
> **STRICT RULE:** Aucun résultat carbone sans traçabilité complète (Source -> Flux -> Facteur -> Carbone).

## 1. Vision & Règles d'Or (Constitution)

**Objectif :** Construire un "Cerveau Carbone Expert" auditable.
**Mantra :** "Pas de chiffre magique." Tout résultat carbone est une vue d'un graphe de preuves.

1.  **Graph First :** Aucun agent ne communique un chiffre directement. Ils écrivent dans le Graph ; l'UI lit le Graph.
2.  **No Orphan Calculation :** Tout calcul doit avoir un lien de parenté (Edge) vers sa source (Facture/Saisie) et sa règle (Facteur d'émission utilisé).
3.  **Auditabilité par Design :** L'état du système est append-only (on n'écrase pas, on versionne).
4.  **Data Defensive Programming :** Ne jamais faire confiance à la complétude des données externes (ADEME). Toujours prévoir des fallbacks explicites.

---

## 2. Stack Technique (Hybrid GCP + Python)
**Infrastructure & AI (Google Cloud):**
* **Cloud Platform:** GCP (Google Cloud Platform).
* **LLM Backbone:** Vertex AI (Gemini 1.5 Pro pour le raisonnement complexe, Gemini 1.5 Flash pour la rapidité).
* **OCR / Ingestion:** Google Cloud Document AI (Processor: Invoice Parser & Custom Extractor).
* **File Storage:** Google Cloud Storage (GCS) pour les preuves (PDFs).

**Core Backend:**
* **Language:** Python 3.10+
* **Web Framework:** FastAPI (Async strict).
* **Orchestration:** LangGraph (Stateful Multi-Agent).
* **Graph Engine:** NetworkX (In-memory graph object).
* **Validation:** Pydantic V2 (Strict typing).
* **Testing:** Pytest.

---

## 3. Organisation du Code (Directory Structure)
L'IA doit respecter scrupuleusement cette arborescence :

```text
/
├── data/                   # Local temp storage (avant upload GCS)
├── src/
│   ├── api/                # FastAPI routes (upload, trigger, status)
│   ├── core/
│   │   ├── config.py       # Env vars (GCP_PROJECT_ID, etc.)
│   │   ├── graph.py        # NetworkX wrapper & Traversal logic
│   │   ├── gcp.py          # VertexAI & GCS Clients wrappers
│   │   └── state.py        # LangGraph State Definitions
│   ├── domain/             # Pydantic Models (The "Glossary in Code")
│   │   ├── models.py       # ActivityData, Flow, CarbonResult
│   │   └── graph_schema.py # Node types & Edge types definitions
│   ├── agents/             # The Workers
│   │   ├── ingestion.py    # Document AI Handler
│   │   ├── modeler.py      # Flux builder
│   │   ├── mapper.py       # Emission Factor mapping logic
│   │   ├── auditor.py      # Report generation
│   │   ├── gap_detector.py # Knowledge Gap Detection (NEW)
│   │   └── enrichment.py   # AI Enrichment & Smart Questions (NEW)
│   └── utils/              # Shared logic (units, loggers)
├── scripts/                # Utility scripts (Data profiling, migrations)
├── tests/                  # Unit & Integration tests
├── ARCHITECTURE.md         # This file
└── requirements.txt
```

---

## 4. Glossaire du Domaine (Ubiquitous Language)

| Terme | Définition |
| --- | --- |
| **Activity Data Object (Base)** | Objet brut ingéré, tracé (Source File URI). |
| **LedgerTransaction (CSV)** | Ligne comptable (Date, Montant, Libellé) issue du Grand Livre. |
| **EnergyBill (PDF)** | Facture énergétique (kWh, Période, Type) issue de l'OCR. |
| **AgriculturalSurface (PDF)** | Donnée parcellaire (Ha, Culture) issue de la PAC. |
| **SalesFlow (CSV)** | Flux de vente (Tonnes, Destination) pour le transport aval. |
| **Flow (Flux)** | Réalité physique validée dans le Graphe. Connecte un *Process* à un autre. *Ex: "3000 kWh d'électricité".* |
| **Emission Factor (FE)** | Donnée externe (ADEME) convertissant un Flux en Impact. Doit être versionnée (UUID). |
| **Carbon Node** | Nœud résultant portant la valeur **kgCO2e** (Equivalent CO2), relié à un Flux et un FE. |
| **Audit Trace** | L'historique immuable : "Qui a transformé Candidate A en Flux B avec le FE C ?" |
| **Knowledge Gap** | Process ou Ressource sans données de flux suffisantes (orphelin dans le graphe). |
| **Data Quality** | Niveau de fiabilité d'un flux : `PHYSICAL_PROOF` > `USER_INPUT` > `AI_ESTIMATE` > `BENCHMARK`. |
| **Smart Question** | Question générée par l'IA pour combler un gap, progressive et contextualisée. |
| **AI Enrichment** | Estimation IA basée sur benchmarks sectoriels, avec incertitude explicite. |

---

## 5. Data Flow & State Management (LangGraph)

Le système est un graphe d'états. L'objet `AgentState` est passé entre tous les agents.

**Structure de l'État (`AgentState`) :**
1.  `gcs_file_uris`: List[str] (Liens vers les fichiers preuves sur GCS)
2.  `ledger_transactions`: List[LedgerTransaction]
3.  `energy_bills`: List[EnergyBill]
4.  `surfaces`: List[AgriculturalSurface]
5.  `sales`: List[SalesFlow]
6.  `graph_snapshot`: NetworkX.Graph (L'état actuel du monde)
7.  `processing_errors`: List[ErrorLog]
8.  `audit_trail`: List[AuditEvent]

**Workflow Standard & Consommation :**
1.  **Core Pipeline :** `Start` -> `IngestionAgent` -> `FluxBuilderAgent` -> `EmissionMapperAgent` -> `AuditorAgent`.
2.  **Visualization Sync :** L'`AuditorAgent` génère un "Read Model" (JSON optimisé) stocké pour l'UI (Dashboard & Sankey).
3.  **Interaction Loop (Chat) :** `User Query` -> `API Gateway` -> `AnalystAgent (Read-Only)` -> `Response`.
4.  **Gap Resolution Loop (NEW V1.2) :** `GapDetector` -> `SmartQuestions` -> `UserResponse` -> `AIEnrichment` -> `UserValidation` -> `GraphUpdate`.

---

## 6. Architecture des Agents (Comportements)

Les agents ne sont pas de simples fonctions, ce sont des entités avec des responsabilités strictes.

### A. Agent Ingestion (Smart Pipeline)

L'entrée du système. Doit être capable de digérer le chaos des fichiers clients pour sortir des diamants structurés.

* **Rôle :** Nettoyer, Identifier, Mapper et Normaliser.
* **Workflow Standard (Pipeline) :**

    1.  **Sanitization (Pandas) :**
        * **Detect Header Row :** Trouve la ligne réelle des headers (celle qui a le plus de chaînes de caractères non vides), ignore les lignes de métadonnées au-dessus.
        * **Drop Noise :** Supprime les colonnes 100% vides et les lignes 100% vides.
        * **Footer Removal :** Détecte et supprime les lignes de "Totaux" ou "Page X/Y" en fin de fichier.

    2.  **Routing & Classification :**
        * Analyse la structure des données nettoyées.
        * *Decision Tree :*
            * Si PDF -> **Document AI**.
            * Si Tabulaire (CSV/XLS) -> **LLM Schema Matcher**.

    3.  **LLM Schema Matcher (The Brain) :**
        * **Input :** Headers + 5 premières lignes (en JSON).
        * **Prompt (Vertex AI Flash) :** "Analyse ces échantillons. Identifie quelle colonne correspond au 'Montant', à la 'Date', au 'Libellé'. Si c'est un fichier de stock, trouve 'Quantité' et 'Produit'."
        * **Output :** Un dictionnaire de mapping `{ "target_field": "source_column_name" }` et un `detected_type` ("Ledger", "Sales", "Unknown").

    4.  **Extraction & Validation :**
        * Applique le mapping identifié par le LLM sur tout le DataFrame Pandas.
        * Convertit les types (String -> Float, String -> Date ISO).
        * **Validation Pydantic :** Instancie les objets (`LedgerTransaction`, etc.). Les lignes en erreur sont rejetées dans un rapport d'anomalies, le reste passe.

* **Sortie :** Listes typées dans `AgentState` (`ledger_transactions`, `energy_bills`, etc.).

### B. Agent Modeler (The Carbon Scope Mapper & Investigator)
* **Rôle :** Traduire le langage "Comptable/Fournisseur" en langage "Physique/Carbone" en appliquant la méthodologie Bilan Carbone®.
* **Stratégie : "The Investigation Pipeline"**
    1.  **Reconciliation Check (Document First) :**
        * Tente de lier chaque `LedgerTransaction` à une preuve physique (`EnergyBill`, `SalesFlow`).
        * *Match :* Crée un Flux Physique avec haute précision (Source: Facture).
        * *No Match :* Crée un Flux Estimé (Source: Montant €) et le flaggue `data_quality="MONETARY_ESTIMATE"`.
    2.  **LLM Classification (Expert Judgement) :**
        * Analyse le contexte (Tiers, Libellé, Compte) via Vertex AI.
        * Détermine le **Poste d'Émission Bilan Carbone®** (ex: "Poste 9 - Achats de biens").
        * Détermine le **Type de Ressource** (ex: "Carton Ondulé").
    3.  **Graph Wiring :**
        * Crée le nœud `ResourceNode`.
        * Le connecte au `ProcessNode` adéquat (ex: "Conditionnement").

### C. Agent Emission Resolver (The Strategist) - *CRITICAL COMPONENT*
* **Pré-requis Absolu :** Cet agent dépend de la validation des données par `scripts/ademe_profiler.py`.
* **Rôle :** Sélectionne le Facteur d'Émission (FE) le plus **scientifiquement probable**, et non pas juste le plus proche sémantiquement.
* **Algorithme de Résolution (Pipeline Strict) :**
    1.  **Hard Filters (Exclusion Impérative) :**
        * **Incompatibilité Géographique :** Éliminer les FE dont la localisation contredit le graphe (ex: exclure "CN" (Chine) si le contexte est "FR", sauf si import explicite).
        * **Incompatibilité Dimensionnelle :** Rejet immédiat si l'unité du FE (ex: `kgCO2e/€`) est mathématiquement incompatible avec l'unité du Flux (ex: `kWh`).
    2.  **Scope Check (Cycle de Vie) :**
        * Vérifier si le FE inclut bien "Amont + Combustion" (Total cycle de vie).
        * Si l'information est manquante (champ vide), flagger une incertitude explicite : `warning="INCOMPLETE_SCOPE"`.
    3. **Semantic Ranking & Contextual Re-ranking (Dynamic):**
        *   **Vector Search:** Score de base (Cosine Similarity).
        *   **Dynamic Geo-Boost:** Privilégier les FE correspondant au pays de l'entité audité (ex: Si user.country="FR", boost "France" / penalty "Chine").
        *   **Dynamic Time-Boost:** Privilégier l'année du FE la plus proche de l'année auditée (sans dépasser dans le futur).
            * *Règle :* `abs(fe.year - audit.year)` doit être minimisé.
        *   **Boost Métier :** Priorité aux bases spécialisées (ex: "Agribalyse" pour intrants agricoles).
    4.  **Gestion des Trous (Sparsity) :**
        * Si la colonne `Incertitude` du FE est vide : **Ne jamais inventer.**
        * Action : Injecter l'"Incertitude par défaut" définie dans `config.py` (ex: 30% pour intrants génériques) et marquer le nœud comme `System_Estimate`.
* **Sortie :** Un lien `MAPPED_TO` avec attributs : `source_db_version`, `matching_logic` (ex: "Exact UUID" ou "Fuzzy Name"), et `confidence_score`.

### D. Agent Auditor (The Quality Gatekeeper)
* **Rôle :** Nettoyage final, validation méthodologique ET structuration pour visualisation.
* **Nouvelles Responsabilités UI :**
    * **Sankey Tagging :** Assigner une catégorie de flux explicite (`Source`, `Site`, `Émission`) à chaque nœud pour permettre la construction automatique du diagramme de flux.
    * **Drill-Down Prep :** Vérifier la hiérarchie des données (Scope > Catégorie > Sous-catégorie) pour garantir que les graphiques interactifs ne cassent pas.
* **Sortie :**
    1.  Rapport d'anomalies (Interne).
    2.  Fichiers JSON statiques pour le Frontend ("Read Model").

### E. Agent Analyste (The "Chat with Data" Brain)
* **Rôle :** Assistant conversationnel ESG pour l'utilisateur final.
* **Responsabilité :**
    * Interpréter les questions en langage naturel (ex: "Pourquoi mon Scope 3 augmente ?").
    * **Strict Read-Only :** Lit le JSON produit par l'Auditor mais n'a *jamais* le droit d'écrire ou de modifier le Graphe.
    * **Context Injection :** Reçoit la vue actuelle de l'utilisateur (le JSON affiché) pour donner des réponses contextuelles.
* **Entrées :** Prompt utilisateur + Contexte de données (JSON).
* **Sorties :** Réponse textuelle explicative + Suggestion d'actions (Liens vers graphiques).

### F. Agent Gap Detector (The Proactive Brain) - *NOUVEAU V1.2*
* **Rôle :** Scanner le Knowledge Graph pour identifier les "trous" de données et orchestrer leur résolution.
* **Principe Clé :** Le cerveau doit faire **95% du travail** ; l'utilisateur ne répond qu'à des questions simples.
* **Workflow :**

    1.  **Graph Scanning :**
        * Parcourt tous les `ProcessNode` et calcule leur "coverage score" (% de flux attendus présents).
        * Identifie les processus **orphelins** (0 flux entrant, ex: "Forçage Hydroponique").
        * Priorise par **impact estimé** (les process énergivores d'abord).

    2.  **Gap Classification :**
        * Pour chaque gap, détermine le **type de données manquantes** :
            * `ENERGY` : Électricité, Gaz, Fioul
            * `MATERIALS` : Intrants, Emballages
            * `TRANSPORT` : Fret amont/aval
            * `SERVICES` : Prestations externes

    3.  **Smart Question Generation :**
        * Génère des questions **progressives** (du simple au précis) :
            * **Niveau 1 (Oui/Non):** "Le process de Forçage utilise-t-il une source d'énergie ?"
            * **Niveau 2 (Choix):** "Laquelle ? [Électricité / Gaz / Autre]"
            * **Niveau 3 (Quantité):** "Avez-vous une estimation ? [avec aide contextuelle]"
        * Fournit des **indices sectoriels** (ex: "Pour 500m² de forçage, typiquement 40-60 MWh/an").

* **Sortie :** Liste de `GapReport` avec questions priorisées.

### G. Agent Enrichment (The AI Researcher) - *NOUVEAU V1.2*
* **Rôle :** Proposer des estimations intelligentes basées sur les réponses utilisateur et les benchmarks sectoriels.
* **Responsabilité :**
    * **Research Mode :** Quand l'utilisateur fournit un indice (nom de machine, fournisseur), rechercher :
        * Consommations typiques du secteur (ADEME, Agribalyse)
        * Spécifications fabricant si disponibles
        * Ratios de benchmarking
    * **Proposal Generation :** Générer une proposition avec :
        * Valeur estimée
        * Intervalle d'incertitude (±X%)
        * Source de l'estimation
        * Score de confiance
    * **Auditability :** Toute estimation est flaggée `AI_ESTIMATE` et peut être upgradée vers `PHYSICAL_PROOF` si l'utilisateur uploade une facture.

* **Workflow Proposal :**
```
User: "On utilise des pompes de circulation et du chauffage au gaz"
     ↓
┌─────────────────────────────────────────────────────────────────┐
│ AI ENRICHMENT                                                    │
├─────────────────────────────────────────────────────────────────┤
│ 1. Context: Forçage Hydroponique, Endives, ~500m²               │
│ 2. Lookup: "Forçage endives: 80-120 kWh/m²/cycle, 4-5 cycles"   │
│ 3. Estimate:                                                     │
│    - Électricité (pompes): 25,000 kWh/an ± 30%                  │
│    - Gaz (chauffage): 75,000 kWh/an ± 25%                       │
│ 4. Proposal: "Je propose d'ajouter ces flux estimés."           │
└─────────────────────────────────────────────────────────────────┘
     ↓
User: [✓ Confirmer] / [✎ Modifier] / [✗ Rejeter]
```

* **Entrées :** Réponses utilisateur + Contexte du gap + Knowledge Base sectorielle.
* **Sorties :** `EnrichmentProposal` (valeurs, incertitudes, sources).

---

## 7. Graph Schema (Knowledge Graph)

Le graphe n'accepte que des types stricts (Polymorphisme Pydantic).

### Node Types

Toute classe hérite de `BaseNode` (id, label, metadata).

* `ProcessNode`: Une étape physique (ex: "Forçage", "Transport Amont").
* `ResourceNode`: Un objet physique (ex: "Électricité", "Endive", "Carton").
* `EmissionFactorNode`: Une référence externe (ADEME UUID).

### Edge Types (Relationships)

Toute relation hérite de `BaseEdge` (source, target, properties).

* `FLOWS_TO`: Flux physique (ex: Resource -> Process). Propriétés obligatoires: `quantity`, `unit`.
* `EMITS`: Impact carbone (ex: Process -> CO2e).
* `MAPPED_TO`: Lien de calcul (ex: Resource -> EmissionFactorNode).

---

## 8. Règles de Développement (Guidelines)

### A. Gestion des Unités

* **INTERDIT :** String matching hasardeux ou calculs manuels.
* **OBLIGATOIRE :** Utiliser une bibliothèque de normalisation dès l'ingestion. Tout flux doit avoir une unité normalisée (kWh, kg, t.km).

### B. Auditabilité

* Ne jamais modifier une valeur "in-place" sans log.
* Si l'agent `Mapper` choisit un Facteur d'Émission, il doit attacher un score de confiance et la règle utilisée (`matching_rule`).

### C. Seuils de Sécurité & Normalisation (Scientific Guardrails)

* **Unit Normalization Groups :** Avant toute comparaison, les unités doivent être normalisées dans ces groupes stricts. Interdiction de mapper entre groupes différents.
    * *Mass Group:* `['kg', 't', 'tonne', 'g']`
    * *Energy Group:* `['kwh', 'mwh', 'gje']`
    * *Unit Group:* `['u', 'unit', 'pce', 'piece']`
    * *Currency Group:* `['eur', 'k€']` (Uniquement pour les FE monétaires)
* **Similarity Cutoff (RAG) :**
    * Score Cosinus < **0.75** : **REJET AUTOMATIQUE**. Le mapping est considéré comme non-fiable.
    * Action : Laisser le nœud orphelin (unmapped) pour arbitrage humain plutôt que de créer un faux positif.

---

## 9. API Contract & Interaction Patterns (Headless)
Le backend est agnostique de l'UI, mais doit exposer ces points d'entrée précis via FastAPI :

### A. Ingestion Loop
* `POST /upload`: Accepte PDF/Images -> Retourne un JobID.
* `GET /candidates/{job_id}`: Retourne les `ActivityDataCandidates` pour validation humaine éventuelle.

### B. Graph Interaction (The "Vibe")
* `GET /graph/visualize`: Retourne le graphe au format JSON compatible avec une lib de visu (ex: Cytoscape/React-Flow). Doit contenir Nodes + Edges.
* `PATCH /graph/node/{id}`: Permet à l'humain de corriger une valeur ou une connexion (Human-in-the-loop). **Déclenche un recalcul immédiat.**

### C. Reporting
* `GET /report/audit-pack`: Télécharge le CSV de traçabilité.
* `GET /report/abc-23`: Retourne le JSON agrégé par postes Bilan Carbone.

### D. Visualization & Chat Layer (BFF - Backend for Frontend)
Ces endpoints servent des données pré-calculées (JSON) pour éviter de requêter le Graphe complexe en temps réel.

* `GET /api/viz/sankey`: Retourne l'objet `{ nodes: [], links: [] }` formaté pour le diagramme de flux.
* `GET /api/viz/scopes`: Retourne l'arbre des émissions (Nested JSON) pour les graphiques "drill-down".
* `GET /api/viz/recommendations`: Retourne les cartes d'actions (ROI simple V1).
* `POST /api/chat/ask`:
    * Input: `{ "question": "...", "context_view": "dashboard_main" }`
    * Process: Invoke Agent Analyste avec le Read Model.
    * Output: `{ "answer": "...", "data_refs": [...] }`

### E. Interactive Gap Resolution (NEW V1.2)
Ces endpoints permettent au cerveau de détecter les trous et d'interagir avec l'utilisateur pour les combler.

* `GET /api/gaps`:
    * Retourne la liste des process avec données manquantes, triés par priorité.
    * Output: `{ gaps: [{ process_id, process_name, severity, coverage_score, missing_types }] }`

* `GET /api/gaps/{process_id}/questions`:
    * Génère les questions intelligentes pour combler ce gap.
    * Output: `{ questions: [{ id, level, text, type, options?, hint? }] }`

* `POST /api/gaps/{process_id}/answer`:
    * Enregistre la réponse utilisateur à une question.
    * Input: `{ question_id: "q1", answer: "electricity" | true | 25000 }`
    * Output: `{ next_question: {...} | null, can_propose: boolean }`

* `POST /api/gaps/{process_id}/propose`:
    * L'IA génère une proposition basée sur les réponses collectées.
    * Output: `{ proposals: [{ resource, quantity, unit, factor, co2_estimate, uncertainty, source }] }`

* `POST /api/gaps/{process_id}/validate`:
    * L'utilisateur confirme/modifie/rejette une proposition.
    * Input: `{ proposal_id, action: "confirm" | "modify" | "reject", modified_value? }`
    * Output: `{ success, graph_updated, new_node_id? }`

* `POST /api/gaps/{process_id}/upload-proof`:
    * Upload d'un document preuve pour améliorer la qualité de données.
    * Input: `multipart/form-data (PDF/Image)`
    * Output: `{ success, extracted_data, data_quality: "PHYSICAL_PROOF" }`

---

## 10. Interactive Gap Resolution System (NEW V1.2)

### A. Vue d'Ensemble

Le système détecte proactivement les "trous" dans le Knowledge Graph et guide l'utilisateur pour les combler avec un minimum d'effort.

```
┌─────────────────────────────────────────────────────────────────────┐
│                    BOUCLE INTERACTIVE                                │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐             │
│  │   DETECT    │───▶│    ASK      │───▶│   ENRICH    │             │
│  │   (Gaps)    │    │  (Smart Q)  │    │  (AI + Web) │             │
│  └─────────────┘    └─────────────┘    └─────────────┘             │
│        ▲                                      │                      │
│        │            ┌─────────────┐           │                      │
│        └────────────│   UPDATE    │◀──────────┘                      │
│                     │   (Graph)   │                                  │
│                     └─────────────┘                                  │
│                           ▲                                          │
│                     ┌─────────────┐                                  │
│                     │   VALIDATE  │  ← USER (Confirm / Modify)      │
│                     │   (Human)   │                                  │
│                     └─────────────┘                                  │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

### B. Data Quality Levels

Chaque flux dans le graphe porte un niveau de qualité qui affecte l'incertitude du calcul carbone :

| Niveau | Icône | Incertitude | Source | Upgradable |
|--------|-------|-------------|--------|------------|
| `PHYSICAL_PROOF` | ✅ | 5-10% | Facture/BL uploadé | Non (max) |
| `USER_INPUT` | ✏️ | 15-20% | Saisie utilisateur validée | Oui → PHYSICAL_PROOF |
| `AI_ESTIMATE` | 🤖 | 25-40% | Estimation IA (benchmark) | Oui → USER_INPUT |
| `BENCHMARK` | 📊 | 30-50% | Ratio sectoriel ADEME | Oui → AI_ESTIMATE |
| `MISSING` | ❌ | 100% | Pas de donnée | Oui → BENCHMARK |

### C. Smart Questions Philosophy: "AI Does 95% of the Work"

**Principe Clé :** L'utilisateur ne doit jamais répondre à une question ouverte. L'IA propose, l'utilisateur valide.

#### Avant de poser une question, l'IA DOIT :

1. **Analyser le contexte du graphe :**
   - Surfaces déclarées (ex: 500m² de forçage)
   - Autres ressources déjà mappées
   - Localisation géographique (mix électrique)

2. **Rechercher des benchmarks sectoriels :**
   - ADEME guides sectoriels
   - Agribalyse ratios agricoles
   - Données historiques similaires

3. **Calculer une estimation pré-remplie :**
   - Valeur centrale + intervalle d'incertitude
   - Source explicite de l'estimation

#### Question Flow Amélioré :

```
❌ MAUVAIS (Question vague):
   "Le process 'Forçage Hydroponique' utilise-t-il une source d'énergie ?"
   
✅ BON (Proposition contextualisée):
   "🔍 Analyse effectuée pour 'Forçage Hydroponique':
   
   📊 Contexte détecté:
   • Surface estimée: ~500m² (basé sur production 80t endives)
   • Méthode: Hydroponique (pompes + chauffage)
   
   💡 Benchmark ADEME Agriculture:
   • Électricité pompes: 80-120 kWh/m²/cycle × 4 cycles = 160-480 kWh/m²/an
   • Chauffage gaz: 150-200 kWh/m²/an (hiver Nord France)
   
   📋 Proposition:
   ┌─────────────────────────────────────────────────────┐
   │ Électricité (pompes circulation): 40 000 kWh/an    │
   │ Gaz naturel (chauffage):          75 000 kWh/an    │
   │ Incertitude: ±30%                                  │
   │ Source: Benchmark ADEME Maraîchage 2023            │
   └─────────────────────────────────────────────────────┘
   
   [✓ Confirmer] [✎ Ajuster les valeurs] [📎 J'ai une facture]"
```

#### Context Gathering Pipeline :

```python
# Avant de générer une question, l'agent exécute:
context = {
    # 1. Données du graphe
    "surfaces": graph.get_related_surfaces(process_id),
    "production_volume": graph.get_sales_volume(),  # ex: 80t endives
    "existing_energy": graph.get_energy_flows(process_id),
    "location": graph.get_site_location(),  # Nord France
    
    # 2. Benchmarks sectoriels (lookup ADEME/Agribalyse)
    "sector_benchmarks": lookup_benchmarks(
        sector="AGRICULTURE_LEGUMES",
        process_type="FORCAGE_HYDRO",
        metric="energy_per_m2"
    ),
    
    # 3. Inférences possibles
    "inferred_surface": production_volume / yield_per_m2,  # 80t / 160kg/m² = 500m²
    "inferred_consumption": inferred_surface * benchmark_kwh_per_m2,
}
```

#### Smart Question Templates (Contextualisées) :

```yaml
# Template ENERGY avec contexte obligatoire
energy_proposal:
  context_required:
    - inferred_surface_m2
    - benchmark_range_kwh
    - location_context
    
  text_template: |
    🔍 **Analyse: {process_name}**
    
    📊 Ce que nous avons détecté:
    {context_summary}
    
    💡 Estimation basée sur {benchmark_source}:
    {proposals_table}
    
    ❓ Ces valeurs correspondent-elles à votre réalité ?
    
  response_options:
    - type: "confirm"
      label: "✓ Oui, ces estimations sont correctes"
    - type: "adjust"
      label: "✎ Non, je veux ajuster"
      follow_up: "quantity_input"
    - type: "upload"
      label: "📎 J'ai une facture exacte"
      follow_up: "file_upload"
    - type: "reject"
      label: "✗ Ce process n'utilise pas d'énergie"
```

### D. UI Components Requis (Frontend)

1. **Gap Dashboard Widget**
   - Liste des process avec indicateur de couverture (progress bar)
   - Badge de sévérité (CRITICAL / MEDIUM / LOW)
   - Call-to-action "Compléter les données"

2. **Question Flow Interface**
   - Interface chat-like pour les Q&A
   - Questions progressives avec contexte
   - Aide inline (benchmarks, exemples)

3. **Proposal Cards**
   - Affichage des propositions IA
   - Boutons Confirmer / Modifier / Rejeter
   - Détail de la source et de l'incertitude

4. **Document Upload Zone**
   - Drag & drop pour preuves
   - Preview et extraction automatique
   - Mise à jour du niveau de qualité

### E. Graph Schema Extensions

Nouveaux champs sur `ResourceNode` et `FlowEdge` :

```python
class FlowEdge(BaseEdge):
    # ... existing fields ...
    
    # NEW: Data Quality Tracking
    data_quality: Literal["PHYSICAL_PROOF", "USER_INPUT", "AI_ESTIMATE", "BENCHMARK", "MISSING"]
    uncertainty: float  # 0.0 to 1.0
    source_reference: str  # URI to proof document or "user_input_{timestamp}" or "ai_estimate_{model}"
    
    # NEW: Audit Trail for Human Decisions
    validated_by: Optional[str]  # user_id
    validated_at: Optional[datetime]
    original_ai_proposal: Optional[Dict]  # For audit: what did the AI suggest?
```

---

## 11. Process Configuration Scalability (Note)

**Important :** 
Pour le POC "Endives", la liste des processus standards (`CULTURE`, `FORCAGE`, `CONDITIONNEMENT`, etc.) est hardcodée dans `src/agents/modeler.py` (`PROCESSES_CONFIG`).

**Vision Long-Terme / Extension :**
Lors de l'industrialisation ou de l'extension à d'autres domaines :
1.  **Dynamic Config :** Cette configuration devra être externalisée (YAML par client ou Table Database).
2.  **AI Generation :** Les processus pourront être pré-générés par le LLM à partir du secteur d'activité de l'entreprise (ex: "BTP" -> "Chantier A", "Bureau d'études", etc.) avant d'être validés par l'expert.

---

## 12. Roadmap & Points d'Amélioration

### A. Améliorations Court-Terme (V1.1)

#### 1. AI Keyword Generator pour Facteurs d'Émission
**Problème actuel :** Certains items (Film plastique, Palettes, Semences) ne trouvent pas de correspondance dans la base ADEME car les libellés comptables ne matchent pas sémantiquement.

**Solution proposée :**
* **Fallback AI Keywords :** Quand le mapper sémantique échoue (score < 0.70), invoquer un LLM pour générer une liste de mots-clés alternatifs basés sur :
  - Le libellé comptable original
  - Le nom du fournisseur (contexte métier)
  - La catégorie de compte (6xx = achats, etc.)
* **Prompt exemple :**
  ```
  "Film étirable palette" chez "RAJA SA" (compte 60611 Emballages)
  → Génère 5 mots-clés ADEME potentiels: ["polyéthylène", "film plastique", "emballage plastique", "PEBD", "stretch"]
  ```
* **Multi-pass Search :** Relancer la recherche sémantique avec chaque mot-clé jusqu'à trouver un match > 0.70.

#### 2. Conversion d'Unités Avancée
* **NPK Dynamique :** Extraire automatiquement le ratio N-P-K du libellé (ex: "15-15-15" → 15% N).
* **Support des unités composées :** `t.km`, `passager.km`, `m².an`.

### B. Améliorations Moyen-Terme (V2.0)

#### 1. Base de Facteurs d'Émission Enrichie (DecarbonAI FE Database)
**Constat :** La Base Carbone ADEME présente des lacunes :
* Facteurs manquants pour certains intrants agricoles spécifiques
* Granularité insuffisante (ex: pas de distinction "Carton recyclé" vs "Carton vierge")
* Unités parfois incohérentes ou complexes (`kgCO2e/tonne de N` vs `kgCO2e/kg d'engrais`)

**Solution V2 :**
1. **Hybrid Knowledge Base :**
   - ADEME Base Carbone (base)
   - Agribalyse (compléments agricoles)
   - Ecoinvent (industrie, si licence)
   - **DecarbonAI Custom Factors** : Facteurs calculés/validés par nos experts

2. **Factor Curation Pipeline :**
   - Détection automatique des "trous" (ressources non-mappées)
   - Proposition de facteurs par l'IA (avec sources bibliographiques)
   - Validation humaine obligatoire avant ajout à la base

3. **Factor Quality Score :**
   - `A` : Source officielle (ADEME, GHG Protocol)
   - `B` : Source scientifique validée (Papers, LCA databases)
   - `C` : Estimation IA (avec incertitude élevée, flaggé pour audit)

#### 2. Feedback Loop & Learning
* **User Corrections :** Quand un utilisateur corrige un mapping, stocker la correction pour améliorer les futures prédictions.
* **Sector-Specific Fine-tuning :** Créer des embeddings spécialisés par secteur (Agriculture, BTP, Services).

### C. Améliorations Long-Terme (V3.0)

#### 1. Real-Time Emission Tracking
* Connexion directe aux systèmes comptables (API Sage, Cegid, etc.)
* Calcul carbone automatique à chaque nouvelle écriture

#### 2. Predictive Carbon Budgeting
* Projection des émissions futures basée sur l'historique
* Alertes proactives si dépassement du budget carbone

#### 3. Supply Chain Integration
* Collecte automatisée des données Scope 3 fournisseurs
* Scoring carbone des fournisseurs pour aide à la décision achats

---

## 14. Known Limitations (POC)

| Limitation | Impact | Workaround Actuel | Résolution V1.2 |
|------------|--------|-------------------|-----------------|
| **Facteurs ADEME incomplets** | ~15% de ressources non-mappées | Estimation monétaire (k€) en fallback | AI Keyword Generator |
| **Unités complexes** | Erreurs de calcul possibles | Conversions hardcodées dans Auditor | Unit Conversion Engine |
| **Matching fournisseur** | Dépend de la qualité des libellés | Fuzzy matching bidirectionnel | ✅ Implémenté |
| **Mono-site** | Pas de multi-établissement | Tous les flux → "Main Site" | Multi-site V2.0 |
| **Année fixe** | Facteurs 2023 uniquement | Priority rules avec year_priority | ✅ Implémenté |
| **Process orphelins** | Données incomplètes (ex: Forçage) | Manuel | ✅ Gap Detection System V1.2 |
| **Contexte fournisseur** | Gazole routier vs non-routier | Hardcodé | ✅ Context-Aware Mapping |