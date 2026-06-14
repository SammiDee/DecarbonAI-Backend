"""Deterministic fixtures for the Bouttemy endives demo scenario.

Why this module exists
----------------------
The production ingestion path classifies PDF invoices and extracts physical
quantities with an LLM (Gemini vision), which is non-deterministic: the same
invoice can be typed PURCHASE on one run and SALES on the next, and quantities
can drift. For a reproducible thesis/demo bilan we pin, for the seven known
Bouttemy documents only:

  * the physical proofs that drive the CERTIFIED carbon bilan
      - TotalEnergies : 1035 L of GNR (Scope 1)
      - EDF           : 6000 kWh electricity (Scope 2)
      - Veolia        : 500 m³ water (Scope 3)
  * the production volume (VEN-26-001: 200 t of endives) used as the
    functional unit for carbon intensity.

The FEC ledger is treated strictly as a cross-check: its monetary lines are
never turned into physical quantities here. Expense lines that have no measured
physical quantity (seeds, fertiliser, the ETA sub-contracting service) are
flagged MISSING so they surface in the Validation Queue rather than being
fabricated into emissions.

This module is only consulted when ``DECARBON_DEMO=bouttemy``. With the flag
unset, the production LLM path runs unchanged.
"""
from __future__ import annotations

import os
from typing import Any, Dict, Optional

from src.domain.models import PhysicalDocument, SalesFlow

DEMO_FLAG_ENV = "DECARBON_DEMO"
DEMO_NAME = "bouttemy"

# Marker written onto a resource that represents a documented expense with no
# measured physical quantity. The auditor refuses to compute an emission for it
# and lists it as a missing-data item instead.
MISSING_QUALITY = "MISSING_PHYSICAL_QUANTITY"


def enabled() -> bool:
    """True when the Bouttemy deterministic demo mode is active."""
    return os.environ.get(DEMO_FLAG_ENV, "").strip().lower() == DEMO_NAME


# ---------------------------------------------------------------------------
# PDF extraction fixtures (keyed by file basename prefix)
# ---------------------------------------------------------------------------
# Each entry returns the same shape as IngestionAgent._process_pdf:
#   {"physical_documents": [...]} and/or {"sales": [...]}.
# Purchase invoices without a usable physical quantity (seeds, fertiliser,
# service) intentionally produce NO physical document: they are represented by
# their FEC line and flagged MISSING during modelling.

def _physical_doc(uri: str, doc_type: str, supplier: str, label: str,
                  quantity: float, unit: str, amount_eur: float) -> PhysicalDocument:
    return PhysicalDocument(
        origin_file_uri=uri,
        document_type=doc_type,
        site_name="Exploitation Bouttemy",
        supplier_name=supplier,        # must match the FEC supplier for reconciliation
        resource_label=label,
        quantity=quantity,
        unit=unit,
        amount_eur=amount_eur,
    )


def demo_pdf_extraction(resource_uri: str) -> Optional[Dict[str, Any]]:
    """Deterministic extraction for the known Bouttemy PDFs.

    Returns the extraction dict for a recognised demo document (possibly empty
    when the document has no usable physical quantity), or ``None`` when the
    file is not part of the demo set so the caller falls back to the LLM path.
    """
    # Substring match on the upper-cased basename so it works both for the raw
    # demo filenames (EDF_01-06-2026_0.2.pdf) and for uploads that the API
    # prefixes with a UUID (<uuid>_EDF_01-06-2026_0.2.pdf).
    name = os.path.basename(resource_uri).upper()

    # Sales invoice (checked before VEOLIA: distinct tokens, but explicit order).
    if "VEN-26-001" in name:
        return {"sales": [
            SalesFlow(
                origin_file_uri=resource_uri,
                product_name="Récolte racines d'endives",
                quantity=200.0,
                unit="Tonnes",
                revenue=40000.0,
                destination="Coopérative Leroux",
            )
        ]}

    # Purchase invoices without a measured physical quantity: no physical proof
    # (recognised, but intentionally empty -> handled as MISSING via the FEC).
    if any(tok in name for tok in ("ACH-26-001", "ACH-26-002", "ACH-26-003")):
        return {}

    # Energy / water / fuel: the physical proofs that drive the certified bilan.
    if "EDF" in name:
        return {"physical_documents": [
            _physical_doc(resource_uri, "ENERGY_BILL", "EDF Entreprises",
                          "Électricité", 6000.0, "kWh", 1200.0)
        ]}
    if "VEOLIA" in name:
        return {"physical_documents": [
            _physical_doc(resource_uri, "WATER_BILL", "Veolia Eau",
                          "Eau", 500.0, "m³", 850.0)
        ]}
    if "TOTAL" in name:
        return {"physical_documents": [
            _physical_doc(resource_uri, "ENERGY_BILL", "Total Energies",
                          "Gazole", 1035.0, "L", 1500.0)
        ]}

    return None


# ---------------------------------------------------------------------------
# FEC classification fixtures (keyed by accounting account code)
# ---------------------------------------------------------------------------
# Only the expense lines that are NOT reconciled with a physical proof reach
# the modeller's classifier. Those are the documented-but-unmeasured inputs:
# seeds, fertiliser and the sub-contracting service. They are flagged MISSING
# so they are never fabricated into physical emissions (e.g. a service must not
# become diesel).

_FEC_CLASSIFICATIONS: Dict[str, Dict[str, Any]] = {
    "601100": {  # Achats semences
        "physical_resource": "Semences d'endives",
        "scope": 3,
        "abc_post": "Post 1 - Intrants (Engrais et Phytosanitaires)",
        "target_process": "Culture Amont",
        "data_quality": MISSING_QUALITY,
    },
    "602100": {  # Achats engrais
        "physical_resource": "Engrais NPK",
        "scope": 3,
        "abc_post": "Post 1 - Intrants (Engrais et Phytosanitaires)",
        "target_process": "Culture Amont",
        "data_quality": MISSING_QUALITY,
    },
    "611000": {  # Sous-traitance (prestation d'arrachage = service, NOT fuel)
        "physical_resource": "Prestation d'arrachage (sous-traitance)",
        "scope": 3,
        "abc_post": "Post 12 - Achats de services (Services généraux)",
        "target_process": "Frais Généraux & Structure",
        "data_quality": MISSING_QUALITY,
    },
}


def demo_classify_transaction(account_code: Optional[str],
                              label: Optional[str]) -> Optional[Dict[str, Any]]:
    """Deterministic classification for unreconciled demo expense lines.

    Returns a classification dict (mirroring the LLM classifier's output, plus a
    ``data_quality`` hint) for a known demo expense, or ``None`` to defer to the
    production classifier.
    """
    if account_code and account_code in _FEC_CLASSIFICATIONS:
        return dict(_FEC_CLASSIFICATIONS[account_code])
    return None
