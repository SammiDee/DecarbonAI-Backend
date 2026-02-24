from datetime import datetime
from typing import Optional, Literal, List
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class BaseIngestedData(BaseModel):
    """
    Classe de base pour toute donnée brute ingérée dans le système.
    """
    model_config = ConfigDict(frozen=True)

    origin_file_uri: str = Field(description="URI GCS du fichier source")
    ingestion_date: datetime = Field(default_factory=datetime.now, description="Date d'ingestion système")
    status: str = Field(default="PENDING", description="Statut de traitement (PENDING, PROCESSED, ERROR)")


class LedgerTransaction(BaseIngestedData):
    """
    Ligne comptable issue du Grand Livre (GL).
    """
    row_index: int = Field(description="Numéro de la ligne dans le fichier original")
    date: datetime = Field(description="Date de la transaction")
    label: str = Field(description="Libellé de l'écriture")
    amount: float = Field(description="Montant")
    currency: str = Field(default="EUR", description="Devise")
    supplier_name: Optional[str] = Field(default=None, description="Nom du fournisseur (si disponible)")
    account_code: Optional[str] = Field(default=None, description="Compte comptable")


class PhysicalDocument(BaseIngestedData):
    """
    Document prouvant un flux physique (Facture Énergie, Bon de Livraison, etc.).
    Remplace l'ancien EnergyBill pour être plus générique.
    """
    document_type: str = Field(description="Type: ENERGY_BILL, DELIVERY_NOTE, etc.")
    site_name: Optional[str] = Field(default="Main Site", description="Nom du site concerné")
    supplier_name: Optional[str] = Field(default=None, description="Nom du fournisseur")
    
    # Generic Quantity
    resource_label: str = Field(description="Nom de la ressource (ex: Elec, Carton)")
    quantity: float = Field(description="Quantité physique")
    unit: str = Field(description="Unité physique (kWh, Tonnes, kg, L)")
    
    # Financial linkage
    amount_eur: Optional[float] = Field(default=None, description="Montant (si dispo sur le doc)")
    period_start: Optional[datetime] = Field(default=None)
    period_end: Optional[datetime] = Field(default=None)


class AgriculturalSurface(BaseIngestedData):
    """
    Donnée parcellaire issue de la PAC ou de fichiers terrains.
    """
    parcel_id: Optional[str] = Field(default=None, description="Identifiant parcelle")
    crop_type: str = Field(description="Type de culture (ex: Blé, Maïs)")
    surface_ha: float = Field(description="Surface en Hectares")


class SalesFlow(BaseIngestedData):
    """
    Flux de vente pour le calcul du transport aval.
    Represents the Functional Unit (production volume).
    """
    product_name: str = Field(description="Produit vendu (Product name)")
    quantity: float = Field(description="Quantité (Quantity produced)")
    unit: str = Field(default="Tonnes", description="Unité physique (e.g., Tonnes, L, kg)")
    revenue: Optional[float] = Field(default=None, description="Revenue in EUR")
    destination: Optional[str] = Field(default=None, description="Destination (Ville/Pays)")


class EmissionFactor(BaseModel):
    """
    Représente une ligne propre de la base de données Carbone ADEME.
    Utilisé par le MapperAgent pour calculer l'impact.
    """
    model_config = ConfigDict(frozen=True)

    id: str = Field(description="Mappé depuis 'Identifiant de l'élément'")
    name: str = Field(description="Concaténation de 'Nom base français' + 'Nom attribut français'")
    unit: str = Field(description="Mappé depuis 'Unité français'")
    category_path: str = Field(description="Mappé depuis 'Code de la catégorie' (Hiérarchie)")
    tags: Optional[str] = Field(default=None, description="Mappé depuis 'Tags français'")
    factor_value: float = Field(description="Mappé depuis 'Total poste non décomposé' (kgCO2e/Unité)")
    uncertainty: float = Field(default=0.0, description="Mappé depuis 'Incertitude'. Vaut 0.0 si inconnu.")
    source_db: str = Field(default="ADEME Base Carbone")

    @field_validator('uncertainty', mode='before')
    @classmethod
    def set_default_uncertainty(cls, v):
        """Si l'incertitude est None ou vide, on force à 0.0."""
        if v is None:
            return 0.0
        return v


class FundingOpportunity(BaseModel):
    """
    Represents a public funding scheme matched to a carbon hotspot.

    These objects are produced by the FundingAgent and stored in the
    AgentState's ``funding_opportunities`` list.  They are also reflected
    as ``FundingNode`` entities in the Knowledge Graph.

    Attributes:
        id: Stable identifier for the funding scheme (e.g. ``\"CEE_IND_UT_117\"``).
        name: Human-readable name (e.g. ``"CEE IND-UT-117 – Moteurs industriels"``).
        agency: Funding body name (e.g. ``"ADEME"``, ``"Bpifrance"``).
        estimated_amount: Free-text range (e.g. ``"Up to €50,000"``) or ``None``.
        eligibility_criteria: Short description of eligibility conditions.
        rationale: LLM-generated explanation bridging the carbon hotspot to the
            business case for applying (cost savings, compliance, ESG reputation).
        confidence_score: Matching confidence from 0.0 (no match) to 1.0 (perfect).
        matched_process: Label of the ``ProcessNode`` that triggered this match.
    """
    id: str = Field(description="Stable scheme identifier, e.g. 'CEE_IND_UT_117'")
    name: str = Field(description="Human-readable funding scheme name")
    agency: str = Field(description="Funding body (ADEME, Bpifrance, CEE obligés...)")
    estimated_amount: Optional[str] = Field(
        default=None, description="Indicative funding range, free text"
    )
    eligibility_criteria: str = Field(
        description="Brief eligibility conditions summary"
    )
    rationale: str = Field(
        description="LLM rationale bridging carbon data to business strategy"
    )
    confidence_score: float = Field(
        ge=0.0, le=1.0, description="Matching confidence score (0-1)"
    )
    matched_process: Optional[str] = Field(
        default=None,
        description="Label of the ProcessNode that triggered this match",
    )
    url: Optional[str] = Field(
        default=None, description="Official programme URL"
    )
    deadline: Optional[str] = Field(
        default=None, description="Application deadline (ISO date string)"
    )
    application_steps: Optional[List[str]] = Field(
        default=None, description="List of steps to apply"
    )
    collection_checklist: Optional[List[str]] = Field(
        default=None, description="Data-collection checklist items for consultants"
    )



# ---------------------------------------------------------------------------
# PRIORITY 4 — ArchiMate-Inspired Modular Templating
# ---------------------------------------------------------------------------


class BlueprintProcess(BaseModel):
    """
    Defines a single carbon-accounting process step within a sector blueprint.

    This model is inspired by the ArchiMate *Business Process* element and
    describes the physical activities that a ModelerAgent must recognise and
    wire into the Knowledge Graph.

    Attributes:
        id: Stable, machine-readable key (e.g. ``"FORCAGE"``).
        label: Human-readable process name (e.g. ``"Forçage Hydroponique"``).
        description: Short explanation of what the process represents in the
            real world.
        expected_inputs: List of resource labels the LLM should look for as
            *inputs* to this process (e.g. ``["Électricité", "Gaz naturel"]``).
        expected_outputs: List of resource labels typically produced *by* this
            process (e.g. ``["Endives"]``).
        bilan_carbone_posts: Relevant Bilan Carbone® v8 emission category codes
            (e.g. ``["Post 2 - Énergie", "Post 3 - Énergie"]``).  These codes
            are used by the LLM to perform correct ABC methodology mapping.
        scope: Default GHG scope (1, 2, or 3) for resources entering this
            process.  The LLM may override this based on supplier context.
        keywords: Supplier or description keywords that strongly indicate a
            transaction should be classified to this process.  Used as hints
            in the LLM prompt.
    """

    id: str = Field(description="Stable machine-readable process key, e.g. 'FORCAGE'")
    label: str = Field(description="Human-readable process name for graph nodes")
    description: str = Field(
        description="Real-world explanation of what this process represents"
    )
    expected_inputs: List[str] = Field(
        default_factory=list,
        description="Resource labels expected as inputs to this process",
    )
    expected_outputs: List[str] = Field(
        default_factory=list,
        description="Resource labels produced by this process",
    )
    bilan_carbone_posts: List[str] = Field(
        default_factory=list,
        description="Bilan Carbone® v8 emission category strings for this process",
    )
    scope: int = Field(
        default=3,
        ge=1,
        le=3,
        description="Default GHG scope (1, 2 or 3) for resources entering this process",
    )
    keywords: List[str] = Field(
        default_factory=list,
        description="Supplier/description keywords hinting at this process",
    )


class SectorBlueprint(BaseModel):
    """
    Top-level sector blueprint consumed by the ModelerAgent at runtime.

    Each sector (agri-food, manufacturing, transport, …) is represented by
    exactly one JSON file under ``data/blueprints/``.  The ModelerAgent loads
    the appropriate file, validates it against this schema, and injects it into
    the LangGraph ``AgentState``.  From that point on, every LLM classification
    call uses this blueprint—and *only* this blueprint—as its reference context.

    Attributes:
        sector_id: Stable identifier matching the filename stem
            (e.g. ``"agri_food"``).
        sector_name: Human-readable sector name used in LLM prompts.
        description: Paragraph explaining the scope and boundaries of this
            sector definition.
        methodology: Carbon accounting methodology to apply
            (e.g. ``"Bilan Carbone® v8"``).
        processes: Ordered list of ``BlueprintProcess`` objects.
        bilan_carbone_version: Specific BC® version string included in each
            LLM prompt to ensure strict methodological alignment.
        default_fallback_process_id: Process ``id`` to use when the LLM cannot
            assign a transaction to any other process.  Must exist in
            ``processes``.
    """

    sector_id: str = Field(
        description="Stable snake_case identifier, matches the JSON filename stem"
    )
    sector_name: str = Field(
        description="Human-readable sector name for use in LLM prompts and reports"
    )
    description: str = Field(description="Scope and boundaries of this sector blueprint")
    methodology: str = Field(
        default="Bilan Carbone® v8",
        description="Carbon-accounting methodology applied by this blueprint",
    )
    bilan_carbone_version: str = Field(
        default="v8",
        description="Bilan Carbone® version string injected verbatim into LLM prompts",
    )
    processes: List[BlueprintProcess] = Field(
        description="Ordered list of process definitions for this sector"
    )
    default_fallback_process_id: str = Field(
        description="Process id to use when no other process matches a transaction"
    )
