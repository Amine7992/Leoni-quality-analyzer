# reports/pdf_report.py
"""Génération du rapport PDF complet à partir d'un ReportContext déjà entièrement
calculé (aucun calcul n'est fait ici, uniquement la mise en forme)."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from reports.report_data import ReportContext
from utils.logger import get_logger
from visualization.chart_generator import prepare_pie_data

log = get_logger("reports.pdf_report")

# Pour chaque camembert du dashboard (cf. dashboard/dashboard_generator.py,
# même mapping), la fonction qui retourne les décomptes source à partir du
# ReportContext : permet de reconstruire dans le PDF la légende (couleurs/
# libellés/%) absente de l'image PNG (volontairement non labellisée).
_PIE_CHART_SOURCES = {
    "Répartition des causes (camembert)": lambda context: context.top_causes.get("counts"),
    "Répartition par ligne (camembert)": lambda context: context.rework_by_line.get("counts"),
}

_STYLES = getSampleStyleSheet()
_STYLES.add(ParagraphStyle(name="SectionTitle", parent=_STYLES["Heading1"], spaceBefore=14, spaceAfter=8))
_STYLES.add(ParagraphStyle(name="SubTitle", parent=_STYLES["Heading2"], spaceBefore=10, spaceAfter=6))
_STYLES.add(ParagraphStyle(name="TableCell", parent=_STYLES["BodyText"], fontSize=8, leading=10))

_TABLE_STYLE = TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2c3e50")),
    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
    ("FONTSIZE", (0, 0), (-1, -1), 8),
    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f2f2")]),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
])


def _note_paragraph(text: str):
    return Paragraph(f"<i>{text}</i>", _STYLES["BodyText"])


def _counts_table(result: dict, index_label: str, value_label: str = "Nombre d'évènements", max_rows: int = 20) -> list:
    flowables = []
    if not result.get("available"):
        flowables.append(_note_paragraph(result.get("note", "Analyse non disponible.")))
        return flowables

    counts = result["counts"]
    frame = counts.reset_index()
    frame.columns = list(frame.columns[:-1]) + [value_label]
    if len(frame.columns) == 2:
        frame.columns = [index_label, value_label]
    frame = frame.head(max_rows)

    data = [list(frame.columns)] + frame.astype(str).values.tolist()
    table = Table(data, repeatRows=1)
    table.setStyle(_TABLE_STYLE)
    flowables.append(table)

    if "note" in result:
        flowables.append(Spacer(1, 4))
        flowables.append(_note_paragraph(result["note"]))
    return flowables


def _build_info_section(context: ReportContext) -> list:
    story = [Paragraph("LEONI QUALITY ANALYZER - Rapport d'analyse REWORK", _STYLES["Title"])]
    story.append(Spacer(1, 12))
    story.append(Paragraph("Informations générales", _STYLES["SectionTitle"]))

    rows = [
        ["Date de génération", str(context.generated_at)],
        ["Identifiant du lot", context.batch_id],
        ["Période couverte", f"{context.period_start} -> {context.period_end}"],
        ["Fichiers utilisés", str(len(context.files_used))],
    ]
    table = Table(rows, colWidths=[6 * cm, 10 * cm])
    table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#ecf0f1")),
    ]))
    story.append(table)

    if context.files_used:
        story.append(Spacer(1, 8))
        story.append(Paragraph("Détail des fichiers du lot :", _STYLES["SubTitle"]))
        file_rows = [["Fichier", "Type", "Statut", "Lignes"]]
        for f in context.files_used:
            file_rows.append([f.get("filename", ""), f.get("file_type", ""), f.get("status", ""), str(f.get("row_count", ""))])
        table = Table(file_rows, repeatRows=1)
        table.setStyle(_TABLE_STYLE)
        story.append(table)

    return story


def _build_kpi_section(context: ReportContext) -> list:
    story = [Paragraph("KPI globaux", _STYLES["SectionTitle"])]
    kpis = context.kpis
    if not kpis.get("available"):
        story.append(_note_paragraph(kpis.get("note", "KPI non disponibles.")))
        return story

    rows = [
        ["Total évènements REWORK", str(kpis["total_rework_events"])],
        ["Numéros de série uniques", str(kpis["unique_order_numbers"])],
        ["Lignes couvertes", ", ".join(kpis["lines_covered"]) or "aucune"],
    ]
    table = Table(rows, colWidths=[6 * cm, 10 * cm])
    table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#ecf0f1")),
    ]))
    story.append(table)
    return story


def _build_analysis_section(title: str, result: dict, index_label: str) -> list:
    story = [Paragraph(title, _STYLES["SubTitle"])]
    story.extend(_counts_table(result, index_label))
    return story


def _build_comparison_section(context: ReportContext) -> list:
    story = [Paragraph("Comparaison (période courante vs référence)", _STYLES["SectionTitle"])]
    if not context.comparison_available:
        story.append(_note_paragraph("Aucune comparaison demandée pour ce rapport (aucune période de référence fournie)."))
        return story

    if context.comparison_reference_label:
        story.append(_note_paragraph(context.comparison_reference_label))

    any_available = False
    for dimension, result in context.comparisons_by_dimension.items():
        if not result.get("available"):
            continue
        any_available = True
        story.append(Paragraph(dimension, _STYLES["SubTitle"]))
        frame = result["comparison"].reset_index().rename(columns={"index": dimension}).head(15)
        data = [list(frame.columns)] + frame.astype(str).values.tolist()
        table = Table(data, repeatRows=1)
        table.setStyle(_TABLE_STYLE)
        story.append(table)
        story.append(Spacer(1, 8))

    if not any_available:
        story.append(_note_paragraph("Aucune dimension comparable disponible."))
    return story


def _build_anomalies_section(context: ReportContext) -> list:
    story = [Paragraph("Anomalies à investiguer", _STYLES["SectionTitle"])]
    if not context.anomalies:
        story.append(_note_paragraph("Aucune anomalie détectée sur cette période."))
        return story

    rows = [["Priorité", "Dimension", "Valeur", "Variation", "Message"]]
    for a in context.anomalies:
        rows.append([
            a["priority"],
            a["dimension"],
            Paragraph(str(a["value"]), _STYLES["TableCell"]),
            f"{a['pct_diff']}%",
            Paragraph(a["message"], _STYLES["TableCell"]),
        ])
    # Les cellules "Valeur" et "Message" sont des Paragraph (pas de simples
    # chaînes) : c'est ce qui permet à reportlab de les retourner à la ligne
    # à l'intérieur de la largeur de colonne, au lieu de déborder du tableau.
    table = Table(rows, repeatRows=1, colWidths=[2 * cm, 3 * cm, 3 * cm, 2 * cm, 7 * cm])
    table.setStyle(_TABLE_STYLE)
    story.append(table)
    return story


def _pie_legend_table(context: ReportContext, name: str):
    """Légende (pastille + libellé + valeur/%) pour un camembert du PDF,
    construite à partir de la même source (`prepare_pie_data`) que la légende
    HTML du dashboard, pour rester cohérente avec celle-ci."""
    source = _PIE_CHART_SOURCES.get(name)
    if source is None:
        return None
    items = prepare_pie_data(source(context))
    if not items:
        return None

    data = [["", item["label"], f"{item['value']} ({item['pct']:.1f}%)"] for item in items]
    table = Table(data, colWidths=[0.5 * cm, 10.5 * cm, 3.5 * cm])
    style = [
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    for i, item in enumerate(items):
        style.append(("BACKGROUND", (0, i), (0, i), colors.HexColor(item["color"])))
    table.setStyle(TableStyle(style))
    return table


def _build_charts_section(context: ReportContext) -> list:
    available_charts = {name: path for name, path in context.charts.items() if path is not None}
    if not available_charts:
        return []

    story = [Paragraph("Graphiques", _STYLES["SectionTitle"])]
    for name, path in available_charts.items():
        try:
            story.append(Paragraph(name, _STYLES["SubTitle"]))
            story.append(Image(str(path), width=16 * cm, height=9 * cm, kind="proportional"))
            legend = _pie_legend_table(context, name)
            if legend is not None:
                story.append(Spacer(1, 4))
                story.append(legend)
            story.append(Spacer(1, 10))
        except Exception as exc:  # noqa: BLE001
            log.warning("Impossible d'insérer le graphique %s dans le PDF : %s", name, exc)
    return story


def _build_ai_section(context: ReportContext) -> list:
    story = [Paragraph("AI Insights (Ollama)", _STYLES["SectionTitle"])]
    insight = context.ai_insight
    if not insight.available:
        story.append(_note_paragraph(f"Analyse IA non disponible : {insight.unavailable_reason}"))
        return story

    story.append(Paragraph(insight.summary, _STYLES["BodyText"]))
    for label, items in (
        ("Observations", insight.observations),
        ("Tendances", insight.trends),
        ("Anomalies à surveiller", insight.anomalies_to_watch),
        ("Recommandations", insight.recommendations),
        ("Priorités", insight.priorities),
    ):
        if not items:
            continue
        story.append(Paragraph(label, _STYLES["SubTitle"]))
        story.append(ListFlowable([ListItem(Paragraph(i, _STYLES["BodyText"])) for i in items], bulletType="bullet"))
    return story


def _build_missing_data_section(context: ReportContext) -> list:
    story = [Paragraph("Données manquantes", _STYLES["SectionTitle"])]
    if not context.missing_data_notes:
        story.append(_note_paragraph("Toutes les analyses ont pu être réalisées avec les données disponibles."))
        return story
    story.append(ListFlowable(
        [ListItem(Paragraph(note, _STYLES["BodyText"])) for note in context.missing_data_notes],
        bulletType="bullet",
    ))
    return story


def generate_pdf_report(context: ReportContext, output_path: Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(str(output_path), pagesize=A4, topMargin=1.5 * cm, bottomMargin=1.5 * cm)

    story: list = []
    story.extend(_build_info_section(context))
    story.extend(_build_kpi_section(context))
    story.extend(_build_analysis_section("Rework par machine de production", context.rework_by_production_machine, "Machine"))
    story.extend(_build_analysis_section("Rework par poste REW (diagnostic)", context.rework_by_rew_station, "Poste REW"))
    story.extend(_build_analysis_section("Rework par ligne", context.rework_by_line, "Ligne"))
    story.extend(_build_analysis_section("Rework par opératrice", context.rework_by_operator, "Opératrice"))
    story.extend(_build_analysis_section("Causes de rework", context.top_causes, "Cause"))
    story.extend(_build_analysis_section("Numéros de série les plus impactés", context.series_with_most_rework, "OrderNumber"))
    story.extend(_build_comparison_section(context))
    story.extend(_build_anomalies_section(context))
    story.extend(_build_charts_section(context))
    story.extend(_build_ai_section(context))
    story.extend(_build_missing_data_section(context))

    doc.build(story)
    log.info("Rapport PDF généré : %s", output_path)
    return output_path
