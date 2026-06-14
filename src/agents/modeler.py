"""
ModelerAgent — ArchiMate-Blueprint-Driven Knowledge Graph Builder.

This module is the Phase 4 refactoring of the original ``modeler.py``.
All hardcoded agricultural rules (``PROCESSES_CONFIG`` dict and keyword-based
routing) have been **removed** and replaced by a dynamic, blueprint-driven
approach:

* The agent reads ``state["sector_blueprint"]`` (a ``SectorBlueprint`` dict).
* It validates and converts the dict into a typed ``SectorBlueprint`` Pydantic
  model so the IDE and runtime both benefit from strict typing.
* The Gemini LLM prompt is built *at runtime* from the blueprint, meaning the
  prompt changes automatically whenever you swap in a different JSON blueprint
  (e.g. ``transport.json``, ``manufacturing.json``).
* ``ProcessNode`` UUIDs are deterministically derived from the blueprint's
  ``sector_id`` + process ``id``, so re-runs produce identical graph topology.

Backward Compatibility:
    If ``sector_blueprint`` is absent from the state (legacy calls), the agent
    loads ``data/blueprints/agri_food.json`` as the default — ensuring the
    existing Bouttemy endive pipeline continues to work unchanged.

Design Principles:
    - Graph First: all writes go through ``GraphManager``; state carries only
      serialisable node-ID references.
    - No silent failures: every exception block logs *and* raises/returns a
      degraded result.
    - Bilan Carbone® v8: every LLM prompt cites the methodology version from
      the blueprint, ensuring methodological alignment.
"""
import logging
import uuid
import json
import os
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime
from pathlib import Path

import vertexai
from vertexai.generative_models import GenerativeModel, GenerationConfig
from tenacity import retry, stop_after_attempt, wait_exponential

from src.core.state import AgentState
from src.core.graph import CarbonGraph
from src.core.graph_manager import GraphManager
from src.core.progress import get_progress_manager
from src.domain.models import (
    LedgerTransaction,
    PhysicalDocument,
    AgriculturalSurface,
    SalesFlow,
    SectorBlueprint,
    BlueprintProcess,
)
from src.domain.graph_schema import ProcessNode, ResourceNode, FlowEdge, FunctionalUnitNode

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Deterministic UUID namespace (stable across restarts)
# ---------------------------------------------------------------------------
NAMESPACE_PROCESS = uuid.uuid5(uuid.NAMESPACE_DNS, "decarbonai.process")

# ---------------------------------------------------------------------------
# Scope & Category Override Rules — Safety net for critical resources.
# These override any LLM-assigned scope or category to enforce compliance.
# For example, "Gaz naturel" MUST be Scope 1, even if assigned to a Scope 2 process.
# Water MUST be Scope 3, 'Post 1 - Intrants', etc.
# ---------------------------------------------------------------------------
_OVERRIDE_RULES: Dict[str, Dict[str, Any]] = {
    "électricité": {"scope": 2, "abc_post": "Post 2 - Énergie (Électricité)"},
    "electricite":  {"scope": 2, "abc_post": "Post 2 - Énergie (Électricité)"},
    "electricity":  {"scope": 2, "abc_post": "Post 2 - Énergie (Électricité)"},
    "elec":         {"scope": 2, "abc_post": "Post 2 - Énergie (Électricité)"},
    "kwh":          {"scope": 2, "abc_post": "Post 2 - Énergie (Électricité)"},
    "mwh":          {"scope": 2, "abc_post": "Post 2 - Énergie (Électricité)"},
    "gaz naturel":  {"scope": 1, "abc_post": "Post 3 - Énergie (Combustibles fossiles, Gaz)"},
    "gazole":       {"scope": 1, "abc_post": "Post 4 - Énergie (Combustibles fossiles, Fioul)"},
    "gaz":          {"scope": 1, "abc_post": "Post 3 - Énergie (Combustibles fossiles, Gaz)"},
    "diesel":       {"scope": 1, "abc_post": "Post 4 - Énergie (Combustibles fossiles, Fioul)"},
    "fioul":        {"scope": 1, "abc_post": "Post 4 - Énergie (Combustibles fossiles, Fioul)"},
    "eau":          {"scope": 3},
    "water":        {"scope": 3},
    "eau de process": {"scope": 3},
    "eau de lavage":  {"scope": 3},
    "semence":      {"scope": 3, "abc_post": "Post 1 - Intrants (Engrais et Phytosanitaires)"},
    "graine":       {"scope": 3, "abc_post": "Post 1 - Intrants (Engrais et Phytosanitaires)"},
    "herbicide":    {"scope": 3, "abc_post": "Post 1 - Intrants (Engrais et Phytosanitaires)"},
    "pesticide":    {"scope": 3, "abc_post": "Post 1 - Intrants (Engrais et Phytosanitaires)"},
    "phytosanitaire": {"scope": 3, "abc_post": "Post 1 - Intrants (Engrais et Phytosanitaires)"},
    "engrais":      {"scope": 3, "abc_post": "Post 1 - Intrants (Engrais et Phytosanitaires)"},
}

# ---------------------------------------------------------------------------
# Default blueprint path (backward-compatibility fallback)
# ---------------------------------------------------------------------------
_BLUEPRINTS_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "blueprints"
_DEFAULT_BLUEPRINT_ID = "agri_food"


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _load_blueprint_from_disk(sector_id: str) -> SectorBlueprint:
    """
    Load and validate a ``SectorBlueprint`` from the local file system.

    Args:
        sector_id: Snake-case sector identifier (e.g. ``"agri_food"``).
            Must match a filename in ``data/blueprints/<sector_id>.json``.

    Returns:
        Validated ``SectorBlueprint`` Pydantic model.

    Raises:
        FileNotFoundError: If the corresponding JSON file does not exist.
        ValueError: If the JSON is invalid or fails Pydantic validation.
    """
    path = _BLUEPRINTS_DIR / f"{sector_id}.json"
    if not path.exists():
        raise FileNotFoundError(
            f"Blueprint file not found: {path}. "
            f"Available blueprints: {[p.stem for p in _BLUEPRINTS_DIR.glob('*.json')]}"
        )
    try:
        with path.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
        return SectorBlueprint.model_validate(raw)
    except Exception as exc:
        raise ValueError(f"Failed to parse blueprint '{sector_id}': {exc}") from exc


def _process_uuid(sector_id: str, process_id: str) -> uuid.UUID:
    """
    Derive a deterministic UUID for a ``ProcessNode`` from the sector and
    process identifiers.

    Using a stable namespace means the same blueprint always produces the same
    UUIDs — critical for re-run idempotency and gap-detection cross-referencing.

    Args:
        sector_id: The ``SectorBlueprint.sector_id`` (e.g. ``"agri_food"``).
        process_id: The ``BlueprintProcess.id`` (e.g. ``"FORCAGE"``).

    Returns:
        A deterministic ``uuid.UUID`` (UUID v5).
    """
    return uuid.uuid5(NAMESPACE_PROCESS, f"{sector_id}.{process_id}")


def _build_process_index(
    blueprint: SectorBlueprint,
) -> Dict[str, Tuple[uuid.UUID, BlueprintProcess]]:
    """
    Build a quick-lookup dict from process ``label`` → ``(uuid, BlueprintProcess)``.

    This index is used inside ``build_graph`` to translate LLM-returned process
    labels into stable UUIDs without O(n) scans per transaction.

    Args:
        blueprint: A validated ``SectorBlueprint``.

    Returns:
        Dict mapping ``BlueprintProcess.label`` → ``(uuid, BlueprintProcess)``.
    """
    index: Dict[str, Tuple[uuid.UUID, BlueprintProcess]] = {}
    for proc in blueprint.processes:
        uid = _process_uuid(blueprint.sector_id, proc.id)
        index[proc.label] = (uid, proc)
    return index


# ---------------------------------------------------------------------------
# ModelerAgent
# ---------------------------------------------------------------------------

class ModelerAgent:
    """
    Blueprint-driven agent that translates raw accounting/document data into
    a Physical-Flow Knowledge Graph conforming to a ``SectorBlueprint``.

    The agent implements the "Investigation Pipeline":

    1. **Blueprint Loading** — Resolve the active ``SectorBlueprint`` from the
       LangGraph state (or fall back to the default agri-food blueprint).
    2. **Process Initialisation** — Create or ensure ``ProcessNode`` entities
       exist in the ``CarbonGraph`` for every process in the blueprint.
    3. **Reconciliation** — Attempt to match each ``LedgerTransaction`` to a
       ``PhysicalDocument`` (energy bill, delivery note, etc.).
    4. **LLM Classification** — Classify each transaction via Gemini using a
       prompt *dynamically constructed from the active blueprint*.  This prompt
       explicitly cites the Bilan Carbone® methodology version, the list of
       available processes, their expected inputs, and their BC® post codes.
    5. **Graph Wiring** — Create ``ResourceNode`` objects and connect them to
       their target ``ProcessNode`` via ``FlowEdge``.

    Attributes:
        project_id: GCP project ID, resolved from env var ``GCP_PROJECT_ID``.
        location: Vertex AI region (default ``"us-central1"``).
        llm: ``GenerativeModel`` instance (Gemini 2.5 Flash).
    """

    def __init__(self, project_id: str = None, location: str = "us-central1"):
        """
        Initialise the ModelerAgent and connect to Vertex AI.

        Args:
            project_id: GCP project ID.  Falls back to the ``GCP_PROJECT_ID``
                environment variable if ``None``.
            location: Vertex AI region for the Gemini model endpoint.
        """
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID")
        self.location = location

        if self.project_id:
            try:
                vertexai.init(project=self.project_id, location=self.location)
            except Exception as exc:
                logger.warning("Vertex AI init failed: %s", exc)

        self.llm = GenerativeModel("gemini-2.5-flash")

    # ------------------------------------------------------------------
    # Blueprint resolution
    # ------------------------------------------------------------------

    def _resolve_blueprint(self, state: AgentState) -> SectorBlueprint:
        """
        Resolve the active ``SectorBlueprint`` from the agent state.

        Resolution order:
        1. ``state["sector_blueprint"]`` — already loaded dict injected by the
           API layer (``POST /trigger`` with ``sector`` param).
        2. Disk fallback — loads ``data/blueprints/agri_food.json`` to maintain
           full backward compatibility with existing Bouttemy pipelines.

        Args:
            state: The current LangGraph ``AgentState``.

        Returns:
            A validated ``SectorBlueprint`` Pydantic object.
        """
        raw_blueprint = state.get("sector_blueprint")

        if raw_blueprint:
            logger.info(
                "Using state-injected sector blueprint: '%s'",
                raw_blueprint.get("sector_id", "unknown"),
            )
            return SectorBlueprint.model_validate(raw_blueprint)

        # Backward-compatibility fallback
        logger.info(
            "No sector_blueprint in state. Loading default blueprint: '%s'",
            _DEFAULT_BLUEPRINT_ID,
        )
        return _load_blueprint_from_disk(_DEFAULT_BLUEPRINT_ID)

    # ------------------------------------------------------------------
    # Graph initialisation from blueprint
    # ------------------------------------------------------------------

    def _init_blueprint_processes(
        self, graph: CarbonGraph, blueprint: SectorBlueprint
    ) -> Dict[str, Tuple[uuid.UUID, BlueprintProcess]]:
        """
        Ensure every process defined in the blueprint exists as a
        ``ProcessNode`` in the ``CarbonGraph``.

        This replaces the old hardcoded ``PROCESSES_CONFIG`` dict.  UUIDs are
        stable across re-runs (derived via ``_process_uuid``).

        Args:
            graph: The active ``CarbonGraph`` wrapper.
            blueprint: Validated ``SectorBlueprint``.

        Returns:
            Process index dict (label → (uuid, BlueprintProcess)) for use by
            the graph-wiring logic.
        """
        process_index = _build_process_index(blueprint)

        for proc_label, (uid, proc) in process_index.items():
            node = ProcessNode(
                id=uid,
                label=proc_label,
                properties={
                    "type": "standard_process",
                    "process_id": proc.id,
                    "sector_id": blueprint.sector_id,
                    "bilan_carbone_posts": proc.bilan_carbone_posts,
                    "default_scope": proc.scope,
                },
            )
            graph.add_node(node)
            logger.debug("Ensured ProcessNode '%s' (uuid=%s)", proc_label, uid)

        return process_index

    # ------------------------------------------------------------------
    # Reconciliation
    # ------------------------------------------------------------------

    def _match_transaction_to_doc(
        self,
        doc: PhysicalDocument,
        txs: List[LedgerTransaction],
    ) -> Optional[LedgerTransaction]:
        """
        Attempt to reconcile a ``PhysicalDocument``
        (energy bill, delivery note, etc.) with a ``LedgerTransaction`` via fuzzy supplier name matching and
        amount proximity.

        Uses a bidirectional substring check to handle naming variations
        (e.g. ``"SMURFIT KAPPA"`` vs ``"SMURFIT KAPPA SA"``).

        Args:
            doc: The physical document from the current ingestion run.
            txs: List of accounting ledger transactions.

        Returns:
            The best-matching ``LedgerTransaction``, or ``None`` if no match.
        """
        if not doc.supplier_name:
            return None

        doc_supplier = doc.supplier_name.lower().strip()

        for tx in txs:
            if tx.supplier_name:
                tx_supplier = tx.supplier_name.lower().strip()
                supplier_match = (doc_supplier in tx_supplier) or (
                    tx_supplier in doc_supplier
                )
                if supplier_match:
                    logger.info(
                        "Supplier match: '%s' ↔ '%s'",
                        doc.supplier_name,
                        tx.supplier_name,
                    )
                    return tx

            # Fallback: amount proximity (within 5 %)
            if doc.amount_eur and doc.amount_eur > 0 and tx.amount:
                delta = abs(tx.amount - doc.amount_eur)
                if delta / (doc.amount_eur + 0.01) <= 0.05:
                    return tx

        return None

    # ------------------------------------------------------------------
    # LLM Classification (blueprint-driven)
    # ------------------------------------------------------------------

    def _build_classification_prompt(
        self,
        tx: LedgerTransaction,
        blueprint: SectorBlueprint,
    ) -> str:
        """
        Build a Gemini classification prompt that is *fully grounded* in the
        active sector blueprint.

        The prompt:
        * Cites the sector name and Bilan Carbone® version from the blueprint.
        * Lists every available ``ProcessNode`` with its expected inputs,
          Bilan Carbone® posts, and classification keywords.
        * Does NOT allow the LLM to invent process names — it must return one
          of the labels defined in the blueprint.

        Args:
            tx: The ledger transaction to classify.
            blueprint: The active validated ``SectorBlueprint``.

        Returns:
            A formatted prompt string ready for ``GenerativeModel.generate_content``.
        """
        # Serialise process list for the prompt
        process_lines: List[str] = []
        for proc in blueprint.processes:
            line = (
                f'  • "{proc.label}" (id: {proc.id})\n'
                f'    - Description: {proc.description}\n'
                f'    - Expected Inputs: {", ".join(proc.expected_inputs) or "N/A"}\n'
                f'    - Bilan Carbone® Posts: {", ".join(proc.bilan_carbone_posts) or "N/A"}\n'
                f'    - Scope: {proc.scope}\n'
                f'    - Keywords: {", ".join(proc.keywords) or "N/A"}'
            )
            process_lines.append(line)

        process_block = "\n\n".join(process_lines)
        process_labels = [proc.label for proc in blueprint.processes]

        prompt = f"""Tu es un expert en comptabilité carbone, spécialisé dans la méthodologie {blueprint.methodology} ({blueprint.bilan_carbone_version}).

Tu travailles sur un bilan carbone pour le secteur : **{blueprint.sector_name}**.

## Processus disponibles dans ce secteur

Pour ce secteur, voici les SEULS processus autorisés. Tu DOIS choisir exactement l'un de ces processus :

{process_block}

## Transaction à classifier

- Fournisseur : {tx.supplier_name}
- Libellé comptable : {tx.label}
- Compte comptable : {tx.account_code}
- Montant : {tx.amount} {tx.currency}

## Instructions strictes

1. Utilise Google Search si nécessaire pour identifier l'activité réelle du fournisseur.
2. Identifie le **flux physique précis** (ex: 'Électricité', 'Gaz naturel', 'Gazole', 'Carton ondulé'). Ne jamais ajouter de suffixe comme "(Facturé)".
3. Choisit le **Poste d'Émission Bilan Carbone® {blueprint.bilan_carbone_version}** le plus approprié parmi ceux listés ci-dessus.
4. Choisit le **Scope GHG** (1, 2 ou 3) selon la définition du processus cible.
5. Assigne exactement **UN** processus cible parmi cette liste exclusive : {process_labels}

## Réponse

Retourne UNIQUEMENT un JSON strictement valide (pas de markdown, pas de texte supplémentaire) :
{{
    "physical_resource": "...",
    "scope": <int 1|2|3>,
    "abc_post": "Post XX - ...",
    "target_process": "<exact label from the list above>"
}}"""
        return prompt

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def _classify_transaction(
        self,
        tx: LedgerTransaction,
        blueprint: SectorBlueprint,
    ) -> Dict[str, Any]:
        """
        Classify a single ledger transaction using Gemini with Google Search
        grounding and the active sector blueprint as context.

        The LLM is constrained to assign the transaction to one of the process
        labels defined in the blueprint — no free-form process invention is
        permitted.

        Args:
            tx: The ledger transaction to classify.
            blueprint: The active validated ``SectorBlueprint``.

        Returns:
            Dict with keys: ``physical_resource``, ``scope``, ``abc_post``,
            ``target_process``.  Falls back to ``_classify_transaction_fallback``
            on any error.
        """
        # Deterministic demo override (no-op unless DECARBON_DEMO=bouttemy).
        from src.demo import bouttemy
        if bouttemy.enabled():
            demo_cls = bouttemy.demo_classify_transaction(
                getattr(tx, "account_code", None), tx.label
            )
            if demo_cls is not None:
                logger.info("[DEMO] Deterministic classification for tx '%s'", tx.label)
                return demo_cls

        from vertexai.generative_models import Tool
        import vertexai.generative_models as gm

        prompt = self._build_classification_prompt(tx, blueprint)

        valid_labels = [p.label for p in blueprint.processes]
        
        all_posts_set = set()
        for p in blueprint.processes:
            for post in p.bilan_carbone_posts:
                all_posts_set.add(post)
        all_posts = list(all_posts_set)

        response_schema = {
            "type": "OBJECT",
            "properties": {
                "physical_resource": {
                    "type": "STRING",
                    "description": "Flux physique précis"
                },
                "scope": {
                    "type": "INTEGER",
                    "description": "Scope GHG (1, 2 ou 3)"
                },
                "abc_post": {
                    "type": "STRING",
                    "description": "Poste d'Émission Bilan Carbone",
                    "enum": all_posts
                },
                "target_process": {
                    "type": "STRING",
                    "description": "Processus cible",
                    "enum": valid_labels
                }
            },
            "required": ["physical_resource", "scope", "abc_post", "target_process"]
        }

        try:
            response = self.llm.generate_content(
                prompt,
                generation_config=gm.GenerationConfig(
                    response_mime_type="application/json",
                    response_schema=response_schema,
                ),
            )

            logger.info(
                "LLM Response Candidates: %d", len(response.candidates)
            )
            if response.candidates:
                cand = response.candidates[0]
                logger.info("Finish Reason: %s", cand.finish_reason)

            # Extract JSON from potentially multi-part response
            json_text = self._extract_json_from_response(response)

            if not json_text or "{" not in json_text:
                logger.error("Empty or invalid JSON text from LLM for tx '%s'.", tx.label)
                raise ValueError("Empty JSON from LLM")

            result = json.loads(json_text)

            # Validate that target_process is actually in the blueprint
            valid_labels = {p.label for p in blueprint.processes}
            if result.get("target_process") not in valid_labels:
                logger.warning(
                    "LLM returned unknown process '%s' for tx '%s'. "
                    "Falling back to default process '%s'.",
                    result.get("target_process"),
                    tx.label,
                    blueprint.default_fallback_process_id,
                )
                # Find the fallback process by id
                fallback = next(
                    (
                        p
                        for p in blueprint.processes
                        if p.id == blueprint.default_fallback_process_id
                    ),
                    blueprint.processes[-1],
                )
                result["target_process"] = fallback.label

            return result

        except Exception as exc:
            logger.error(
                "LLM Classification failed for tx '%s': %s", tx.label, exc
            )
            return self._classify_transaction_fallback(tx, blueprint)

    def _extract_json_from_response(self, response) -> str:
        """
        Robustly extract JSON text from a potentially multi-part Gemini response.

        When Google Search grounding is active, the model may produce multiple
        parts: explanatory text, grounding citations, and the final JSON block.

        Args:
            response: A ``GenerateContentResponse`` from Vertex AI.

        Returns:
            The extracted JSON string, or an empty string if extraction fails.
        """
        json_text = ""

        if not (response.candidates and response.candidates[0].content.parts):
            return json_text

        parts = response.candidates[0].content.parts

        # Strategy 1: find the part that contains a JSON object (reversed — usually last)
        for part in reversed(parts):
            part_text = getattr(part, "text", "")
            if "{" in part_text and "}" in part_text:
                json_text = part_text
                break

        # Strategy 2: concatenate all parts if no JSON found
        if not json_text:
            json_text = "".join(getattr(p, "text", "") for p in parts)

        # Strip Markdown code fences if present
        if "```json" in json_text:
            start = json_text.find("```json") + 7
            end = json_text.find("```", start)
            json_text = json_text[start:end].strip() if end != -1 else json_text[start:].strip()
        elif "```" in json_text:
            code_parts = json_text.split("```")
            for cp in code_parts:
                cp = cp.strip().lstrip("json").strip()
                if cp.startswith("{") and cp.endswith("}"):
                    json_text = cp
                    break

        # Last resort: crop to first '{' … last '}'
        if not json_text.strip().startswith("{"):
            s = json_text.find("{")
            e = json_text.rfind("}")
            if s != -1 and e != -1:
                json_text = json_text[s : e + 1]

        return json_text

    def _classify_transaction_fallback(
        self,
        tx: LedgerTransaction,
        blueprint: SectorBlueprint,
    ) -> Dict[str, Any]:
        """
        Keyword-based fallback classifier used when the LLM call fails.

        Scans the transaction's supplier name and label against the keyword
        lists defined per ``BlueprintProcess``.  Returns the first matching
        process, or the blueprint's default fallback process.

        Args:
            tx: The ledger transaction to classify.
            blueprint: The active ``SectorBlueprint``.

        Returns:
            Minimal classification dict compatible with the LLM output format.
        """
        tx_text = (
            f"{tx.supplier_name or ''} {tx.label or ''}"
        ).lower()

        for proc in blueprint.processes:
            if any(kw.lower() in tx_text for kw in proc.keywords):
                return {
                    "physical_resource": f"Flux vers {proc.label}",
                    "scope": proc.scope,
                    "abc_post": proc.bilan_carbone_posts[0] if proc.bilan_carbone_posts else "N/A",
                    "target_process": proc.label,
                }

        # Blueprint-aware default
        fallback_proc = next(
            (p for p in blueprint.processes if p.id == blueprint.default_fallback_process_id),
            blueprint.processes[-1],
        )
        return {
            "physical_resource": f"Unknown Service ({tx.supplier_name})",
            "scope": 3,
            "abc_post": fallback_proc.bilan_carbone_posts[0] if fallback_proc.bilan_carbone_posts else "Achats de services",
            "target_process": fallback_proc.label,
        }

    # ------------------------------------------------------------------
    # UUID helpers
    # ------------------------------------------------------------------

    def _messages_to_uuid(self, *args) -> uuid.UUID:
        """
        Derive a deterministic UUID v5 from an arbitrary sequence of values.

        Used to ensure that the same input data always produces the same
        ``ResourceNode`` ID across re-runs, supporting idempotent graph builds.

        Args:
            *args: Values that uniquely identify the resource (e.g. file URI,
                row index, resource label).

        Returns:
            A deterministic ``uuid.UUID``.
        """
        content = "-".join(str(a) for a in args)
        return uuid.uuid5(uuid.NAMESPACE_DNS, content)

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def build_graph(self, state: AgentState) -> dict:
        """
        Build (or extend) the Knowledge Graph from the current agent state.

        This is the LangGraph node function.  It:
        1. Resolves the active ``SectorBlueprint`` from state or disk.
        2. Creates ``ProcessNode`` entities from the blueprint.
        3. Reconciles ``LedgerTransaction`` objects with ``PhysicalDocument``
           proofs (energy bills, delivery notes).
        4. Classifies each transaction with Gemini using the blueprint prompt.
        5. Creates ``ResourceNode`` → ``ProcessNode`` flow edges.
        6. Handles standalone physical documents and agricultural surfaces.

        Args:
            state: The current ``AgentState`` passed by LangGraph.

        Returns:
            Partial state update dict with ``graph_id`` and ``active_node_ids``.
        """
        # ----------------------------------------------------------
        # 1. Resolve blueprint
        # ----------------------------------------------------------
        try:
            blueprint = self._resolve_blueprint(state)
            logger.info(
                "ModelerAgent activated with blueprint: '%s' (%s)",
                blueprint.sector_name,
                blueprint.methodology,
            )
        except Exception as exc:
            logger.error("Failed to resolve sector blueprint: %s", exc)
            raise

        # ----------------------------------------------------------
        # 2. Graph bootstrap via GraphManager (singleton, thread-safe)
        # ----------------------------------------------------------
        gm = GraphManager.get_instance()
        graph_id = state.get("graph_id")
        tenant_id = state.get("tenant_id", "default")
        client_id = state.get("client_id", "default")

        if not graph_id:
            graph_id = gm.create_graph(tenant_id=tenant_id, client_id=client_id)
        elif not gm.has_graph_for_tenant(tenant_id, client_id, graph_id):
            gm.create_graph(graph_id, tenant_id=tenant_id, client_id=client_id)

        graph_wrapper = gm.get_graph_for_tenant(tenant_id, client_id, graph_id)

        # ----------------------------------------------------------
        # 3. Create blueprint-defined ProcessNodes
        # ----------------------------------------------------------
        process_index = self._init_blueprint_processes(graph_wrapper, blueprint)
        # process_index: label → (uuid, BlueprintProcess)

        # Reverse index: process_id → label (for fallback lookup)
        id_to_label: Dict[str, str] = {
            proc.id: proc.label for proc in blueprint.processes
        }

        # ----------------------------------------------------------
        # 4. Resolve data collections from state
        # ----------------------------------------------------------
        ingested = state.get("ingested_data", {})
        transactions: List[LedgerTransaction] = (
            ingested.get("ledger_transactions") or state.get("ledger_transactions", [])
        )
        # Physical docs (support both new and legacy key names)
        if ingested.get("physical_documents"):
            docs: List[PhysicalDocument] = ingested["physical_documents"]
        elif state.get("physical_documents"):
            docs = state["physical_documents"]
        else:
            docs = ingested.get("energy_bills") or state.get("energy_bills", [])

        surfaces: List[AgriculturalSurface] = (
            ingested.get("surfaces") or state.get("surfaces", [])
        )
        sales: List[SalesFlow] = ingested.get("sales") or state.get("sales", [])

        # ----------------------------------------------------------
        # 5. Initialize Reconciliation Tracker
        # ----------------------------------------------------------
        # Use a stable identifier for LedgerTransaction to track consumed entries
        def _tx_id(t: LedgerTransaction) -> str:
            return f"{t.origin_file_uri}_{t.row_index}"

        consumed_transaction_ids = set()
        pm = get_progress_manager()

        valid_transactions = [tx for tx in transactions if tx.amount >= 100]

        # ----------------------------------------------------------
        # 6. Process Physical Proofs First
        # ----------------------------------------------------------
        logger.info("Processing %d physical documents...", len(docs))
        for i, doc in enumerate(docs):
            pm.progress(i + 1, len(docs), f"Analyzing document for {doc.resource_label}...")

            # A. Reconciliation attempt
            matched_tx = self._match_transaction_to_doc(doc, valid_transactions)
            consumed_ledger_id = None

            if matched_tx:
                logger.info(
                    "Matched Doc '%s' (%s %s) → Tx '%s'",
                    doc.resource_label,
                    doc.quantity,
                    doc.unit,
                    matched_tx.label,
                )
                pm.think(f"Found ledger match for invoice: {doc.quantity} {doc.unit} of {doc.resource_label}")
                consumed_ledger_id = _tx_id(matched_tx)
                consumed_transaction_ids.add(consumed_ledger_id)
            else:
                pm.think(f"Processing standalone invoice: {doc.quantity} {doc.unit} of {doc.resource_label}")

            # Define core attributes for PHYSICAL_PROOF
            resource_label = doc.resource_label
            quantity = doc.quantity
            unit = doc.unit
            quality = "PHYSICAL_PROOF"

            # Use keyword matching against blueprint to assign a target process
            target_process_label = self._infer_process_for_doc(doc, blueprint)

            # Assign scope & category based on override rules (safety net)
            blueprint_process = None
            if target_process_label in process_index:
                blueprint_process = process_index[target_process_label][1]
            
            scope = blueprint_process.scope if blueprint_process else 3
            abc_post = blueprint_process.bilan_carbone_posts[0] if blueprint_process and blueprint_process.bilan_carbone_posts else "Unknown"
            resource_label_lower = resource_label.lower()
            for keyword, overrides in _OVERRIDE_RULES.items():
                if keyword in resource_label_lower:
                    if "scope" in overrides:
                        scope = overrides["scope"]
                    if "abc_post" in overrides:
                        abc_post = overrides["abc_post"]
                    break

            # Create ResourceNode
            res_id = self._messages_to_uuid(
                "document", doc.origin_file_uri, doc.resource_label, doc.quantity
            )

            res_properties = {
                "quality": quality,
                "scope": scope,
                "abc_post": abc_post,
                "origin_doc_type": getattr(doc, "document_type", "UNKNOWN"),
                "blueprint_sector": blueprint.sector_id,
                "source_document_uri": getattr(doc, "origin_file_uri", None),
            }
            if consumed_ledger_id:
                res_properties["consumed_ledger_id"] = consumed_ledger_id

            res_node = ResourceNode(
                id=res_id,
                label=resource_label,
                properties=res_properties,
            )
            graph_wrapper.add_node(res_node)

            self._wire_resource_to_process(
                graph_wrapper,
                res_node,
                target_process_label,
                process_index,
                quantity,
                unit,
                blueprint,
                consumed_ledger_id=consumed_ledger_id,
            )

        # ----------------------------------------------------------
        # 6bis. Process Remaining Ledger Entries (Monetary Estimates)
        # ----------------------------------------------------------
        logger.info("Processing %d transactions...", len(valid_transactions))
        total_tx = len(valid_transactions)

        for i, tx in enumerate(valid_transactions):
            if _tx_id(tx) in consumed_transaction_ids:
                logger.debug("Skipping already consumed transaction: %s", tx.label)
                continue

            supplier_display = (tx.supplier_name or "Unknown")[:30]
            pm.progress(i + 1, total_tx, f"Analyzing expense from {supplier_display}...")

            # ---- MONETARY ESTIMATE path ----
            classification = self._classify_transaction(tx, blueprint)
            resource_label = classification.get("physical_resource", "Flux Inconnu")
            quantity = tx.amount
            unit = "EUR"
            # A classifier may flag a documented-but-unmeasured expense as
            # missing physical data; otherwise it is a monetary estimate.
            quality = classification.get("data_quality", "MONETARY_ESTIMATE")
            target_process_label = classification.get(
                "target_process", blueprint.processes[-1].label
            )
            pm.think(f"Identified: {resource_label} (€{tx.amount:.0f})")

            # B. Apply deterministic scope & category override rules (post-LLM safety net).
            resource_label_lower = resource_label.lower()
            for keyword, overrides in _OVERRIDE_RULES.items():
                if keyword in resource_label_lower:
                    if "scope" in overrides:
                        original_scope = classification.get("scope")
                        if original_scope != overrides["scope"]:
                            logger.info(
                                "Scope override: '%s' scope %s → %s (rule: '%s')",
                                resource_label, original_scope, overrides["scope"], keyword,
                            )
                        classification["scope"] = overrides["scope"]
                    if "abc_post" in overrides:
                        original_post = classification.get("abc_post")
                        if original_post != overrides["abc_post"]:
                            logger.info(
                                "Category override: '%s' category '%s' → '%s' (rule: '%s')",
                                resource_label, original_post, overrides["abc_post"], keyword,
                            )
                        classification["abc_post"] = overrides["abc_post"]
                    break

            # Create ResourceNode (deterministic ID)
            res_id = self._messages_to_uuid("resource", tx.origin_file_uri, tx.row_index)

            res_properties = {
                "quality": quality,
                "scope": classification.get("scope"),
                "abc_post": classification.get("abc_post"),
                "origin_tx_label": tx.label,
                "blueprint_sector": blueprint.sector_id,
                "source_document_uri": tx.origin_file_uri,
            }

            res_node = ResourceNode(
                id=res_id,
                label=resource_label,
                properties=res_properties,
            )
            graph_wrapper.add_node(res_node)

            # C. Wire to target ProcessNode
            self._wire_resource_to_process(
                graph_wrapper,
                res_node,
                target_process_label,
                process_index,
                quantity,
                unit,
                blueprint,
            )

        # ----------------------------------------------------------
        # 6bis. Add FunctionalUnitNode from Sales data
        # ----------------------------------------------------------
        # Resolve the production volume from the real sales flow of the primary
        # product (endives harvest), e.g. VEN-26-001 "Récolte racines d'endives
        # 200 Tonnes". No hardcoded fallback: a fabricated volume would silently
        # distort the carbon intensity (kgCO2e/tonne).
        # Harvest output terms identify the functional unit; input terms (seeds,
        # fertiliser) must be excluded even when they mention "endive" — e.g. a
        # "Semences d'endives" purchase wrongly typed as a sale must not inflate
        # the production volume.
        _HARVEST_KEYWORDS = ("récolte", "recolte", "racines", "chicon")
        _INPUT_KEYWORDS = ("semence", "graine", "plant", "engrais", "intrant")
        endive_sales = [
            s for s in sales
            if (getattr(s, "quantity", 0) or 0) > 0
            and s.product_name
            and any(kw in s.product_name.lower() for kw in _HARVEST_KEYWORDS)
            and not any(kw in s.product_name.lower() for kw in _INPUT_KEYWORDS)
        ]
        total_sales_volume = sum(float(s.quantity) for s in endive_sales) or None
        primary_unit = "Tonnes"

        # Use deterministic ID for the Functional Unit
        self._messages_to_uuid = getattr(self, "_messages_to_uuid", lambda *args: "fu-" + str(hash(args)))

        if total_sales_volume:
            fu_id = self._messages_to_uuid("functional_unit", "sales", total_sales_volume)
            fu_node = FunctionalUnitNode(
                id=fu_id,
                label="Total Production Volume",
                quantity=total_sales_volume,
                unit=primary_unit,
                properties={
                    "components": [s.product_name for s in endive_sales[:5]],
                    "source_document_uri": getattr(endive_sales[0], "origin_file_uri", None),
                    "forced_override": False,
                },
            )
            graph_wrapper.add_node(fu_node)
            get_progress_manager().think(
                f"Added FunctionalUnitNode: {total_sales_volume} {primary_unit} (from sales data)"
            )
        else:
            logger.warning(
                "No production volume resolved from sales: carbon intensity "
                "will be left uncalculated (no FunctionalUnitNode added)."
            )

        # ----------------------------------------------------------
        # 7. Process agricultural surfaces
        # ----------------------------------------------------------
        culture_proc = next(
            (p for p in blueprint.processes if "CULTURE" in p.id or "culture" in p.id.lower()),
            blueprint.processes[0],  # first process as fallback
        )
        culture_uid = _process_uuid(blueprint.sector_id, culture_proc.id)

        for surf in surfaces:
            surf_id = self._messages_to_uuid(
                "surface", surf.parcel_id or "unknown", surf.crop_type
            )
            surf_node = ResourceNode(
                id=surf_id,
                label=f"Parcelle {surf.crop_type}",
                properties={
                    "quality": "PHYSICAL_PROOF", 
                    "type": "land_surface",
                    "source_document_uri": getattr(surf, "origin_file_uri", None)
                },
            )
            graph_wrapper.add_node(surf_node)
            target_node = ProcessNode(id=culture_uid, label=culture_proc.label)
            graph_wrapper.add_flow(surf_node, target_node, surf.surface_ha, "Ha")

        # ----------------------------------------------------------
        # 8. Process sales flows
        # ----------------------------------------------------------
        logistique_proc = next(
            (p for p in blueprint.processes if "LOGISTIQUE" in p.id or "logistique" in p.id.lower()),
            blueprint.processes[-1],
        )
        logistique_uid = _process_uuid(blueprint.sector_id, logistique_proc.id)

        for sale in sales:
            prod_id = self._messages_to_uuid("product", sale.product_name, sale.destination or "any")
            prod_node = ResourceNode(
                id=prod_id,
                label=f"Vente {sale.product_name}",
                properties={
                    "destination": sale.destination,
                    "source_document_uri": getattr(sale, "origin_file_uri", None)
                },
            )
            graph_wrapper.add_node(prod_node)
            source_node = ProcessNode(id=logistique_uid, label=logistique_proc.label)
            graph_wrapper.add_flow(source_node, prod_node, sale.quantity, "Tonnes")

        # ----------------------------------------------------------
        # 9. Return state update (graph lives in GraphManager)
        # ----------------------------------------------------------
        active_node_ids = [str(n) for n in graph_wrapper._graph.nodes()]
        logger.info(
            "Graph build complete. Nodes: %d | Sector: %s | Blueprint: %s",
            len(active_node_ids),
            blueprint.sector_name,
            blueprint.sector_id,
        )

        return {
            "graph_id": graph_id,
            "active_node_ids": active_node_ids,
        }

    # ------------------------------------------------------------------
    # Private wiring helper
    # ------------------------------------------------------------------

    def _infer_process_for_doc(
        self, doc: PhysicalDocument, blueprint: SectorBlueprint
    ) -> str:
        """
        Infer the target process label for an unmatched ``PhysicalDocument``
        using keyword matching against the blueprint's process keywords.

        Args:
            doc: The unmatched physical document.
            blueprint: The active ``SectorBlueprint``.

        Returns:
            The process label string (guaranteed to be in the blueprint).
        """
        doc_text = doc.resource_label.lower()
        for proc in blueprint.processes:
            if any(kw.lower() in doc_text for kw in proc.keywords):
                return proc.label
            # Also check expected_inputs
            if any(inp.lower() in doc_text for inp in proc.expected_inputs):
                return proc.label
        # Default fallback
        fallback = next(
            (p for p in blueprint.processes if p.id == blueprint.default_fallback_process_id),
            blueprint.processes[-1],
        )
        return fallback.label

    def _wire_resource_to_process(
        self,
        graph: CarbonGraph,
        res_node: ResourceNode,
        target_process_label: str,
        process_index: Dict[str, Tuple[uuid.UUID, BlueprintProcess]],
        quantity: float,
        unit: str,
        blueprint: SectorBlueprint,
        consumed_ledger_id: Optional[str] = None,
    ) -> None:
        """
        Create a ``FlowEdge`` from a ``ResourceNode`` to a ``ProcessNode``.

        Resolves the target process UUID from ``process_index`` using the LLM-
        returned label.  Falls back to the blueprint's default fallback process
        if the label is not found in the index.

        Args:
            graph: The active ``CarbonGraph`` wrapper.
            res_node: The source ``ResourceNode``.
            target_process_label: Process label returned by the LLM (or fallback).
            process_index: Dict mapping process label → (uuid, BlueprintProcess).
            quantity: Flow quantity.
            unit: Flow unit string (e.g. ``"kWh"``, ``"EUR"``).
            blueprint: The active ``SectorBlueprint`` (used for fallback lookup).
        """
        entry = process_index.get(target_process_label)

        if not entry:
            # Bug fix: flag resources that hit the blueprint fallback so auditors
            # can identify unclassified flows. This replaces the silent passthrough.
            fallback_proc = next(
                (p for p in blueprint.processes if p.id == blueprint.default_fallback_process_id),
                blueprint.processes[-1],
            )
            target_process_label = fallback_proc.label
            entry = process_index.get(target_process_label)
            # Mark the resource node for human review
            if entry and hasattr(res_node, "properties") and isinstance(res_node.properties, dict):
                res_node.properties["needs_human_review"] = True
                res_node.properties["fallback_reason"] = (
                    f"LLM returned unknown or unmapped process. "
                    f"Routed to default fallback: '{target_process_label}'."
                )
                logger.warning(
                    "Unknown process fallback for '%s' → '%s'. Tagged for human review.",
                    res_node.label, target_process_label,
                )

        if not entry:
            logger.error(
                "Could not resolve process for label '%s'. Skipping flow edge.",
                target_process_label,
            )
            return

        target_uuid, target_proc = entry
        target_node = ProcessNode(id=target_uuid, label=target_process_label)

        try:
            graph.add_flow(res_node, target_node, quantity, unit, consumed_ledger_id=consumed_ledger_id)
            logger.debug(
                "Wired '%s' → '%s' (%s %s)",
                res_node.label,
                target_process_label,
                quantity,
                unit,
            )
        except Exception as exc:
            logger.error(
                "Failed to wire '%s' → '%s': %s",
                res_node.label,
                target_process_label,
                exc,
            )


if __name__ == "__main__":
    print("ModelerAgent (Blueprint-driven) ready.")
