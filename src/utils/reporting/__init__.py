"""
Reporting utilities for DecarbonAI — Priority 5.

Provides the PDF compliance report generation engine.
Entry point: ``generate_compliance_report(graph_data, tenant_branding) -> bytes``
"""
from .pdf_generator import generate_compliance_report

__all__ = ["generate_compliance_report"]
