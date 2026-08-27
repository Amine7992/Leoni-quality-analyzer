# tests/test_history.py
"""Vérifie que l'historique préserve le typage datetime après chaque étape,
y compris la concaténation avec un historique vide (exigence explicite du
cahier des charges), et que la déduplication fonctionne correctement."""

import pandas as pd

from history.rework_history import append_events, deduplicate, last_batch, load_history
from merge.data_merger import merge_all_sources
from models import rework_event
from excel.data_cleaner import clean_dataframe


def _unified_events(causes_df, qm_df, production_df):
    cleaned_causes = clean_dataframe(causes_df, "causes.xlsx", "CAUSES")
    cleaned_qm = clean_dataframe(qm_df, "qm.xlsx", "QM_VALIDATION")
    cleaned_production = clean_dataframe(production_df, "production.xlsx", "PRODUCTION_LOG")
    unified, _ = merge_all_sources(cleaned_causes, cleaned_qm, cleaned_production)
    return unified


def test_load_history_empty_has_correct_dtypes(temp_project_dirs):
    history = load_history()
    assert history.empty
    for col in rework_event.DATETIME_COLUMNS:
        assert pd.api.types.is_datetime64_any_dtype(history[col])


def test_append_to_empty_history_keeps_datetime_dtype(temp_project_dirs, causes_df, qm_df, production_df):
    unified = _unified_events(causes_df, qm_df, production_df)
    result = append_events(unified)

    for col in rework_event.DATETIME_COLUMNS:
        assert pd.api.types.is_datetime64_any_dtype(result[col]), f"{col} n'est plus en datetime après concaténation."
    assert len(result) == len(unified)


def test_append_twice_deduplicates(temp_project_dirs, causes_df, qm_df, production_df):
    unified = _unified_events(causes_df, qm_df, production_df)

    first = append_events(unified)
    second = append_events(unified)  # même lot réinjecté -> ne doit pas dupliquer

    assert len(second) == len(first)
    for col in rework_event.DATETIME_COLUMNS:
        assert pd.api.types.is_datetime64_any_dtype(second[col])


def test_deduplicate_keeps_most_recent_import():
    df = pd.DataFrame({
        "order_number": ["SN001", "SN001"],
        "sub_order_index": [1, 1],
        "machine_rew": ["MBC_REW_01", "MBC_REW_01"],
        "create_time": [pd.Timestamp("2026-06-24 08:55:11")] * 2,
        "import_date": [pd.Timestamp("2026-06-24 09:00:00"), pd.Timestamp("2026-06-25 09:00:00")],
        "error_code": ["E01", "E01_updated"],
    })
    result = deduplicate(df)
    assert len(result) == 1
    assert result.iloc[0]["error_code"] == "E01_updated"


def test_last_batch_returns_none_when_history_empty():
    assert last_batch(pd.DataFrame(columns=["import_date"])) is None


def test_last_batch_isolates_most_recent_import_only():
    df = pd.DataFrame({
        "order_number": ["SN_W1_A", "SN_W1_B", "SN_W2_A"],
        # Lot 1 importé le 20/06 (2 fichiers à quelques secondes d'écart),
        # lot 2 importé le 27/06 : last_batch() ne doit renvoyer que le lot 2.
        "import_date": [
            pd.Timestamp("2026-06-20 09:55:00"),
            pd.Timestamp("2026-06-20 09:55:04"),
            pd.Timestamp("2026-06-27 10:02:00"),
        ],
    })
    result = last_batch(df)
    assert list(result["order_number"]) == ["SN_W2_A"]


def test_last_batch_groups_files_of_the_same_batch_within_tolerance():
    df = pd.DataFrame({
        "order_number": ["SN_CAUSES", "SN_QM", "SN_PRODUCTION"],
        # 3 fichiers du même lot, traités à quelques secondes d'écart : tous
        # doivent être considérés comme faisant partie du "dernier lot".
        "import_date": [
            pd.Timestamp("2026-06-27 10:02:00"),
            pd.Timestamp("2026-06-27 10:02:03"),
            pd.Timestamp("2026-06-27 10:02:09"),
        ],
    })
    result = last_batch(df)
    assert len(result) == 3
