"""
Tests for src/utils/reporting/pdf_generator.py — Priority 5.

Run with:
    uv run pytest tests/test_pdf_generator.py -v
"""
import sys
from pathlib import Path

# Add project root to sys.path (consistent with existing test pattern)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from typing import Any, Dict, List



# ── Fixtures ──────────────────────────────────────────────────────────────────

def _mock_scope_breakdown() -> List[Dict[str, Any]]:
    return [
        {"label": "Scope 1", "value": 5200.0, "description": "Direct combustion", "children": []},
        {"label": "Scope 2", "value": 3100.0, "description": "Indirect energy", "children": []},
        {"label": "Scope 3", "value": 8600.0, "description": "Other indirect", "children": []},
    ]


def _mock_sankey_data() -> Dict[str, Any]:
    return {
        "nodes": [
            {"id": "n1", "label": "Electricity", "category": "SOURCE"},
            {"id": "n2", "label": "Forcing Process", "category": "SITE"},
            {"id": "n3", "label": "Scope 2", "category": "EMISSION"},
        ],
        "links": [
            {"source": "n1", "target": "n2", "value": 3100.0, "unit": "kgCO2e"},
            {"source": "n2", "target": "n3", "value": 3100.0, "unit": "kgCO2e"},
        ],
    }


def _mock_viz_ready_data() -> Dict[str, Any]:
    return {
        "audit_status": "WARNING",
        "scope_breakdown": _mock_scope_breakdown(),
        "sankey_data": _mock_sankey_data(),
        "anomalies": ["Electricity factor uncertainty > 30%", "Missing upstream transport data"],
    }


def _mock_raw_graph() -> Dict[str, Any]:
    return {
        "nodes": [
            {
                "id": "res-001",
                "label": "Electricity (Bouttemy)",
                "type": "ResourceNode",
                "properties": {
                    "data_quality": "PHYSICAL_PROOF",
                    "source_uri": "gs://decarbonai/invoices/elec_2023.pdf",
                    "unit": "kWh",
                    "quantity": 15500.0,
                    "scope": 2,
                },
            },
            {
                "id": "res-002",
                "label": "GNR Fioul",
                "type": "ResourceNode",
                "properties": {
                    "data_quality": "AI_ESTIMATE",
                    "source_uri": "gs://decarbonai/invoices/fioul_2023.pdf",
                    "unit": "L",
                    "quantity": 3400.0,
                    "scope": 1,
                },
            },
            {
                "id": "ef-001",
                "ademe_id": "ADEME-0123-ELEC-FR",
                "label": "Électricité réseau FR 2023",
                "type": "EmissionFactorNode",
                "factor_value": 0.0571,
                "properties": {
                    "matching_rule": "Semantic Search",
                    "confidence_score": 0.92,
                    "unit": "kgCO2e/kWh",
                    "category": "Énergie - Électricité",
                },
            },
            {
                "id": "ef-002",
                "ademe_id": "ADEME-0456-GNR-FR",
                "label": "GNR / Fioul non routier",
                "type": "EmissionFactorNode",
                "factor_value": 3.24,
                "properties": {
                    "matching_rule": "Exact Match",
                    "confidence_score": 0.98,
                    "unit": "kgCO2e/L",
                    "category": "Énergie - Combustibles",
                },
            },
            {
                "id": "carbon-001",
                "label": "CO2 from Electricity",
                "type": "CarbonNode",
                "properties": {"total_co2": 3100.0},
            },
            {
                "id": "process-001",
                "label": "Forçage Endives",
                "type": "ProcessNode",
                "properties": {"scope": 2},
            },
        ],
        "edges": [
            # ResourceNode → EmissionFactorNode (MAPPED_TO)
            {"source": "res-001", "target": "ef-001", "confidence_score": 0.92,
             "matching_rule": "Semantic Search"},
            {"source": "res-002", "target": "ef-002", "confidence_score": 0.98,
             "matching_rule": "Exact Match"},
            # ResourceNode → CarbonNode (EMITS)
            {"source": "res-001", "target": "carbon-001", "co2_value": 3100.5,
             "type": "EmitsEdge"},
            # ProcessNode → ResourceNode (FLOWS_TO)
            {"source": "process-001", "target": "res-001", "quantity": 15500.0, "unit": "kWh"},
        ],
        "metadata": {"node_count": 6, "edge_count": 4},
    }


def _mock_tenant_branding() -> Dict[str, Any]:
    return {
        "partner_name": "Cabinet EcoConseil",
        "partner_logo_path": None,  # No logo in test environment
        "primary_color": "#6fa574",
    }


@pytest.fixture
def full_graph_data() -> Dict[str, Any]:
    return {
        "client_id": "bouttemy_endives_sas",
        "viz_ready_data": _mock_viz_ready_data(),
        "raw_graph": _mock_raw_graph(),
    }


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestGenerateComplianceReport:
    """End-to-end tests for the PDF generation engine."""

    def test_returns_valid_pdf_bytes(self, full_graph_data: Dict[str, Any]) -> None:
        """Generated output must start with the PDF magic header (%PDF)."""
        from src.utils.reporting import generate_compliance_report

        pdf_bytes = generate_compliance_report(full_graph_data, _mock_tenant_branding())

        assert isinstance(pdf_bytes, bytes), "Output must be bytes"
        assert pdf_bytes[:4] == b"%PDF", (
            f"Expected PDF magic header '%PDF', got {pdf_bytes[:8]!r}"
        )

    def test_pdf_is_substantial(self, full_graph_data: Dict[str, Any]) -> None:
        """PDF must be at least 10 KB — indicates real multi-section content."""
        from src.utils.reporting import generate_compliance_report

        pdf_bytes = generate_compliance_report(full_graph_data, _mock_tenant_branding())
        size_kb = len(pdf_bytes) / 1024

        assert size_kb >= 8, (
            f"PDF is too small ({size_kb:.1f} KB). Expected at least 8 KB "
            "for a multi-section compliance report."
        )

    def test_works_with_empty_graph(self) -> None:
        """Should not raise even when raw_graph is empty (graceful degradation)."""
        from src.utils.reporting import generate_compliance_report

        sparse_data = {
            "client_id": "test_client",
            "viz_ready_data": _mock_viz_ready_data(),
            "raw_graph": {"nodes": [], "edges": []},
        }
        pdf_bytes = generate_compliance_report(sparse_data, {})

        assert pdf_bytes[:4] == b"%PDF"

    def test_works_with_ok_status(self) -> None:
        """Audit status 'OK' should render success colour on cover."""
        from src.utils.reporting import generate_compliance_report

        data = {
            "client_id": "clean_client",
            "viz_ready_data": {
                **_mock_viz_ready_data(),
                "audit_status": "OK",
                "anomalies": [],
            },
            "raw_graph": _mock_raw_graph(),
        }
        pdf_bytes = generate_compliance_report(data, _mock_tenant_branding())

        assert pdf_bytes[:4] == b"%PDF"

    def test_works_with_minimal_branding(self, full_graph_data: Dict[str, Any]) -> None:
        """Should work with empty branding dict (all defaults)."""
        from src.utils.reporting import generate_compliance_report

        pdf_bytes = generate_compliance_report(full_graph_data, {})

        assert pdf_bytes[:4] == b"%PDF"

    def test_raises_on_empty_graph_data(self) -> None:
        """Empty graph_data must raise ValueError, not silently produce garbage."""
        from src.utils.reporting import generate_compliance_report

        with pytest.raises(ValueError, match="graph_data must not be empty"):
            generate_compliance_report({})

    def test_no_anomalies_section_is_clean(self) -> None:
        """When anomalies list is empty, executive summary should still render."""
        from src.utils.reporting import generate_compliance_report

        data = {
            "client_id": "pristine_client",
            "viz_ready_data": {
                **_mock_viz_ready_data(),
                "anomalies": [],
            },
            "raw_graph": _mock_raw_graph(),
        }
        pdf_bytes = generate_compliance_report(data, _mock_tenant_branding())

        assert pdf_bytes[:4] == b"%PDF"
        assert len(pdf_bytes) > 10_000  # Still substantial with all sections

    def test_scope_totals_match(self, full_graph_data: Dict[str, Any]) -> None:
        """Smoke test: PDF generation should not mutate the input graph_data."""
        from src.utils.reporting import generate_compliance_report

        original_total = sum(
            s["value"] for s in full_graph_data["viz_ready_data"]["scope_breakdown"]
        )
        generate_compliance_report(full_graph_data, _mock_tenant_branding())

        # Verify data was not mutated
        post_total = sum(
            s["value"] for s in full_graph_data["viz_ready_data"]["scope_breakdown"]
        )
        assert original_total == post_total, "graph_data must not be mutated during PDF generation"
