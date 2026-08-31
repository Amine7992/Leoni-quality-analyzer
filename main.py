# main.py
"""
LEONI QUALITY ANALYZER - point d'entrée.

Usage :
    python main.py manual [--compare-start DD-MM-YYYY --compare-end DD-MM-YYYY]
        Traite une fois tous les .xlsx actuellement présents dans input_reports/.

    python main.py auto
        Démarre la surveillance continue de input_reports/ (Ctrl+C pour arrêter).
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from analysis import cause_analyzer, kpi_analyzer, line_analyzer, machine_analyzer, operator_analyzer, rework_analyzer, series_analyzer
from ai.ollama_service import build_structured_summary, request_ai_insight
from anomaly.anomaly_detector import detect_all_anomalies
from archive.archive_manager import archive_batch
from batch.batch_manager import build_batch, finalize_batch_checksums
from comparison.comparison_engine import compare_counts_by_dimension
from config import config
from dashboard.dashboard_generator import generate_dashboard, generate_error_dashboard, open_dashboard
from history.rework_history import append_events, filter_by_period, last_batch, load_history
from merge.data_merger import merge_all_sources
from models.analysis_batch import AnalysisBatch
from reports.excel_report import generate_excel_report
from reports.pdf_report import generate_pdf_report
from reports.report_data import ReportContext
from utils.logger import get_logger
from visualization import chart_generator
from watcher.file_watcher import FileWatcher

log = get_logger("main")


def _discover_input_files() -> list[Path]:
    config.ensure_directories_exist()
    return sorted(
        p for p in config.INPUT_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in config.ACCEPTED_EXTENSIONS
    )


def _build_comparisons(merged_df: pd.DataFrame, reference_df: pd.DataFrame | None) -> tuple[bool, dict]:
    if reference_df is None or reference_df.empty:
        return False, {}
    dimensions = ["machine_production", "machine_rew", "route", "error_code"]
    return True, {dim: compare_counts_by_dimension(merged_df, reference_df, dim) for dim in dimensions}


def _generate_charts(context: ReportContext, merged_df: pd.DataFrame) -> dict:
    charts = {}
    charts["Rework par machine de production"] = chart_generator.generate_bar_chart(
        context.rework_by_production_machine.get("counts"),
        "Rework par machine de production", "Machine", "Évènements",
        "rework_par_machine_production.png",
    )
    charts["Rework par poste REW"] = chart_generator.generate_bar_chart(
        context.rework_by_rew_station.get("counts"),
        "Rework par poste REW", "Poste REW", "Évènements",
        "rework_par_poste_rew.png",
    )
    charts["Rework par ligne"] = chart_generator.generate_bar_chart(
        context.rework_by_line.get("counts"),
        "Rework par ligne", "Ligne", "Évènements",
        "rework_par_ligne.png",
    )
    charts["Rework par opératrice"] = chart_generator.generate_bar_chart(
        context.rework_by_operator.get("counts"),
        "Rework par opératrice", "Opératrice", "Évènements",
        "rework_par_operatrice.png",
    )
    if context.evolution_over_time.get("available"):
        charts["Évolution dans le temps"] = chart_generator.generate_time_evolution(
            context.evolution_over_time.get("series"), output_name="evolution_rework.png",
        )
    if context.pareto_causes.get("available"):
        charts["Pareto des causes"] = chart_generator.generate_pareto_chart(
            context.pareto_causes.get("pareto"), output_name="pareto_causes.png",
        )
    if context.top_causes.get("available"):
        charts["Répartition des causes (camembert)"] = chart_generator.generate_pie_chart(
            context.top_causes.get("counts"),
            "Répartition des causes de rework", "repartition_causes.png",
        )
    if context.rework_by_line.get("available"):
        charts["Répartition par ligne (camembert)"] = chart_generator.generate_pie_chart(
            context.rework_by_line.get("counts"),
            "Répartition par ligne de production", "repartition_lignes.png",
        )
    return charts


def run_pipeline(
    filepaths: list[Path],
    reference_start: datetime | None = None,
    reference_end: datetime | None = None,
    auto_compare_last_batch: bool = False,
) -> ReportContext | None:
    """Exécute le pipeline complet sur une liste de fichiers : lecture,
    fusion, historisation, analyses, comparaison, anomalies, graphiques,
    IA, rapports, archivage. Retourne le ReportContext généré, ou None si
    aucun fichier exploitable n'a été fourni.

    `reference_start`/`reference_end` : comparaison à une période explicite
    (mode `manual`, cf. --compare-start/--compare-end).
    `auto_compare_last_batch` : si aucune période explicite n'est fournie,
    compare automatiquement le lot courant au dernier lot déjà présent dans
    l'historique (mode `auto`, cf. history.rework_history.last_batch)."""
    if not filepaths:
        log.info("Aucun fichier à traiter.")
        return None

    batch: AnalysisBatch = build_batch(filepaths)

    causes_df = batch.get_dataframe(config.FILE_TYPE_CAUSES)
    qm_df = batch.get_dataframe(config.FILE_TYPE_QM)
    production_df = batch.get_dataframe(config.FILE_TYPE_PRODUCTION_LOG)

    merged_df, merge_stats = merge_all_sources(causes_df, qm_df, production_df)

    if merged_df.empty:
        log.warning("Lot %s : aucune donnée exploitable après fusion. Rapport non généré.", batch.batch_id)
        # Le dashboard doit être généré AVANT archive_batch() : archive_file()
        # écrase le statut de chaque fichier (-> ARCHIVED), y compris pour un
        # fichier PROCESSED (doublon déjà connu) - on perdrait sinon la raison
        # exacte ("déjà traité, ignoré") affichée dans le dashboard.
        error_dashboard_path = generate_error_dashboard(
            batch, "Aucune donnée exploitable après fusion des fichiers de ce lot "
                   "(fichiers vides, mal formatés, ou de type non reconnu)."
        )
        open_dashboard(error_dashboard_path)
        archive_batch(batch.files)
        finalize_batch_checksums(batch)
        return None

    # Capturé AVANT l'ajout du lot courant : c'est la référence possible pour
    # la comparaison automatique (auto_compare_last_batch), qui ne doit
    # jamais comparer le nouveau lot à lui-même.
    history_before_current_batch = load_history()

    append_events(merged_df)

    context = ReportContext(
        batch_id=batch.batch_id,
        files_used=[f.to_summary_dict() for f in batch.files],
        period_start=merged_df["create_time"].min(),
        period_end=merged_df["create_time"].max(),
    )

    context.kpis = kpi_analyzer.compute_global_kpis(merged_df, merge_stats.sources_present, merge_stats.sources_missing)
    context.rework_by_production_machine = machine_analyzer.rework_by_production_machine(merged_df)
    context.rework_by_rew_station = machine_analyzer.rework_by_rew_station(merged_df)
    context.rework_by_line = line_analyzer.rework_count_by_line(merged_df)
    context.rework_by_operator = operator_analyzer.rework_by_operator(merged_df)
    context.top_causes = cause_analyzer.top_causes(merged_df)
    context.pareto_causes = cause_analyzer.pareto_causes(merged_df)
    context.series_with_most_rework = series_analyzer.series_with_most_rework(merged_df)
    context.evolution_over_time = rework_analyzer.evolution_over_time(merged_df)

    reference_df = None
    if reference_start is not None or reference_end is not None:
        full_history = load_history()
        reference_df = filter_by_period(full_history, reference_start, reference_end)
        context.comparison_reference_label = (
            f"Référence explicite demandée : "
            f"{reference_start.strftime('%d/%m/%Y') if reference_start else '...'} -> "
            f"{reference_end.strftime('%d/%m/%Y') if reference_end else '...'}."
        )
    elif auto_compare_last_batch:
        reference_df = last_batch(history_before_current_batch)
        if reference_df is not None and not reference_df.empty:
            ref_start, ref_end = reference_df["create_time"].min(), reference_df["create_time"].max()
            context.comparison_reference_label = (
                f"Comparaison automatique (mode auto) avec le dernier lot traité : "
                f"{ref_start.strftime('%d/%m/%Y')} -> {ref_end.strftime('%d/%m/%Y')} "
                f"({len(reference_df)} évènements)."
            )
        else:
            context.missing_data_notes.append(
                "Comparaison automatique : aucun lot précédent dans l'historique "
                "(probablement le tout premier lot traité)."
            )
    context.comparison_available, context.comparisons_by_dimension = _build_comparisons(merged_df, reference_df)
    if context.comparison_available:
        anomaly_result = detect_all_anomalies(context.comparisons_by_dimension)
        context.anomalies = anomaly_result["anomalies"]

    context.charts = _generate_charts(context, merged_df)

    rankings = {
        "top_production_machines": context.rework_by_production_machine.get("counts"),
        "top_rew_stations": context.rework_by_rew_station.get("counts"),
        "top_lines": context.rework_by_line.get("counts"),
        "top_operators": context.rework_by_operator.get("counts"),
        "top_causes": context.top_causes.get("counts"),
    }
    structured_summary = build_structured_summary(context.kpis, rankings, context.anomalies)
    context.ai_insight = request_ai_insight(structured_summary)

    for label, result in (
        ("Machines de production", context.rework_by_production_machine),
        ("Postes REW", context.rework_by_rew_station),
        ("Lignes", context.rework_by_line),
        ("Opératrices", context.rework_by_operator),
        ("Causes", context.top_causes),
        ("Pareto des causes", context.pareto_causes),
        ("Évolution temporelle", context.evolution_over_time),
    ):
        context.add_missing_note_if_unavailable(label, result)
    if not context.kpis.get("available", True):
        context.missing_data_notes.append(f"KPI : {context.kpis.get('note')}")
    for missing_type in merge_stats.sources_missing:
        context.missing_data_notes.append(f"Fichier {missing_type} absent de ce lot : certaines analyses sont dégradées.")
    if not context.ai_insight.available:
        context.missing_data_notes.append(f"Analyse IA : {context.ai_insight.unavailable_reason}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    excel_path = config.REPORTS_DIR / f"rapport_leoni_{timestamp}.xlsx"
    pdf_path = config.REPORTS_DIR / f"rapport_leoni_{timestamp}.pdf"
    generate_excel_report(context, excel_path)
    generate_pdf_report(context, pdf_path)

    dashboard_path = generate_dashboard(context, pdf_path=pdf_path)
    open_dashboard(dashboard_path)

    archive_batch(batch.files)
    finalize_batch_checksums(batch)

    log.info(
        "Pipeline terminé pour le lot %s. Rapports : %s / %s. Dashboard : %s",
        batch.batch_id, excel_path.name, pdf_path.name, dashboard_path.name,
    )
    return context


def run_manual(reference_start: datetime | None = None, reference_end: datetime | None = None) -> None:
    files = _discover_input_files()
    log.info("Mode manuel : %d fichier(s) trouvé(s) dans %s.", len(files), config.INPUT_DIR)
    run_pipeline(files, reference_start=reference_start, reference_end=reference_end)


def run_auto() -> None:
    log.info("Mode automatique : surveillance de %s (Ctrl+C pour arrêter).", config.INPUT_DIR)
    watcher = FileWatcher(on_batch_ready=lambda files: run_pipeline(files, auto_compare_last_batch=True))
    watcher.start()
    try:
        while True:
            import time
            time.sleep(1)
    except KeyboardInterrupt:
        log.info("Arrêt demandé par l'utilisateur.")
    finally:
        watcher.stop()


def _parse_date(value: str) -> datetime:
    return datetime.strptime(value, config.DATE_FORMAT.split(" ")[0])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LEONI QUALITY ANALYZER")
    subparsers = parser.add_subparsers(dest="mode", required=True)

    manual_parser = subparsers.add_parser("manual", help="Traite une fois les fichiers présents dans input_reports/.")
    manual_parser.add_argument("--compare-start", type=str, default=None, help="Début de la période de référence (DD-MM-YYYY).")
    manual_parser.add_argument("--compare-end", type=str, default=None, help="Fin de la période de référence (DD-MM-YYYY).")

    subparsers.add_parser("auto", help="Démarre la surveillance continue de input_reports/.")

    args = parser.parse_args(argv)
    config.ensure_directories_exist()

    if args.mode == "manual":
        reference_start = _parse_date(args.compare_start) if args.compare_start else None
        reference_end = _parse_date(args.compare_end) if args.compare_end else None
        run_manual(reference_start=reference_start, reference_end=reference_end)
    elif args.mode == "auto":
        run_auto()

    return 0


if __name__ == "__main__":
    sys.exit(main())
