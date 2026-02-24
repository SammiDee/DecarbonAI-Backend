"""
PDF Compliance Report Generator for DecarbonAI — Priority 5.

Generates structured, audit-ready PDF reports compatible with:
- Bilan Carbone® v8 (ABC methodology)
- ISO 14064 (GHG accounting)

The report is designed for consulting partners and includes mandatory
traceability data linking every carbon result back to its source
document and emission factor, as required by auditors.

Usage:
    from src.utils.reporting import generate_compliance_report

    pdf_bytes = generate_compliance_report(graph_data, tenant_branding)

Dependencies:
    - ReportLab (already in pyproject.toml as reportlab>=4.4.7)
"""
import io
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Colour palette — mirrors "Forest & Beige" design system in the frontend.
# ---------------------------------------------------------------------------
_FOREST_GREEN = colors.HexColor("#6fa574")
_LIGHT_GREEN = colors.HexColor("#d4e8d5")
_BEIGE = colors.HexColor("#cec9b3")
_DARK_SLATE = colors.HexColor("#1e293b")
_MEDIUM_SLATE = colors.HexColor("#475569")
_LIGHT_SLATE = colors.HexColor("#f1f5f9")
_WHITE = colors.white
_RED = colors.HexColor("#dc2626")
_AMBER = colors.HexColor("#d97706")


# ---------------------------------------------------------------------------
# Audit status → human-readable French labels (Bug fix: cover was showing raw enum)
# ---------------------------------------------------------------------------
_AUDIT_STATUS_LABELS: Dict[str, str] = {
    "OK":      "✅ Conforme — données de haute qualité",
    "WARNING": "⚠️ Attention — certaines données nécessitent validation",
    "ERROR":   "❌ Non-conforme — données critiques manquantes",
    "CONFORME":       "✅ Conforme — données de haute qualité",
    "NON_CONFORME":   "❌ Non-conforme — données critiques manquantes",
}


# ---------------------------------------------------------------------------
# Data Quality colours (mirrors viz_schemas.py quality levels)
# ---------------------------------------------------------------------------
_QUALITY_COLORS: Dict[str, colors.HexColor] = {
    "PHYSICAL_PROOF": colors.HexColor("#16a34a"),
    "USER_INPUT": colors.HexColor("#2563eb"),
    "AI_ESTIMATE": colors.HexColor("#d97706"),
    "BENCHMARK": colors.HexColor("#9333ea"),
    "MONETARY_ESTIMATE": colors.HexColor("#f97316"),
    "MISSING": colors.HexColor("#dc2626"),
}


# ---------------------------------------------------------------------------
# Style helpers
# ---------------------------------------------------------------------------

def _build_styles() -> Dict[str, ParagraphStyle]:
    """Build the DecarbonAI report paragraph style library."""
    base = getSampleStyleSheet()

    return {
        "title": ParagraphStyle(
            "DTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=28,
            textColor=_WHITE,
            alignment=TA_CENTER,
            spaceAfter=8,
        ),
        "subtitle": ParagraphStyle(
            "DSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=13,
            textColor=_BEIGE,
            alignment=TA_CENTER,
            spaceAfter=4,
        ),
        "section_header": ParagraphStyle(
            "DSectionHeader",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=14,
            textColor=_WHITE,
            backColor=_FOREST_GREEN,
            alignment=TA_LEFT,
            spaceBefore=14,
            spaceAfter=8,
            leftIndent=-0.5 * cm,
            rightIndent=-0.5 * cm,
            leading=22,
        ),
        "subsection": ParagraphStyle(
            "DSubsection",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            textColor=_DARK_SLATE,
            spaceBefore=8,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "DBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            textColor=_MEDIUM_SLATE,
            leading=14,
            spaceAfter=4,
        ),
        "table_header": ParagraphStyle(
            "DTableHeader",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            textColor=_WHITE,
            alignment=TA_LEFT,
        ),
        "body_bold": ParagraphStyle(
            "DBodyBold",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            textColor=_DARK_SLATE,
            leading=14,
        ),
        "caption": ParagraphStyle(
            "DCaption",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8,
            textColor=_MEDIUM_SLATE,
            alignment=TA_CENTER,
            spaceAfter=8,
        ),
        "footer": ParagraphStyle(
            "DFooter",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7,
            textColor=_MEDIUM_SLATE,
            alignment=TA_CENTER,
        ),
        "kpi_value": ParagraphStyle(
            "DKPIValue",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=22,
            textColor=_FOREST_GREEN,
            alignment=TA_CENTER,
        ),
        "kpi_label": ParagraphStyle(
            "DKPILabel",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            textColor=_MEDIUM_SLATE,
            alignment=TA_CENTER,
        ),
    }


def _section_header(text: str, styles: Dict) -> List:
    """Return a visually prominent section header block."""
    return [
        Spacer(1, 0.3 * cm),
        Paragraph(f"  {text}", styles["section_header"]),
        Spacer(1, 0.2 * cm),
    ]


def _divider() -> HRFlowable:
    return HRFlowable(width="100%", thickness=1, color=_BEIGE, spaceAfter=8)


# ---------------------------------------------------------------------------
# Table style helpers
# ---------------------------------------------------------------------------

def _generic_table_style(
    header_bg: colors.HexColor = _FOREST_GREEN,
    stripe_bg: colors.HexColor = _LIGHT_SLATE,
) -> TableStyle:
    return TableStyle([
        # Header row
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), _WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        # Body rows
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_WHITE, stripe_bg]),
        ("TEXTCOLOR", (0, 1), (-1, -1), _MEDIUM_SLATE),
        ("TOPPADDING", (0, 1), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
        # Grid
        ("GRID", (0, 0), (-1, -1), 0.4, _BEIGE),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ])


# ---------------------------------------------------------------------------
# Page-number footer callback
# ---------------------------------------------------------------------------

def _add_page_number(canvas_obj, doc):
    """Draw page number + confidentiality notice at the bottom of each page."""
    canvas_obj.saveState()
    canvas_obj.setFont("Helvetica", 7)
    canvas_obj.setFillColor(_MEDIUM_SLATE)
    page_num_text = f"Page {canvas_obj.getPageNumber()}"
    canvas_obj.drawRightString(A4[0] - 1.5 * cm, 1.0 * cm, page_num_text)
    canvas_obj.drawString(
        1.5 * cm,
        1.0 * cm,
        "CONFIDENTIEL — Rapport généré par DecarbonAI | Propulsé par Bilan Carbone® v8 / ISO 14064",
    )
    canvas_obj.restoreState()


# ---------------------------------------------------------------------------
# Section builders
# ---------------------------------------------------------------------------

def _build_cover_page(
    elements: List,
    styles: Dict,
    tenant_branding: Dict[str, Any],
    client_name: str,
    audit_status: str,
    report_date: str,
    total_co2_tonnes: float,
) -> None:
    """
    Build a full-page branded cover.

    Args:
        elements: Flowable list to append to.
        styles: Style dictionary.
        tenant_branding: White-label config with partner_name, primary_color, partner_logo_path.
        client_name: SME client identifier.
        audit_status: One of OK / WARNING / ERROR.
        report_date: ISO date string.
        total_co2_tonnes: Pre-computed total for the KPI badge.
    """
    # Background colour block (simulated via a large coloured table)
    status_color = {
        "OK": colors.HexColor("#16a34a"),
        "WARNING": _AMBER,
        "ERROR": _RED,
    }.get(audit_status, _AMBER)

    partner_name: str = tenant_branding.get("partner_name", "DecarbonAI Partner")
    logo_path: Optional[str] = tenant_branding.get("partner_logo_path")

    # Vertical spacer to push content toward centre
    elements.append(Spacer(1, 3 * cm))

    # Logo (if available)
    if logo_path:
        try:
            img = Image(logo_path, width=4 * cm, height=2 * cm)
            img.hAlign = "CENTER"
            elements.append(img)
            elements.append(Spacer(1, 0.5 * cm))
        except Exception as exc:
            logger.warning("Could not load partner logo '%s': %s", logo_path, exc)

    # Coloured header block
    header_table = Table(
        [[Paragraph(f"<b>{partner_name}</b>", styles["title"])]],
        colWidths=[17 * cm],
    )
    header_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), _FOREST_GREEN),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 20),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 20),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("ROUNDEDCORNERS", [8, 8, 8, 8]),
    ]))
    elements.append(header_table)
    elements.append(Spacer(1, 0.8 * cm))

    # Report title
    elements.append(Paragraph("Rapport de Bilan Carbone®", ParagraphStyle(
        "CoverTitle", fontName="Helvetica-Bold", fontSize=20,
        textColor=_DARK_SLATE, alignment=TA_CENTER, spaceAfter=6,
    )))
    elements.append(Paragraph("Conforme ISO 14064 – Bilan Carbone® v8", ParagraphStyle(
        "CoverSub", fontName="Helvetica-Oblique", fontSize=11,
        textColor=_MEDIUM_SLATE, alignment=TA_CENTER, spaceAfter=16,
    )))
    elements.append(_divider())
    elements.append(Spacer(1, 0.4 * cm))

    # Client + date metadata
    # Bug fix: translate raw enum string to human-readable French label
    status_label_display = _AUDIT_STATUS_LABELS.get(audit_status, audit_status)
    meta_data = [
        ["Client / Entité auditée", client_name],
        ["Date du rapport", report_date],
        ["Méthodologie", "Bilan Carbone® v8 (ABC) + ISO 14064"],
        ["Statut de l'audit", status_label_display],
    ]
    meta_table = Table(meta_data, colWidths=[6 * cm, 11 * cm])
    meta_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, 0), (0, -1), _DARK_SLATE),
        ("TEXTCOLOR", (1, 0), (1, -1), _MEDIUM_SLATE),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, _BEIGE),
        # Colour the status cell
        ("TEXTCOLOR", (1, 3), (1, 3), status_color),
        ("FONTNAME", (1, 3), (1, 3), "Helvetica-Bold"),
    ]))
    elements.append(meta_table)
    elements.append(Spacer(1, 1 * cm))

    # KPI badge
    kpi_table = Table(
        [
            [Paragraph(f"{total_co2_tonnes:,.1f}", styles["kpi_value"])],
            [Paragraph("tCO₂e — Bilan Carbone® total", styles["kpi_label"])],
        ],
        colWidths=[17 * cm],
    )
    kpi_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), _LIGHT_GREEN),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, 0), 14),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
        ("ROUNDEDCORNERS", [8, 8, 8, 8]),
    ]))
    elements.append(kpi_table)
    elements.append(PageBreak())


def _build_executive_summary(
    elements: List,
    styles: Dict,
    scope_breakdown: List[Dict[str, Any]],
    anomalies: List[str],
    audit_status: str,
    total_co2_kg: float,
) -> None:
    """Section 1 — Executive Summary."""
    elements.extend(_section_header("1. Résumé Exécutif", styles))

    total_t = total_co2_kg / 1000.0
    status_label = {
        "OK": "✅ Conforme — données de haute qualité",
        "WARNING": "⚠️ Attention — certaines données nécessitent validation",
        "ERROR": "❌ Non-conforme — données critiques manquantes",
    }.get(audit_status, audit_status)

    elements.append(Paragraph(
        f"Le bilan carbone total de l'entité auditée s'élève à <b>{total_t:,.2f} tCO₂e</b>. "
        f"Statut global de l'audit : <b>{status_label}</b>.",
        styles["body"],
    ))
    elements.append(Spacer(1, 0.4 * cm))

    # Scope breakdown table
    if scope_breakdown:
        elements.append(Paragraph("Décomposition par Scope (GHG Protocol)", styles["subsection"]))
        scope_data = [[
            "Scope", 
            Paragraph("Émissions (kgCO<sub>2</sub>e)", styles["table_header"]), 
            Paragraph("Émissions (tCO<sub>2</sub>e)", styles["table_header"]), 
            "Part (%)"
        ]]
        for item in scope_breakdown:
            val_kg = item.get("value", 0)
            val_t = val_kg / 1000.0
            pct = (val_kg / total_co2_kg * 100) if total_co2_kg > 0 else 0
            scope_data.append([
                item.get("label", ""),
                f"{val_kg:,.1f}",
                f"{val_t:,.2f}",
                f"{pct:.1f}%",
            ])
        # Totals row
        scope_data.append(["TOTAL", f"{total_co2_kg:,.1f}", f"{total_t:,.2f}", "100%"])

        scope_table = Table(scope_data, colWidths=[4 * cm, 4.5 * cm, 4.5 * cm, 4 * cm])
        style = _generic_table_style()
        # Bold total row
        style.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
        style.add("BACKGROUND", (0, -1), (-1, -1), _BEIGE)
        style.add("TEXTCOLOR", (0, -1), (-1, -1), _DARK_SLATE)
        scope_table.setStyle(style)
        elements.append(scope_table)
        elements.append(Spacer(1, 0.4 * cm))

    # Anomalies
    if anomalies:
        elements.append(Paragraph("Anomalies et points d'attention :", styles["subsection"]))
        for anomaly in anomalies:
            elements.append(Paragraph(f"• {anomaly}", styles["body"]))
    else:
        elements.append(Paragraph("✅ Aucune anomalie critique détectée.", styles["body"]))

    elements.append(PageBreak())


def _build_emissions_by_scope(
    elements: List,
    styles: Dict,
    calculated_flows: List[Dict[str, Any]],
) -> None:
    """Section 2 — Emissions by Scope & Category (detailed flow table)."""
    elements.extend(_section_header("2. Émissions par Scope et Catégorie", styles))
    elements.append(Paragraph(
        "Ce tableau présente l'ensemble des flux carbone calculés, organisés par Scope GHG Protocol "
        "et poste Bilan Carbone®. Chaque ligne correspond à un flux validé dans le Graphe de Connaissance.",
        styles["body"],
    ))
    elements.append(Spacer(1, 0.3 * cm))

    if not calculated_flows:
        elements.append(Paragraph(
            "⚠️ Aucun flux carbone calculé. Veuillez relancer l'analyse après import des données.",
            styles["body"],
        ))
        elements.append(PageBreak())
        return

    # Group by scope
    scope_groups: Dict[str, List] = {}
    for flow in calculated_flows:
        scope_key = f"Scope {flow.get('scope', 3)}"
        scope_groups.setdefault(scope_key, []).append(flow)

    for scope_label in sorted(scope_groups.keys()):
        flows = scope_groups[scope_label]
        elements.append(Paragraph(scope_label, styles["subsection"]))

        table_data = [[
            "Processus", 
            "Ressource / Poste", 
            "Catégorie", 
            Paragraph("kgCO<sub>2</sub>e", styles["table_header"])
        ]]
        for flow in flows:
            co2 = flow.get("computed_co2", flow.get("resource_carbon_impact", 0))
            table_data.append([
                flow.get("process", "—"),
                flow.get("resource_name", "—"),
                flow.get("category", flow.get("factor_category", "—")),
                f"{co2:,.2f}",
            ])

        scope_total = sum(
            f.get("computed_co2", f.get("resource_carbon_impact", 0)) for f in flows
        )
        table_data.append(["", "Sous-total", "", f"{scope_total:,.2f}"])

        tbl = Table(table_data, colWidths=[4 * cm, 5 * cm, 4 * cm, 4 * cm])
        style = _generic_table_style()
        style.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
        style.add("BACKGROUND", (0, -1), (-1, -1), _LIGHT_GREEN)
        tbl.setStyle(style)
        elements.append(tbl)
        elements.append(Spacer(1, 0.5 * cm))

    elements.append(PageBreak())


def _build_data_quality(
    elements: List,
    styles: Dict,
    graph_nodes: List[Dict[str, Any]],
    graph_edges: List[Dict[str, Any]],
) -> None:
    """Section 3 — Data Quality Breakdown."""
    elements.extend(_section_header("3. Évaluation de la Qualité des Données", styles))
    elements.append(Paragraph(
        "La qualité des données est classée selon cinq niveaux, conformément à la méthodologie "
        "Bilan Carbone® v8. Les données marquées AI_ESTIMATE ou BENCHMARK doivent être consolidées "
        "avec des preuves physiques pour une certification complète.",
        styles["body"],
    ))
    elements.append(Spacer(1, 0.3 * cm))

    # Quality level legend
    legend_data = [["Niveau", "Icône", "Incertitude", "Source typique"]]
    legend_rows = [
        ("PHYSICAL_PROOF", "✅", "5–10%", "Facture / BL uploadé"),
        ("USER_INPUT", "✏️", "15–20%", "Saisie validée par l'utilisateur"),
        ("AI_ESTIMATE", "🤖", "25–40%", "Estimation IA sur benchmark sectoriel"),
        ("BENCHMARK", "📊", "30–50%", "Ratio ADEME sectoriel"),
        ("MONETARY_ESTIMATE", "💶", "35–50%", "Conversion monétaire (€ → physique)"),
        ("MISSING", "❌", "100%", "Donnée absente"),
    ]
    for row in legend_rows:
        legend_data.append(list(row))

    legend_table = Table(legend_data, colWidths=[4.5 * cm, 2 * cm, 3 * cm, 7.5 * cm])
    legend_table.setStyle(_generic_table_style())
    elements.append(legend_table)
    elements.append(Spacer(1, 0.5 * cm))

    # Per-node quality breakdown from raw graph
    resource_nodes = [n for n in graph_nodes if n.get("type") == "ResourceNode"]
    if resource_nodes:
        elements.append(Paragraph("Détail par ressource :", styles["subsection"]))
        node_data = [["Ressource", "Qualité (source)", "Score Confiance"]]
        for node in resource_nodes:
            props = node.get("properties", {}) or {}
            # Bug fix: modeler stores quality under "quality" key, not "data_quality".
            # Try all known key variants before falling back to UNKNOWN.
            quality = (
                props.get("data_quality")
                or props.get("quality")
                or props.get("source")
                or "UNKNOWN"
            )
            confidence = "—"
            for edge in graph_edges:
                if str(edge.get("source")) == str(node.get("id")) and edge.get("type", "").endswith("MappedEdge"):
                    conf_val = edge.get("confidence_score") or edge.get("matching_confidence")
                    if conf_val is not None:
                        confidence = conf_val
                    break
            if isinstance(confidence, float):
                confidence = f"{confidence:.0%}"
            node_data.append([
                node.get("label", "—"),
                quality,
                str(confidence),
            ])

        node_table = Table(node_data, colWidths=[7 * cm, 6 * cm, 4 * cm])
        node_style = _generic_table_style()
        node_table.setStyle(node_style)
        elements.append(node_table)

    elements.append(PageBreak())


def _build_traceability_appendix(
    elements: List,
    styles: Dict,
    graph_nodes: List[Dict[str, Any]],
    graph_edges: List[Dict[str, Any]],
) -> None:
    """
    Section 4 — Mandatory Traceability Appendix.

    For every carbon node, lists:
    - Source document (GCS URI or local path)
    - Emission Factor ID (ADEME ademe_id)
    - Emission Factor matching rule + confidence score
    - Calculated kgCO2e value

    This section is required for ISO 14064 certification.
    """
    elements.extend(_section_header("4. Annexe de Traçabilité (Audit Trail)", styles))
    elements.append(Paragraph(
        "Cette annexe est <b>obligatoire</b> pour la certification ISO 14064. "
        "Chaque nœud carbone du Graphe de Connaissance est listé avec son document source, "
        "son facteur d'émission ADEME, et sa règle de calcul. "
        "Aucun chiffre n'est présenté sans traçabilité complète (Architecture 'No Orphan Calculations').",
        styles["body"],
    ))
    elements.append(Spacer(1, 0.4 * cm))

    # Build lookup dictionaries
    nodes_by_id: Dict[str, Dict] = {str(n.get("id", "")): n for n in graph_nodes}
    ef_nodes = {
        str(n.get("id", "")): n
        for n in graph_nodes
        if n.get("type") == "EmissionFactorNode"
    }
    resource_nodes = {
        str(n.get("id", "")): n
        for n in graph_nodes
        if n.get("type") == "ResourceNode"
    }
    carbon_nodes = [n for n in graph_nodes if n.get("type") == "CarbonNode"]

    if not carbon_nodes:
        elements.append(Paragraph(
            "⚠️ Aucun nœud carbone trouvé dans le graphe. "
            "Lancez l'analyse complète pour générer les calculs d'émissions.",
            styles["body"],
        ))
        elements.append(PageBreak())
        return

    # Build traceability rows
    trace_data = [[
        "Ressource", 
        "Doc. Source", 
        "FE ADEME (ID)", 
        "Règle", 
        "Conf.", 
        Paragraph("kgCO<sub>2</sub>e", styles["table_header"])
    ]]

    # Bug fix: mapper.py writes matching_rule/confidence_score on the *edge* (MappedEdge),
    # not on the EmissionFactorNode properties. Build two separate lookups:
    # 1. resource_id → ef_id  (to get ademe_id from the EF node)
    # 2. resource_id → edge dict  (to get matching_rule + confidence_score)
    resource_to_ef: Dict[str, str] = {}
    resource_to_mapped_edge: Dict[str, Dict] = {}  # key = res_id, value = full edge dict
    for edge in graph_edges:
        src = str(edge.get("source", ""))
        tgt = str(edge.get("target", ""))
        if src in resource_nodes and tgt in ef_nodes:
            resource_to_ef[src] = tgt
            resource_to_mapped_edge[src] = edge  # store entire edge for attribute access

    # Build resource -> carbon value lookup via EmitsEdge
    resource_to_co2: Dict[str, float] = {}
    for edge in graph_edges:
        src = str(edge.get("source", ""))
        co2_val = edge.get("co2_value", edge.get("kgCO2e"))
        if co2_val is not None and src in resource_nodes:
            resource_to_co2[src] = float(co2_val)

    for res_id, res_node in resource_nodes.items():
        props = res_node.get("properties", {}) or {}
        source_doc = (
            props.get("source_document_uri")
            or props.get("source_uri")
            or props.get("gcs_uri")
            or props.get("source_file")
            or props.get("source")
        )
        if not source_doc or source_doc == "—":
            source_doc = "Saisie Manuelle"
        
        # Truncate long URIs for table readability
        if len(str(source_doc)) > 40:
            source_doc = "…" + str(source_doc)[-37:]

        ef_id = resource_to_ef.get(res_id)
        ef_node = ef_nodes.get(ef_id, {}) if ef_id else {}

        # ademe_id lives as a top-level field on EmissionFactorNode (set by mapper)
        ademe_id = (
            ef_node.get("ademe_id")
            or ef_node.get("properties", {}).get("ademe_id")
            or "—"
        )

        # Bug fix: matching_rule + confidence_score are written to the MappedEdge,
        # NOT to the EmissionFactorNode properties. Read from the edge dict.
        mapped_edge_data = resource_to_mapped_edge.get(res_id, {})
        matching_rule = (
            mapped_edge_data.get("matching_rule")
            or ef_node.get("properties", {}).get("matching_rule")  # legacy fallback
            or "—"
        )
        confidence = (
            mapped_edge_data.get("confidence_score")
            or ef_node.get("properties", {}).get("confidence_score")
            or "—"
        )
        if isinstance(confidence, float):
            confidence = f"{confidence:.0%}"

        co2_val = resource_to_co2.get(res_id, 0.0)

        trace_data.append([
            res_node.get("label", "—"),
            Paragraph(str(source_doc), ParagraphStyle(
                "TraceCell", fontName="Helvetica", fontSize=7, textColor=_MEDIUM_SLATE,
                leading=9, wordWrap="LTR"
            )),
            Paragraph(str(ademe_id), ParagraphStyle(
                "TraceID", fontName="Helvetica", fontSize=7, textColor=_MEDIUM_SLATE,
                leading=9, wordWrap="LTR"
            )),
            Paragraph(str(matching_rule), ParagraphStyle(
                "TraceRule", fontName="Helvetica", fontSize=7, textColor=_MEDIUM_SLATE,
                leading=9, wordWrap="LTR"
            )),
            str(confidence),
            f"{co2_val:,.3f}",
        ])

    col_widths = [4 * cm, 4.5 * cm, 3 * cm, 2.5 * cm, 1.5 * cm, 2.5 * cm]
    trace_table = Table(trace_data, colWidths=col_widths, repeatRows=1)
    trace_style = _generic_table_style()
    trace_style.add("FONTSIZE", (0, 1), (-1, -1), 7)
    trace_style.add("TOPPADDING", (0, 1), (-1, -1), 4)
    trace_style.add("BOTTOMPADDING", (0, 1), (-1, -1), 4)
    trace_table.setStyle(trace_style)
    elements.append(trace_table)

    elements.append(Spacer(1, 0.5 * cm))
    elements.append(Paragraph(
        "Ce rapport a été généré automatiquement par le moteur DecarbonAI. "
        "Chaque facteur d'émission est issu de la Base Carbone® ADEME (data.ademe.fr). "
        "La méthodologie de calcul est conforme au guide ABC Bilan Carbone® v8.",
        styles["caption"],
    ))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_compliance_report(
    graph_data: Dict[str, Any],
    tenant_branding: Optional[Dict[str, Any]] = None,
) -> bytes:
    """
    Generate a compliance-ready PDF from the finalized Knowledge Graph state.

    This function is the single entry point for the reporting engine. It reads
    the ``viz_ready_data`` (AuditorOutput) and the serialized raw graph
    (nodes + edges) to build a structured PDF suitable for ISO 14064 audits.

    Args:
        graph_data: Combined dict containing:
            - ``"viz_ready_data"``: AuditorOutput dict (sankey_data, scope_breakdown,
              audit_status, anomalies)
            - ``"raw_graph"``: Serialised CarbonGraph dict (nodes + edges)
            - ``"client_id"``: Optional SME client identifier string
        tenant_branding: White-label configuration dict:
            - ``"partner_name"`` (str): Displayed on cover + header
            - ``"partner_logo_path"`` (str | None): Absolute path to a PNG/JPG logo
            - ``"primary_color"`` (str | None): Hex color (unused for now, reserved)

    Returns:
        Raw PDF bytes, ready to be streamed as ``application/pdf``.

    Raises:
        ValueError: If ``graph_data`` is empty or unparseable.
        Exception: ReportLab errors propagate with full traceback for debugging.
    """
    if tenant_branding is None:
        tenant_branding = {}

    if not graph_data:
        raise ValueError("graph_data must not be empty.")

    logger.info("[PDF] Building compliance report for client='%s'", graph_data.get("client_id", "?"))

    # ── Extract data ─────────────────────────────────────────────────────────
    viz: Dict[str, Any] = graph_data.get("viz_ready_data") or {}
    raw_graph: Dict[str, Any] = graph_data.get("raw_graph") or {}

    audit_status: str = viz.get("audit_status", "WARNING")
    scope_breakdown: List[Dict] = viz.get("scope_breakdown", [])
    anomalies: List[str] = viz.get("anomalies", [])
    sankey_links: List[Dict] = (viz.get("sankey_data") or {}).get("links", [])

    graph_nodes: List[Dict] = raw_graph.get("nodes", [])
    graph_edges: List[Dict] = raw_graph.get("edges", [])

    # Rebuild calculated_flows list
    # Prefer raw_calculated_flows if present
    calculated_flows: List[Dict[str, Any]] = viz.get("raw_calculated_flows", [])
    
    # Fallback for old graphs where raw_calculated_flows is missing: use scope_breakdown
    if not calculated_flows:
        for item in scope_breakdown:
            scope_label = item.get("label", "Scope 3")
            try:
                scope_num = int(scope_label.replace("Scope ", "").strip())
            except ValueError:
                scope_num = 3
            calculated_flows.append({
                "process": "Ensemble des processus",
                "resource_name": scope_label,
                "scope": scope_num,
                "category": item.get("description", ""),
                "computed_co2": item.get("value", 0),
            })

    # Total KPIs
    total_co2_kg = sum(item.get("value", 0) for item in scope_breakdown)
    if total_co2_kg == 0:
        total_co2_kg = sum(float(lnk.get("value", 0)) for lnk in sankey_links)
    total_co2_t = total_co2_kg / 1000.0

    client_id: str = graph_data.get("client_id", "Client Inconnu")
    report_date: str = datetime.now().strftime("%d/%m/%Y")

    # ── Build PDF ─────────────────────────────────────────────────────────────
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=2 * cm,
        title=f"Rapport Bilan Carbone® — {client_id}",
        author=tenant_branding.get("partner_name", "DecarbonAI"),
        subject="Rapport de conformité carbone ISO 14064 / Bilan Carbone® v8",
        creator="DecarbonAI Reporting Engine v1.0",
    )

    styles = _build_styles()
    elements: List = []

    # 0. Cover page
    _build_cover_page(
        elements=elements,
        styles=styles,
        tenant_branding=tenant_branding,
        client_name=client_id,
        audit_status=audit_status,
        report_date=report_date,
        total_co2_tonnes=total_co2_t,
    )

    # 1. Executive Summary
    _build_executive_summary(
        elements=elements,
        styles=styles,
        scope_breakdown=scope_breakdown,
        anomalies=anomalies,
        audit_status=audit_status,
        total_co2_kg=total_co2_kg,
    )

    # 2. Emissions by Scope & Category
    _build_emissions_by_scope(
        elements=elements,
        styles=styles,
        calculated_flows=calculated_flows,
    )

    # 3. Data Quality Breakdown
    _build_data_quality(
        elements=elements,
        styles=styles,
        graph_nodes=graph_nodes,
        graph_edges=graph_edges,
    )

    # 4. Traceability Appendix (mandatory for ISO 14064)
    _build_traceability_appendix(
        elements=elements,
        styles=styles,
        graph_nodes=graph_nodes,
        graph_edges=graph_edges,
    )

    # ── Render ────────────────────────────────────────────────────────────────
    doc.build(elements, onFirstPage=_add_page_number, onLaterPages=_add_page_number)
    pdf_bytes = buffer.getvalue()

    logger.info(
        "[PDF] Report generated: %d bytes, %d graph nodes, status=%s",
        len(pdf_bytes),
        len(graph_nodes),
        audit_status,
    )
    return pdf_bytes
