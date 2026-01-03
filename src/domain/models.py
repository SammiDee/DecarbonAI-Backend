from datetime import datetime
from typing import Optional, Literal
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
    """
    product: str = Field(description="Produit vendu")
    quantity_tonnes: float = Field(description="Quantité en tonnes")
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
