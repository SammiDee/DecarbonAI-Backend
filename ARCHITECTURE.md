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
│   │   └── auditor.py      # Report generation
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

### E. Agent Analyste (The "Chat with Data" Brain) - *NOUVEAU*
* **Rôle :** Assistant conversationnel ESG pour l'utilisateur final.
* **Responsabilité :**
    * Interpréter les questions en langage naturel (ex: "Pourquoi mon Scope 3 augmente ?").
    * **Strict Read-Only :** Lit le JSON produit par l'Auditor mais n'a *jamais* le droit d'écrire ou de modifier le Graphe.
    * **Context Injection :** Reçoit la vue actuelle de l'utilisateur (le JSON affiché) pour donner des réponses contextuelles.
* **Entrées :** Prompt utilisateur + Contexte de données (JSON).
* **Sorties :** Réponse textuelle explicative + Suggestion d'actions (Liens vers graphiques).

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
---

## 11. Process Configuration Scalability (Note)

**Important :** 
Pour le POC "Endives", la liste des processus standards (`CULTURE`, `FORCAGE`, `CONDITIONNEMENT`, etc.) est hardcodée dans `src/agents/modeler.py` (`PROCESSES_CONFIG`).

**Vision Long-Terme / Extension :**
Lors de l'industrialisation ou de l'extension à d'autres domaines :
1.  **Dynamic Config :** Cette configuration devra être externalisée (YAML par client ou Table Database).
2.  **AI Generation :** Les processus pourront être pré-générés par le LLM à partir du secteur d'activité de l'entreprise (ex: "BTP" -> "Chantier A", "Bureau d'études", etc.) avant d'être validés par l'expert.