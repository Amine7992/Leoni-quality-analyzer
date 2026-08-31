# tests/conftest.py
"""
Fixtures pytest partagées : DataFrames synthétiques reproduisant fidèlement
les structures de colonnes réelles des 3 types de fichiers LEPS (section 3
du cahier des charges), utilisés en l'absence de fichiers d'exemple réels.
"""

from __future__ import annotations

import shutil

import pandas as pd
import pytest


@pytest.fixture
def causes_df() -> pd.DataFrame:
    return pd.DataFrame({
        "OrderNumber": ["SN001", "SN001", "SN002", "SN003", None],
        "SubOrderIndex": [1, 1, 1, 2, 1],
        "Route": ["MBC", "MBC", "PFX", "MBC", "MBC"],
        "RouteStep": ["REW", "REW", "REW", "REW", "REW"],
        "Machine": ["MBC_REW_01", "MBC_REW_01", "PFX_REW_02", "MBC_REW_01", "MBC_REW_01"],
        "WorkTime": [120, 95, 60, 200, 50],
        "OperatorName": ["Alice", "Alice", "Bob", "Alice", "Carla"],
        "ErrorCode": ["E01", "E02", "E01", "E03", "E01"],
        "ErrorText": ["Soudure", "Connecteur", "Soudure", "Fissure", "Soudure"],
        "Comment": ["", "", "", "RAS", ""],
        "NodeName": ["NODE1", "NODE1", "NODE2", "NODE1", "NODE1"],
        "CreateTime": [
            "24-06-2026 08:55:11", "24-06-2026 09:10:00", "24-06-2026 10:00:00",
            "25-06-2026 14:30:00", "24-06-2026 08:00:00",
        ],
    })


@pytest.fixture
def qm_df() -> pd.DataFrame:
    return pd.DataFrame({
        "OrderNumber": ["SN001", "SN002", "SN003"],
        "SubAssembly": ["ASM1", "ASM2", "ASM1"],
        "SubOrderIndex": [1, 1, 2],
        "Route": ["MBC", "PFX", "MBC"],
        "RouteStep": ["REW", "REW", "REW"],
        "Machine": ["MBC_REW_01", "PFX_REW_02", "MBC_REW_01"],
        "OperatorName": ["Alice", "Bob", "Alice"],
        "QMUserName": ["QM_Diane", "QM_Eric", "QM_Diane"],
        "QMUserScanCode": ["QC001", "QC002", "QC001"],
        "Location_Dest": ["LOC_A", "LOC_B", "LOC_A"],
        "Route_Dest": ["MBC", "PFX", "MBC"],
        "RouteStep_Dest": ["OK", "OK", "SCRAP"],
        "OperatorComment": ["", "", "Rebut"],
        "NodeName": ["NODE1", "NODE2", "NODE1"],
        # écart de 3 à 7s par rapport à CAUSES pour le même évènement (SN001/SubOrderIndex=1)
        "CreateTime": ["24-06-2026 08:55:16", "24-06-2026 10:00:05", "25-06-2026 14:30:04"],
    })


@pytest.fixture
def production_df() -> pd.DataFrame:
    return pd.DataFrame({
        "OrderNumber": ["SN001", "SN002", "SN003", "SN004"],
        "SubOrderIndex": [1, 1, 2, 1],
        "Route": ["MBC", "PFX", "MBC", "MPB"],
        "RouteStep": ["PROD", "PROD", "PROD", "PROD"],
        # poste de PRODUCTION (différent du poste REW ci-dessus) : ne doit jamais
        # être confondu/joint avec la colonne Machine de CAUSES/QM.
        "Machine": ["LAD19_ETE_01", "PFX61_ETE_01", "LAD35_ETE_01", "MPB10_ETE_01"],
        "StartTime": [
            "24-06-2026 07:00:00", "24-06-2026 09:30:00", "25-06-2026 13:00:00", "26-06-2026 08:00:00",
        ],
        "CompleteTime": [
            "24-06-2026 07:05:00", "24-06-2026 09:35:00", "25-06-2026 13:05:00", "26-06-2026 08:05:00",
        ],
        "WorkTime": [300, 300, 300, 300],
        "DispositionCode": ["Rework", "Rework", "Rework", "Rework"],
        "StartedQuantity": [1, 1, 1, 1],
        "CompletedQuantity": [1, 1, 1, 1],
        "OperatorScanCode": ["Anonymous", "Anonymous", "Anonymous", "Anonymous"],
        "NodeName": ["PNODE1", "PNODE2", "PNODE1", "PNODE3"],
        "UserName": ["Anonymous", "Anonymous", "Anonymous", "Anonymous"],
        # écart de quelques heures avec le poste REW (dans la tolérance de 2 jours)
        "CreateTime": [
            "24-06-2026 07:05:00", "24-06-2026 09:35:00", "25-06-2026 13:05:00", "26-06-2026 08:05:00",
        ],
    })


@pytest.fixture(autouse=True)
def _disable_ollama_in_tests(monkeypatch):
    """Les tests ne doivent jamais dépendre d'un service Ollama réellement
    disponible (lenteur, non-déterminisme, échec sur une machine sans Ollama
    installé). On simule systématiquement son indisponibilité ; le
    comportement "pipeline continue sans IA" est ainsi exercé par tous les
    tests d'intégration."""
    from ai import ollama_service
    monkeypatch.setattr(
        ollama_service, "_is_ollama_reachable",
        lambda: (False, "Ollama désactivé dans les tests (mock)."),
    )


@pytest.fixture(autouse=True)
def _disable_dashboard_autoopen_in_tests(monkeypatch):
    """Les tests exécutent run_pipeline() directement (cf.
    test_integration_pipeline.py) : sans ce mock, chaque test ouvrirait une
    vraie fenêtre de navigateur sur le poste qui exécute la suite. On
    neutralise systématiquement l'ouverture automatique du dashboard.

    main.py fait `from dashboard.dashboard_generator import open_dashboard`
    (import par nom) : il faut donc patcher l'attribut sur les DEUX modules,
    celui d'origine et celui où le nom a été importé, sinon le mock ne
    s'applique pas à l'appel réellement effectué par run_pipeline()."""
    import main as main_module
    from dashboard import dashboard_generator
    monkeypatch.setattr(dashboard_generator, "open_dashboard", lambda path: None)
    monkeypatch.setattr(main_module, "open_dashboard", lambda path: None)


@pytest.fixture
def temp_project_dirs(tmp_path, monkeypatch):
    """Redirige tous les chemins de config vers un dossier temporaire, pour
    ne jamais écrire dans le vrai input_reports/archive_store/... du dépôt
    pendant les tests."""
    from config import config as cfg

    base = tmp_path / "leoni_test_project"
    base.mkdir()

    monkeypatch.setattr(cfg, "BASE_DIR", base)
    monkeypatch.setattr(cfg, "INPUT_DIR", base / "input_reports")
    monkeypatch.setattr(cfg, "ARCHIVE_DIR", base / "archive_store")
    monkeypatch.setattr(cfg, "CHARTS_DIR", base / "charts")
    monkeypatch.setattr(cfg, "REPORTS_DIR", base / "generated_reports")
    monkeypatch.setattr(cfg, "LOGS_DIR", base / "logs")
    monkeypatch.setattr(cfg, "DATA_DIR", base / "data")
    monkeypatch.setattr(cfg, "REWORK_HISTORY_FILE", base / "data" / "rework_history.parquet")
    monkeypatch.setattr(cfg, "REWORK_HISTORY_FILE_CSV_FALLBACK", base / "data" / "rework_history.csv")
    monkeypatch.setattr(cfg, "PROCESSED_FILES_LOG", base / "data" / "processed_files.json")
    monkeypatch.setattr(cfg, "ALL_DIRS", [
        cfg.INPUT_DIR, cfg.ARCHIVE_DIR, cfg.CHARTS_DIR, cfg.REPORTS_DIR, cfg.LOGS_DIR, cfg.DATA_DIR,
    ])
    monkeypatch.setattr(cfg, "LOG_FILE", cfg.LOGS_DIR / "test.log")
    cfg.ensure_directories_exist()

    yield cfg

    shutil.rmtree(base, ignore_errors=True)
