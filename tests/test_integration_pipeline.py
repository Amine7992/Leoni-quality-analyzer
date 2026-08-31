# tests/test_integration_pipeline.py
"""
Test de bout en bout du pipeline complet (`python main.py manual` en pratique) :
écrit de vrais fichiers .xlsx sur disque (avec la ligne de titre "Rework
Statistics - WebReports" en ligne 1, comme les exports LEPS réels), avec des
NOMS DE FICHIERS ARBITRAIRES (jamais utilisés pour l'identification), puis
exécute build_batch -> merge -> analyses -> rapports -> archivage.

Aucun fichier d'exemple réel n'étant disponible dans le dépôt, ce test utilise
les DataFrames synthétiques de conftest.py (cf. §11.3 du cahier des charges).
"""

from pathlib import Path

import pandas as pd
import pytest

import main as main_module
from batch.batch_manager import build_batch
from config import config


def _write_leps_excel(df: pd.DataFrame, path: Path) -> None:
    """Écrit un DataFrame au format LEPS réel : ligne 1 = titre libre,
    ligne 2 = en-têtes, ligne 3+ = données."""
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Sheet1", index=False, startrow=1)
        writer.sheets["Sheet1"]["A1"] = "Rework Statistics - WebReports"


@pytest.fixture
def input_files_on_disk(temp_project_dirs, causes_df, qm_df, production_df):
    """Dépose les 3 fichiers avec des noms totalement arbitraires (comme les
    exports réels du navigateur), pour vérifier qu'aucune identification par
    nom n'est utilisée."""
    config.INPUT_DIR.mkdir(parents=True, exist_ok=True)
    files = {
        config.INPUT_DIR / "export_9f8a3c21.xlsx": causes_df,
        config.INPUT_DIR / "download (3).xlsx": qm_df,
        config.INPUT_DIR / "WebReports_2026_06_27_final_v2_FINAL.xlsx": production_df,
    }
    for path, df in files.items():
        _write_leps_excel(df, path)
    return list(files.keys())


def test_build_batch_identifies_all_files_by_columns_only(input_files_on_disk):
    batch = build_batch(input_files_on_disk)
    types_found = {f.file_type for f in batch.files}
    assert types_found == {config.FILE_TYPE_CAUSES, config.FILE_TYPE_QM, config.FILE_TYPE_PRODUCTION_LOG}
    for f in batch.files:
        assert f.dataframe is not None
        assert f.row_count > 0


def test_full_pipeline_generates_reports_and_archives_files(input_files_on_disk):
    context = main_module.run_pipeline(input_files_on_disk)

    assert context is not None
    assert context.kpis["available"] is True
    assert "rework_rate_global" not in context.kpis  # aucune notion de taux OK/KO dans le pipeline

    reports = list(config.REPORTS_DIR.glob("rapport_leoni_*.xlsx"))
    pdfs = list(config.REPORTS_DIR.glob("rapport_leoni_*.pdf"))
    dashboards = list(config.REPORTS_DIR.glob("dashboard_leoni_*.html"))
    assert len(reports) == 1
    assert len(pdfs) == 1
    assert reports[0].stat().st_size > 0
    assert pdfs[0].stat().st_size > 0

    # Le dashboard doit référencer le rapport PDF (bouton d'export) et
    # reprendre les KPI déjà calculés, sans rien recalculer lui-même. Le
    # rapport Excel continue d'être généré par le pipeline mais n'est plus
    # exposé depuis le dashboard (bouton retiré).
    assert len(dashboards) == 1
    dashboard_html = dashboards[0].read_text(encoding="utf-8")
    assert reports[0].name not in dashboard_html
    assert pdfs[0].name in dashboard_html
    assert str(context.kpis["total_rework_events"]) in dashboard_html

    # Les fichiers sources doivent avoir été archivés (déplacés hors de input_reports/)
    assert list(config.INPUT_DIR.glob("*.xlsx")) == []
    archived = list(config.ARCHIVE_DIR.rglob("*.xlsx"))
    assert len(archived) == 3

    # Le registre de dédoublonnage doit être alimenté (statut ARCHIVED au moment
    # de finalize_batch_checksums, pas VALIDATED : archive_batch() tourne avant).
    import json
    registry = json.loads(config.PROCESSED_FILES_LOG.read_text(encoding="utf-8"))
    assert len(registry) == 3


def test_pipeline_handles_unknown_file_without_crashing(temp_project_dirs, causes_df):
    config.INPUT_DIR.mkdir(parents=True, exist_ok=True)
    good_file = config.INPUT_DIR / "some_export.xlsx"
    _write_leps_excel(causes_df, good_file)

    bad_df = pd.DataFrame({"RandomColumn": [1, 2, 3], "Other": ["a", "b", "c"]})
    bad_file = config.INPUT_DIR / "unrelated_file.xlsx"
    _write_leps_excel(bad_df, bad_file)

    context = main_module.run_pipeline([good_file, bad_file])

    assert context is not None
    assert context.kpis["available"] is True
    # Le fichier inconnu ne doit jamais faire planter le pipeline.


def test_pipeline_generates_error_dashboard_when_no_exploitable_data(temp_project_dirs):
    """Lot déposé mais entièrement inexploitable (aucun fichier reconnu) :
    aucun rapport Excel/PDF ne doit être généré, mais un dashboard d'erreur
    doit tout de même être produit pour informer l'utilisateur (au lieu
    d'un échec silencieux)."""
    config.INPUT_DIR.mkdir(parents=True, exist_ok=True)
    bad_df = pd.DataFrame({"RandomColumn": [1, 2, 3], "Other": ["a", "b", "c"]})
    bad_file = config.INPUT_DIR / "unrelated_file.xlsx"
    _write_leps_excel(bad_df, bad_file)

    context = main_module.run_pipeline([bad_file])

    assert context is None
    assert list(config.REPORTS_DIR.glob("rapport_leoni_*.xlsx")) == []
    error_dashboards = list(config.REPORTS_DIR.glob("dashboard_leoni_*_erreur.html"))
    assert len(error_dashboards) == 1
    assert "Aucun rapport" in error_dashboards[0].read_text(encoding="utf-8")
    # Un fichier de type inconnu n'est jamais archivé (cf. archive_manager.py) :
    # il reste dans input_reports/ pour investigation manuelle.
    assert bad_file.exists()


def _shift_dates(df: pd.DataFrame, days: int, date_columns: list[str]) -> pd.DataFrame:
    shifted = df.copy()
    for col in date_columns:
        parsed = pd.to_datetime(shifted[col], format="%d-%m-%Y %H:%M:%S") + pd.Timedelta(days=days)
        shifted[col] = parsed.dt.strftime("%d-%m-%Y %H:%M:%S")
    return shifted


def test_auto_mode_compares_new_batch_with_last_batch_automatically(
    temp_project_dirs, causes_df, qm_df, production_df,
):
    """Reproduit le mode `auto` : deux lots successifs (deux "téléchargements"),
    sans aucune date de référence fournie par l'appelant. Le 1er lot ne doit
    avoir aucune comparaison (rien avant lui dans l'historique) ; le 2e lot
    doit être automatiquement comparé au 1er (le "dernier lot")."""
    config.INPUT_DIR.mkdir(parents=True, exist_ok=True)

    week1_files = {
        config.INPUT_DIR / "w1_causes.xlsx": causes_df,
        config.INPUT_DIR / "w1_qm.xlsx": qm_df,
        config.INPUT_DIR / "w1_production.xlsx": production_df,
    }
    for path, df in week1_files.items():
        _write_leps_excel(df, path)

    ctx1 = main_module.run_pipeline(list(week1_files.keys()), auto_compare_last_batch=True)
    assert ctx1 is not None
    assert ctx1.comparison_available is False  # rien avant le tout premier lot
    assert any("aucun lot précédent" in note.lower() for note in ctx1.missing_data_notes)

    week2_causes = _shift_dates(causes_df, days=7, date_columns=["CreateTime"])
    week2_qm = _shift_dates(qm_df, days=7, date_columns=["CreateTime"])
    week2_production = _shift_dates(production_df, days=7, date_columns=["StartTime", "CompleteTime", "CreateTime"])
    week2_files = {
        config.INPUT_DIR / "w2_causes.xlsx": week2_causes,
        config.INPUT_DIR / "w2_qm.xlsx": week2_qm,
        config.INPUT_DIR / "w2_production.xlsx": week2_production,
    }
    for path, df in week2_files.items():
        _write_leps_excel(df, path)

    ctx2 = main_module.run_pipeline(list(week2_files.keys()), auto_compare_last_batch=True)
    assert ctx2 is not None
    assert ctx2.comparison_available is True
    assert "dernier lot traité" in ctx2.comparison_reference_label
    assert ctx2.comparisons_by_dimension  # au moins une dimension comparée
    route_comparison = ctx2.comparisons_by_dimension["route"]
    assert route_comparison["available"] is True
    # La référence utilisée doit être exactement le lot 1 (son nombre total
    # d'évènements), pas une agrégation de tout l'historique cumulé.
    assert route_comparison["comparison"]["reference_count"].sum() == ctx1.kpis["total_rework_events"]
