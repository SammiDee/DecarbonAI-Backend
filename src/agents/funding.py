"""
FundingAgent: Green Funding Engine — Priority 2.

This agent scans the Knowledge Graph for carbon hotspots (top-3 high-emission
ProcessNodes), then uses a Gemini LLM to match each hotspot against a curated
catalogue of French and EU public funding schemes.

Design Constraints (from PRIORITY2.md):
    - **Non-destructive**: only appends ``FundingNode``s and ``ELIGIBLE_FOR``
      edges; never mutates AuditorAgent or GapDetectorAgent outputs.
    - **Transparency**: every match carries a ``confidence_score`` and a
      ``rationale`` that explicitly bridges carbon reduction to business strategy.
    - **Graceful degradation**: if the LLM call fails, falls back to
      rule-based keyword matching from the catalogue.
"""
import json
import logging
import uuid
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_vertexai import ChatVertexAI

from src.core.graph_manager import GraphManager
from src.core.progress import get_progress_manager
from src.core.state import AgentState
from src.domain.graph_schema import EligibleForEdge, FundingNode
from src.domain.models import FundingOpportunity

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Mocked Funding Catalogue
# ---------------------------------------------------------------------------

#: Public funding schemes available to French SMEs for carbon reduction.
#: In production this would be fetched from a vector DB / external API.
FUNDING_CATALOGUE: List[Dict[str, Any]] = [
    {
        "id": "ADEME_DIAG_DECARBON_ACTION",
        "name": "ADEME – Diag Décarbon'Action",
        "agency": "ADEME",
        "estimated_amount": "Up to €10,000 (70–80% subsidy on diagnostic cost)",
        "eligibility_criteria": (
            "SME with <250 employees in France. Aims to produce a tailored "
            "decarbonisation roadmap within 6 months."
        ),
        "keywords": ["electricity", "gas", "energy", "forçage", "conditionnement",
                     "énergie", "électricité", "gaz"],
        "url": "https://agirpourlatransition.ademe.fr/entreprises/aides-financieres/diag-decarbonaction",
        "deadline": "2026-12-31T23:59:59Z",
        "application_steps": [
            "Verify eligibility on the Bpifrance platform",
            "Select an expert from the approved directory",
            "Submit the quote and required documents",
            "Sign the contract and begin the diagnostic"
        ],
        "collection_checklist": [
            "Extract of Kbis less than 3 months old",
            "Latest financial statements (Liasse fiscale)",
            "Detailed quote from the chosen expert",
            "Bank identity statement (RIB)"
        ]
    },
    {
        "id": "ADEME_DIAG_ECO_FLUX",
        "name": "ADEME – Diag Éco-Flux",
        "agency": "ADEME",
        "estimated_amount": "Up to €15,000 (70% subsidy)",
        "eligibility_criteria": (
            "Industrial or agri-food SME with significant energy or material flows. "
            "Produces an energy-flow mapping and reduction targets."
        ),
        "keywords": ["energy", "material", "flow", "packaging", "transport",
                     "carton", "emballage", "logistique"],
        "url": "https://agirpourlatransition.ademe.fr/entreprises/aides-financieres/diag-eco-flux",
        "deadline": "2026-12-31T23:59:59Z",
        "application_steps": [
            "Create an account on the ADEME platform",
            "Submit the facility's baseline flow data",
            "Apply for the diagnostic phase",
            "Receive targeted action plan from the consultant"
        ],
        "collection_checklist": [
            "Energy & water bills for the last 12 months",
            "Waste management contracts and volumes",
            "Site plan and basic flow diagrams"
        ]
    },
    {
        "id": "CEE_IND_UT_117",
        "name": "CEE IND-UT-117 – Moteurs électriques haute efficacité",
        "agency": "CEE obligés (via EDF, Engie…)",
        "estimated_amount": "€500–€5,000 per motor upgraded (IE3/IE4 class)",
        "eligibility_criteria": (
            "Replacement of standard-efficiency electric motors (IE1/IE2) with "
            "high-efficiency equivalents (IE3 or IE4) in industrial settings."
        ),
        "keywords": ["motor", "electricity", "pump", "compressor", "forçage",
                     "électricité", "pompe", "compresseur"],
        "url": "https://www.ecologie.gouv.fr/certificats-economies-denergie",
        "deadline": "2026-06-30T23:59:59Z",
        "application_steps": [
            "Contact a CEE obligor (energy supplier)",
            "Sign the CEE partnership agreement PRIOR to quoting",
            "Install the eligible IE3 or IE4 motor",
            "Submit the proof of installation and invoice"
        ],
        "collection_checklist": [
            "Technical specification sheet of the new motor (IE3/IE4)",
            "Old motor's technical details (for baseline)",
            "Signed quote BEFORE installation",
            "Final paid invoice"
        ]
    },
    {
        "id": "CEE_BAT_EN_101",
        "name": "CEE BAT-EN-101 – Isolation de toitures terrace",
        "agency": "CEE obligés (via EDF, Engie…)",
        "estimated_amount": "€10–€20 per m² insulated",
        "eligibility_criteria": (
            "Thermal insulation of flat or low-slope roofs of commercial or "
            "agricultural buildings to reduce heating energy demand."
        ),
        "keywords": ["heating", "insulation", "gas", "chauffage", "isolation",
                     "toiture", "gaz", "forçage"],
        "url": "https://www.ecologie.gouv.fr/certificats-economies-denergie",
        "deadline": "2026-12-31T23:59:59Z",
        "application_steps": [
            "Sign agreement with a CEE energy provider",
            "Select an RGE-certified contractor",
            "Execute the insulation works",
            "File the completed CEE dossier"
        ],
        "collection_checklist": [
            "RGE certificate of the contractor",
            "Technical evaluation of existing roof insulation",
            "Technical characteristics of the new insulation (R value)",
            "Attestation sur l'honneur (AH)"
        ]
    },
    {
        "id": "BPIFRANCE_PRET_VERT",
        "name": "Bpifrance – Prêt Vert",
        "agency": "Bpifrance",
        "estimated_amount": "€50,000–€5,000,000 at preferential rate",
        "eligibility_criteria": (
            "SME or mid-cap investing in green capex: energy efficiency, renewable "
            "energy, sustainable mobility, or circular economy."
        ),
        "keywords": ["investment", "renewable", "efficiency", "transport",
                     "logistique", "véhicule", "électrique"],
        "url": "https://www.bpifrance.fr/catalogue-offres/transition-ecologique/pret-vert",
        "deadline": "2027-12-31T23:59:59Z",
        "application_steps": [
            "Prepare a detailed capex and investment plan",
            "Schedule a call with a Bpifrance advisor",
            "Submit the financial and impact dossier online",
            "Await committee review and funds disbursement"
        ],
        "collection_checklist": [
            "Business plan and financial projections (3 years)",
            "Environmental impact assessment of the capex",
            "Quotes for the green investments",
            "Co-financing proof (if applicable)"
        ]
    },
    {
        "id": "ADEME_FONDS_CHALEUR",
        "name": "ADEME – Fonds Chaleur",
        "agency": "ADEME",
        "estimated_amount": "Up to 40% of investment in heat production asset",
        "eligibility_criteria": (
            "Projects producing heat from renewable sources (biomass, solar thermal, "
            "geothermal, heat pumps) for industrial or agricultural use."
        ),
        "keywords": ["heat", "biomass", "solar", "renewable", "chaleur",
                     "biomasse", "solaire", "forçage", "gaz"],
        "url": "https://fondschaleur.ademe.fr/",
        "deadline": "2026-10-15T23:59:59Z",
        "application_steps": [
            "Perform a feasibility study for the renewable heat source",
            "Check the regional ADEME calls for projects",
            "Submit the technical and financial application",
            "Sign the subsidy agreement before ordering equipment"
        ],
        "collection_checklist": [
            "Feasibility study by an independent engineering firm",
            "Energy yield projections (MWh/year)",
            "Detailed investment CAPEX quotes",
            "Current fossil fuel consumption baseline"
        ]
    },
    {
        "id": "ADEME_CEE_AGRICOLE",
        "name": "CEE AGRI-EQUIP-01 – Équipements agricoles sobres",
        "agency": "ADEME / CEE obligés",
        "estimated_amount": "Variable – typically €2,000–€20,000",
        "eligibility_criteria": (
            "Agricultural SME replacing high-consumption machinery (irrigation pumps, "
            "tractors) with low-emission equivalents."
        ),
        "keywords": ["agriculture", "fuel", "tractor", "irrigation", "culture",
                     "gazole", "tracteur", "gnr"],
        "url": "https://www.ademe.fr/entreprises-monde-agricole/reduire-impacts/agriculture-foret/",
        "deadline": "2026-12-31T23:59:59Z",
        "application_steps": [
            "Verify the exact CEE code for the agricultural equipment",
            "Obtain quotes for the low-emission equivalents",
            "Validate with a CEE aggregator BEFORE signing the quote",
            "Install and submit final proof of payment"
        ],
        "collection_checklist": [
            "Technical specs of the new equipment",
            "Proof of farming activity (MSA, Siret)",
            "Quote signed AFTER CEE agreement creation",
            "Invoice strictly matching the quote"
        ]
    }
]


# ---------------------------------------------------------------------------
# FundingAgent
# ---------------------------------------------------------------------------

class FundingAgent:
    """
    Identifies public funding opportunities aligned with carbon hotspots.

    Workflow:
        1. Read the ``CarbonGraph`` via ``GraphManager``.
        2. Find the top-3 ``ProcessNode``s by total kgCO2e (hotspots).
        3. Call Gemini to match each hotspot against :data:`FUNDING_CATALOGUE`.
        4. Inject ``FundingNode`` objects and ``ELIGIBLE_FOR`` edges into the graph.
        5. Return ``funding_opportunities`` list for ``AgentState``.

    Args:
        project_id: GCP project ID (passed through from ``settings``).
        location: GCP region for Vertex AI.
        model_name: Gemini model to use for semantic matching.
    """

    MODEL_NAME = "gemini-2.5-flash"
    TOP_N_HOTSPOTS = 3

    def __init__(
        self,
        project_id: str,
        location: str,
        model_name: str = "gemini-2.5-flash",
    ) -> None:
        self.project_id = project_id
        self.location = location
        self.model_name = model_name

    # ------------------------------------------------------------------
    # Graph querying helpers
    # ------------------------------------------------------------------

    def _get_process_emissions(
        self, graph_wrapper: Any
    ) -> List[Tuple[Any, str, float, List[str]]]:
        """
        Traverse the graph and compute total kgCO2e per ProcessNode.

        Algorithm:
            For each ``ProcessNode``, iterate over all incoming ``ResourceNode``s
            (predecessors).  For each resource, find connected ``CarbonNode``s
            via ``EmitsEdge``s and sum their ``co2_value``s.

        Args:
            graph_wrapper: The ``CarbonGraph`` wrapper around the NetworkX graph.

        Returns:
            List of ``(process_id, process_label, total_co2, resource_labels)``
            tuples, sorted descending by ``total_co2``.
        """
        g = graph_wrapper.graph

        process_emissions: Dict[str, Dict[str, Any]] = {}

        for node_id, attrs in g.nodes(data=True):
            if attrs.get("type") != "ProcessNode":
                continue
            node_data = attrs.get("data")
            if not node_data:
                continue

            label = getattr(node_data, "label", str(node_id))
            total_co2 = 0.0
            resource_labels: List[str] = []

            # Predecessors of ProcessNode are ResourceNodes
            for pred_id in g.predecessors(node_id):
                pred_attrs = g.nodes[pred_id]
                if pred_attrs.get("type") != "ResourceNode":
                    continue
                pred_data = pred_attrs.get("data")
                if pred_data:
                    resource_labels.append(getattr(pred_data, "label", "?"))

                # Successors of ResourceNode that are CarbonNodes
                for succ_id in g.successors(pred_id):
                    succ_attrs = g.nodes[succ_id]
                    if succ_attrs.get("type") != "CarbonNode":
                        continue
                    # Sum co2_value from the EmitsEdge
                    edge_data = g.edges[pred_id, succ_id]
                    total_co2 += float(edge_data.get("co2_value", 0.0))

            process_emissions[node_id] = {
                "label": label,
                "total_co2": total_co2,
                "resources": resource_labels,
            }

        # Sort by descending emissions
        sorted_processes = sorted(
            [
                (pid, info["label"], info["total_co2"], info["resources"])
                for pid, info in process_emissions.items()
            ],
            key=lambda x: x[2],
            reverse=True,
        )
        return sorted_processes

    # ------------------------------------------------------------------
    # LLM matching
    # ------------------------------------------------------------------

    def _build_llm_prompt(self) -> ChatPromptTemplate:
        """Build the Gemini prompt for funding scheme matching."""
        system_message = """\
You are a French Green Finance and Carbon Strategy expert.
Your task: match a carbon-intensive industrial or agricultural process to the
most relevant public funding schemes from the provided catalogue.

For each matched scheme, write a RATIONALE that:
1. Explains WHY the process qualifies technically (link to carbon data).
2. Translates the environmental benefit into a BUSINESS STRATEGY argument
   (e.g., reduced energy cost, regulatory compliance, ESG/CSR competitive advantage).

Respond with a JSON object only (no markdown fences) containing:
- "matches": array of matched schemes. Include only schemes with confidence_score >= 0.4. Return at most 3 matches. If none apply, return an empty array []. Each item must have:
  - "scheme_id": string (from the catalogue)
  - "confidence_score": float 0.0–1.0
  - "rationale": string (2–4 sentences, bilingual French/English is fine)
- "sme_narrative": string (1-2 sentences identifying this hotspot as the priority and recommending the top matched scheme as the next best action, addressed to the SME owner in French. Example: "Votre procédé X est votre source principale d'émissions. Nous recommandons de solliciter la subvention Y pour co-financer sa décarbonation."). If no matches, provide a generic recommendation.
"""
        human_message = """\
HOTSPOT PROCESS:
Name: {process_name}
Total Emissions: {total_co2:.2f} kgCO2e
Key Resources: {resources}

FUNDING CATALOGUE:
{catalogue}

Match the process to the catalogue and return JSON only.
"""
        return ChatPromptTemplate.from_messages(
            [("system", system_message), ("human", human_message)]
        )

    def _call_llm(
        self,
        process_name: str,
        total_co2: float,
        resources: List[str],
    ) -> Dict[str, Any]:
        """
        Call Gemini to match a hotspot to the funding catalogue.

        Args:
            process_name: ProcessNode label.
            total_co2: Total kgCO2e for this hotspot.
            resources: List of resource labels feeding into this process.

        Returns:
            List of match dicts ``{scheme_id, confidence_score, rationale}``.
            Falls back to rule-based matching if the LLM call fails.
        """
        catalogue_text = json.dumps(
            [
                {
                    "id": s["id"],
                    "name": s["name"],
                    "agency": s["agency"],
                    "eligibility_criteria": s["eligibility_criteria"],
                }
                for s in FUNDING_CATALOGUE
            ],
            ensure_ascii=False,
            indent=2,
        )

        try:
            llm = ChatVertexAI(
                model_name=self.model_name,
                temperature=0.1,
                location=self.location,
            )
            prompt = self._build_llm_prompt()
            chain = prompt | llm | JsonOutputParser()

            result = chain.invoke(
                {
                    "process_name": process_name,
                    "total_co2": total_co2,
                    "resources": ", ".join(resources) if resources else "N/A",
                    "catalogue": catalogue_text,
                }
            )

            # We expect a dict with 'matches' and 'sme_narrative'
            if isinstance(result, dict) and "matches" in result:
                return result
            
            # Fallback if structure is odd
            matches = []
            if isinstance(result, list):
                matches = result
            elif isinstance(result, dict):
                for key in ("results", "funding", "opportunities"):
                    if key in result and isinstance(result[key], list):
                        matches = result[key]
                        break
            
            return {
                "matches": matches,
                "sme_narrative": result.get("sme_narrative", "Consultez les opportunités ci-dessous.") if isinstance(result, dict) else "Consultez les opportunités ci-dessous."
            }

        except Exception as exc:
            logger.warning(
                "LLM call failed for process '%s': %s — falling back to rule-based matching.",
                process_name,
                exc,
            )
            return self._rule_based_match(process_name, resources)

    def _rule_based_match(
        self,
        process_name: str,
        resources: List[str],
    ) -> Dict[str, Any]:
        """
        Fallback keyword-based matching when the LLM is unavailable.

        Args:
            process_name: ProcessNode label.
            resources: Resource labels associated with the process.

        Returns:
            Dict containing 'matches' list and a 'sme_narrative' string.
        """
        combined_text = (process_name + " " + " ".join(resources)).lower()
        matches = []
        for scheme in FUNDING_CATALOGUE:
            hit_count = sum(
                1 for kw in scheme["keywords"] if kw.lower() in combined_text
            )
            if hit_count >= 2:
                score = min(0.4 + hit_count * 0.05, 0.75)
                matches.append(
                    {
                        "scheme_id": scheme["id"],
                        "confidence_score": round(score, 2),
                        "rationale": (
                            f"The process '{process_name}' uses resources "
                            f"({', '.join(resources[:3])}) that align with the "
                            f"eligibility criteria of {scheme['name']}. "
                            "Applying for this funding could reduce operational costs "
                            "and strengthen the company's ESG positioning."
                        ),
                    }
                )
        
        sorted_matches = sorted(matches, key=lambda x: x["confidence_score"], reverse=True)[:3]
        return {
            "matches": sorted_matches,
            "sme_narrative": "Nous avons trouvé des subventions basées sur vos procédés." if sorted_matches else "Aucune subvention évidente trouvée sans IA."
        }

    # ------------------------------------------------------------------
    # Graph injection
    # ------------------------------------------------------------------

    def _inject_funding_into_graph(
        self,
        graph_wrapper: Any,
        process_id: Any,
        opportunities: List[FundingOpportunity],
    ) -> None:
        """
        Append ``FundingNode``s and ``ELIGIBLE_FOR`` edges into the graph.

        This method is strictly non-destructive: it only adds new nodes and edges.
        It never modifies or removes existing graph structure.

        Args:
            graph_wrapper: The ``CarbonGraph`` instance for this tenant.
            process_id: String node ID of the source ``ProcessNode``.
            opportunities: List of matched ``FundingOpportunity`` objects.
        """
        g = graph_wrapper.graph

        for opp in opportunities:
            funding_node = FundingNode(
                id=uuid.UUID(bytes=uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"funding:{opp.id}:{process_id}"
                ).bytes),
                label=opp.name,
                agency=opp.agency,
                estimated_amount=opp.estimated_amount,
                confidence_score=opp.confidence_score,
                properties={
                    "funding_id": opp.id,
                    "eligibility_criteria": opp.eligibility_criteria,
                    "matched_process": opp.matched_process,
                },
                url=opp.url,
                deadline=opp.deadline,
                application_steps=opp.application_steps,
                collection_checklist=opp.collection_checklist,
            )

            edge = EligibleForEdge(
                source=process_id if isinstance(process_id, uuid.UUID) else (uuid.UUID(process_id) if isinstance(process_id, str) and self._is_uuid(process_id) else uuid.uuid4()),
                target=funding_node.id,
                confidence_score=opp.confidence_score,
                rationale=opp.rationale,
            )

            # Add node (idempotent: skip if already present)
            node_key = funding_node.id if g.has_node(funding_node.id) else str(funding_node.id)
            if not g.has_node(node_key):
                node_key = funding_node.id
                g.add_node(node_key, type="FundingNode", data=funding_node)

            # Add edge (idempotent: skip if already present)
            edge_source = process_id
            edge_target = node_key
            if not g.has_edge(edge_source, edge_target):
                g.add_edge(
                    edge_source,
                    edge_target,
                    type="ELIGIBLE_FOR",
                    **edge.model_dump(),
                )

            logger.info(
                "FundingAgent — injected FundingNode '%s' linked from process '%s'",
                opp.name,
                opp.matched_process,
            )

    @staticmethod
    def _is_uuid(value: str) -> bool:
        """Return True if ``value`` is a valid UUID string."""
        try:
            uuid.UUID(value)
            return True
        except ValueError:
            return False

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def run(self, state: AgentState) -> Dict[str, Any]:
        """
        Execute the funding scanner pipeline for the given agent state.

        Args:
            state: Current ``AgentState`` containing ``graph_id``, ``tenant_id``,
                and ``client_id``.

        Returns:
            Partial state update dict with ``funding_opportunities`` key containing
            a list of serialised ``FundingOpportunity`` dicts.
        """
        pm = get_progress_manager()

        graph_id = state.get("graph_id")
        if not graph_id:
            logger.warning("FundingAgent: no graph_id in state. Skipping.")
            return {"funding_opportunities": []}

        tenant_id = state.get("tenant_id", "default")
        client_id = state.get("client_id", "default")
        gm = GraphManager.get_instance()
        force_recalculate = state.get("force_recalculate", False)

        if not gm.has_graph_for_tenant(tenant_id, client_id, graph_id):
            logger.warning(
                "FundingAgent: graph %s not found for tenant %s/%s. Skipping.",
                graph_id, tenant_id, client_id,
            )
            return {"funding_opportunities": []}

        graph_wrapper = gm.get_graph_for_tenant(tenant_id, client_id, graph_id)

        # Handle force_recalculate logic by wiping existing funding nodes
        if force_recalculate:
            g = graph_wrapper.graph
            funding_nodes = [n for n, attr in g.nodes(data=True) if attr.get("type", "") == "FundingNode"]
            # Remove EligibleFor edges
            eligible_edges = [(u, v) for u, v, attr in g.edges(data=True) if attr.get("type", "") == "ELIGIBLE_FOR"]
            g.remove_edges_from(eligible_edges)
            g.remove_nodes_from(funding_nodes)
            logger.info("FundingAgent: Wiped %d existing FundingNodes due to force_recalculate.", len(funding_nodes))
        else:
            # Idempotency check
            existing_funding = [n for n, attr in graph_wrapper.graph.nodes(data=True) if attr.get("type") == "FundingNode"]
            if existing_funding:
                logger.info("FundingAgent: existing funding opportunities found in graph. Skipping execution.")
                return {} # Do not overwrite the current state

        # --- Step 1: Find hotspots ---
        pm.think("Identifying top carbon hotspots in the graph...")
        process_emissions = self._get_process_emissions(graph_wrapper)

        if not process_emissions:
            logger.info("FundingAgent: no ProcessNodes with emissions found.")
            return {"funding_opportunities": [], "sme_narrative": None, "force_recalculate": False}

        hotspots = process_emissions[: self.TOP_N_HOTSPOTS]
        pm.think(
            f"Top {len(hotspots)} hotspot(s): "
            + ", ".join(f"{h[1]} ({h[2]:.1f} kgCO2e)" for h in hotspots)
        )

        # --- Step 2: LLM matching + graph injection ---
        all_opportunities: List[FundingOpportunity] = []
        seen_scheme_ids: set = set()
        sme_narrative: Optional[str] = None

        for idx, (process_id, process_label, total_co2, resources) in enumerate(hotspots):
            pm.think(f"Matching funding for '{process_label}' ({total_co2:.1f} kgCO2e)...")

            llm_result = self._call_llm(process_label, total_co2, resources)
            raw_matches = llm_result.get("matches", [])
            
            # Save the narrative from the #1 hotspot
            if idx == 0 and llm_result.get("sme_narrative"):
                sme_narrative = llm_result.get("sme_narrative")

            process_opportunities: List[FundingOpportunity] = []
            for match in raw_matches:
                scheme_id = match.get("scheme_id", "")
                scheme_def = next(
                    (s for s in FUNDING_CATALOGUE if s["id"] == scheme_id), None
                )
                if not scheme_def:
                    logger.debug("FundingAgent: unknown scheme_id '%s' — skipping.", scheme_id)
                    continue

                # De-duplicate across hotspots (same scheme can match multiple processes)
                dedup_key = f"{scheme_id}:{process_id}"
                if dedup_key in seen_scheme_ids:
                    continue
                seen_scheme_ids.add(dedup_key)

                try:
                    opp = FundingOpportunity(
                        id=scheme_id,
                        name=scheme_def["name"],
                        agency=scheme_def["agency"],
                        estimated_amount=scheme_def.get("estimated_amount"),
                        eligibility_criteria=scheme_def["eligibility_criteria"],
                        rationale=match.get("rationale", "No rationale provided."),
                        confidence_score=float(match.get("confidence_score", 0.5)),
                        matched_process=process_label,
                        url=scheme_def.get("url"),
                        deadline=scheme_def.get("deadline"),
                        application_steps=scheme_def.get("application_steps"),
                        collection_checklist=scheme_def.get("collection_checklist"),
                    )
                    process_opportunities.append(opp)
                except Exception as exc:
                    logger.warning(
                        "FundingAgent: failed to build FundingOpportunity for %s: %s",
                        scheme_id, exc,
                    )

            # Inject into graph
            if process_opportunities:
                self._inject_funding_into_graph(
                    graph_wrapper, process_id, process_opportunities
                )
                all_opportunities.extend(process_opportunities)

        logger.info(
            "FundingAgent complete — %d opportunit%s identified across %d hotspot(s).",
            len(all_opportunities),
            "y" if len(all_opportunities) == 1 else "ies",
            len(hotspots),
        )

        return {
            "funding_opportunities": [opp.model_dump() for opp in all_opportunities],
            "sme_narrative": sme_narrative,
            "force_recalculate": False
        }


def run_funding_agent(state: AgentState) -> Dict[str, Any]:
    """
    LangGraph-compatible wrapper for ``FundingAgent``.

    Args:
        state: Current ``AgentState``.

    Returns:
        Partial state update with ``funding_opportunities``.
    """
    from src.core.config import settings

    agent = FundingAgent(
        project_id=settings.PROJECT_ID,
        location=settings.LOCATION,
    )
    return agent.run(state)
