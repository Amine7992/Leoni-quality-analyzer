# reports/excel_report.py
"""Génération du rapport Excel multi-onglets à partir d'un ReportContext déjà
entièrement calculé (aucun calcul n'est fait ici, uniquement la mise en forme)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Font

from reports.report_data import ReportContext
from utils.logger import get_logger

log = get_logger("reports.excel_report")


def _write_title(ws, text: str) -> None:
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=14)


def _series_to_frame(counts: pd.Series, value_name: str = "count") -> pd.DataFrame:
    frame = counts.reset_index()
    frame.columns = [*(f"level_{i}" for i in range(len(frame.columns) - 1)), value_name] if len(frame.columns) > 2 else ["value", value_name]
    return frame


def _write_info_sheet(writer: pd.ExcelWriter, context: ReportContext) -> None:
    rows = [
        ("Date de génération", str(context.generated_at)),
        ("Identifiant du lot", context.batch_id),
        ("Période couverte (début)", str(context.period_start) if context.period_start is not None else "N/A"),
        ("Période couverte (fin)", str(context.period_end) if context.period_end is not None else "N/A"),
        ("Nombre de fichiers utilisés", len(context.files_used)),
    ]
    df = pd.DataFrame(rows, columns=["Information", "Valeur"])
    df.to_excel(writer, sheet_name="Informations générales", index=False, startrow=1)

    files_df = pd.DataFrame(context.files_used)
    if not files_df.empty:
        files_df.to_excel(writer, sheet_name="Informations générales", index=False, startrow=len(rows) + 4)

    _write_title(writer.sheets["Informations générales"], "LEONI QUALITY ANALYZER - Rapport d'analyse REWORK")


def _write_kpi_sheet(writer: pd.ExcelWriter, context: ReportContext) -> None:
    kpis = context.kpis
    if not kpis.get("available"):
        df = pd.DataFrame([{"Information": kpis.get("note", "KPI non disponibles.")}])
        df.to_excel(writer, sheet_name="KPI", index=False, startrow=1)
        _write_title(writer.sheets["KPI"], "KPI globaux")
        return

    rows = [
        ("Total évènements REWORK", kpis["total_rework_events"]),
        ("Numéros de série uniques", kpis["unique_order_numbers"]),
        ("Début de période", str(kpis["period_start"])),
        ("Fin de période", str(kpis["period_end"])),
        ("Lignes couvertes", ", ".join(kpis["lines_covered"]) or "aucune"),
        ("Fichier CAUSES disponible", kpis["data_coverage"]["causes_diagnostic_available"]),
        ("Fichier QM_VALIDATION disponible", kpis["data_coverage"]["qm_validation_available"]),
        ("Fichier PRODUCTION_LOG disponible", kpis["data_coverage"]["production_log_available"]),
    ]
    df = pd.DataFrame(rows, columns=["KPI", "Valeur"])
    df.to_excel(writer, sheet_name="KPI", index=False, startrow=1)
    _write_title(writer.sheets["KPI"], "KPI globaux")


def _write_counts_sheet(writer: pd.ExcelWriter, sheet_name: str, title: str, result: dict, index_name: str, value_name: str = "Nombre d'évènements") -> None:
    if not result.get("available"):
        df = pd.DataFrame([{"Information": result.get("note", "Analyse non disponible.")}])
        df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
        _write_title(writer.sheets[sheet_name], title)
        return

    counts = result["counts"]
    frame = counts.reset_index()
    frame.columns = list(frame.columns[:-1]) + [value_name]
    if index_name and len(frame.columns) == 2:
        frame.columns = [index_name, value_name]
    frame.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
    _write_title(writer.sheets[sheet_name], title)

    if "note" in result:
        ws = writer.sheets[sheet_name]
        ws.cell(row=len(frame) + 4, column=1, value=f"Note : {result['note']}")


def _write_comparison_sheet(writer: pd.ExcelWriter, context: ReportContext) -> None:
    sheet_name = "Comparaison"
    if not context.comparison_available:
        df = pd.DataFrame([{"Information": "Aucune comparaison demandée pour ce rapport (aucune période de référence fournie)."}])
        df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
        _write_title(writer.sheets[sheet_name], "Comparaison")
        return

    row_cursor = 2
    ws_created = False
    for dimension, result in context.comparisons_by_dimension.items():
        if not result.get("available"):
            continue
        frame = result["comparison"].reset_index().rename(columns={"index": dimension})
        if not ws_created:
            frame.to_excel(writer, sheet_name=sheet_name, index=False, startrow=row_cursor)
            _write_title(writer.sheets[sheet_name], "Comparaison période courante vs référence")
            ws_created = True
        else:
            frame.to_excel(writer, sheet_name=sheet_name, index=False, startrow=row_cursor)
        row_cursor += len(frame) + 3

    if ws_created and context.comparison_reference_label:
        writer.sheets[sheet_name].cell(row=2, column=1, value=context.comparison_reference_label)

    if not ws_created:
        df = pd.DataFrame([{"Information": "Aucune dimension comparable disponible."}])
        df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
        _write_title(writer.sheets[sheet_name], "Comparaison")


def _write_anomalies_sheet(writer: pd.ExcelWriter, context: ReportContext) -> None:
    sheet_name = "Anomalies"
    if not context.anomalies:
        df = pd.DataFrame([{"Information": "Aucune anomalie détectée sur cette période."}])
        df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
        _write_title(writer.sheets[sheet_name], "Anomalies à investiguer")
        return

    df = pd.DataFrame(context.anomalies)
    df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
    _write_title(writer.sheets[sheet_name], "Anomalies à investiguer")


def _write_ai_sheet(writer: pd.ExcelWriter, context: ReportContext) -> None:
    sheet_name = "AI Insights"
    insight = context.ai_insight
    if not insight.available:
        df = pd.DataFrame([{"Information": f"Analyse IA non disponible : {insight.unavailable_reason}"}])
        df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
        _write_title(writer.sheets[sheet_name], "AI Insights")
        return

    rows = [("Résumé", insight.summary)]
    for label, items in (
        ("Observations", insight.observations),
        ("Tendances", insight.trends),
        ("Anomalies à surveiller", insight.anomalies_to_watch),
        ("Recommandations", insight.recommendations),
        ("Priorités", insight.priorities),
    ):
        rows.append((label, "; ".join(items) if items else ""))
    df = pd.DataFrame(rows, columns=["Section", "Contenu"])
    df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
    _write_title(writer.sheets[sheet_name], "AI Insights (Ollama)")


def _write_missing_data_sheet(writer: pd.ExcelWriter, context: ReportContext) -> None:
    sheet_name = "Données manquantes"
    if not context.missing_data_notes:
        df = pd.DataFrame([{"Information": "Toutes les analyses ont pu être réalisées avec les données disponibles."}])
    else:
        df = pd.DataFrame({"Analyse impactée / donnée manquante": context.missing_data_notes})
    df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=1)
    _write_title(writer.sheets[sheet_name], "Données manquantes")


def _embed_charts(writer: pd.ExcelWriter, context: ReportContext) -> None:
    available_charts = {name: path for name, path in context.charts.items() if path is not None}
    if not available_charts:
        return

    ws = writer.book.create_sheet("Graphiques")
    _write_title(ws, "Graphiques")
    row = 3
    for name, path in available_charts.items():
        try:
            img = XLImage(str(path))
            img.width, img.height = img.width * 0.6, img.height * 0.6
            ws.cell(row=row, column=1, value=name)
            ws.add_image(img, f"A{row + 1}")
            row += int(img.height / 15) + 4
        except Exception as exc:  # noqa: BLE001
            log.warning("Impossible d'insérer le graphique %s dans l'Excel : %s", name, exc)


def generate_excel_report(context: ReportContext, output_path: Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        _write_info_sheet(writer, context)
        _write_kpi_sheet(writer, context)
        _write_counts_sheet(writer, "Machines (production)", "Rework par machine de production", context.rework_by_production_machine, "Machine")
        _write_counts_sheet(writer, "Postes REW", "Rework par poste REW (diagnostic)", context.rework_by_rew_station, "Poste REW")
        _write_counts_sheet(writer, "Lignes", "Rework par ligne", context.rework_by_line, "Ligne")
        _write_counts_sheet(writer, "Opératrices", "Rework par opératrice", context.rework_by_operator, "Opératrice")
        _write_counts_sheet(writer, "Causes", "Causes de rework", context.top_causes, "Cause")
        _write_counts_sheet(writer, "Séries", "Numéros de série les plus impactés", context.series_with_most_rework, "OrderNumber")
        _write_comparison_sheet(writer, context)
        _write_anomalies_sheet(writer, context)
        _write_ai_sheet(writer, context)
        _write_missing_data_sheet(writer, context)
        _embed_charts(writer, context)

    log.info("Rapport Excel généré : %s", output_path)
    return output_path
