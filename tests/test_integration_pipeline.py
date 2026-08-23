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
    assert context.kpis["rework_rate_global"] is None  # jamais inventé sans OK_PRODUCTS

    reports = list(config.REPORTS_DIR.glob("rapport_leoni_*.xlsx"))
    pdfs = list(config.REPORTS_DIR.glob("rapport_leoni_*.pdf"))
    assert len(reports) == 1
    assert len(pdfs) == 1
    assert reports[0].stat().st_size > 0
    assert pdfs[0].stat().st_size > 0

    # Les fichiers sources doivent avoir été archivés (déplacés hors de input_reports/)
    assert list(config.INPUT_DIR.glob("*.xlsx")) == []
    archived = list(config.ARCHIVE_DIR.rglob("*.xlsx"))
    assert len(archived) == 3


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
