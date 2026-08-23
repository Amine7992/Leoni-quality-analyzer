# tests/test_merge.py
"""
Tests de la stratégie de fusion (cf. merge/data_merger.py) : le point le
plus sensible du projet. Vérifie en particulier :
- que machine_production et machine_rew ne sont jamais confondues,
- qu'aucune ligne n'est perdue silencieusement (y compris les cas
  many-to-one et les lignes sans correspondance dans la tolérance),
- que le pipeline fonctionne en mode dégradé (1 ou 2 sources sur 3).
"""

import pandas as pd
import pytest

from excel.data_cleaner import clean_dataframe
from merge.data_merger import merge_all_sources


@pytest.fixture
def cleaned_causes(causes_df):
    return clean_dataframe(causes_df, source_file="causes.xlsx", source_type="CAUSES")


@pytest.fixture
def cleaned_qm(qm_df):
    return clean_dataframe(qm_df, source_file="qm.xlsx", source_type="QM_VALIDATION")


@pytest.fixture
def cleaned_production(production_df):
    return clean_dataframe(production_df, source_file="production.xlsx", source_type="PRODUCTION_LOG")


def test_merge_all_three_sources_loses_no_rows(cleaned_causes, cleaned_qm, cleaned_production):
    unified, stats = merge_all_sources(cleaned_causes, cleaned_qm, cleaned_production)

    # 4 lignes production (jointure gauche stricte) + 1 ligne CAUSES orpheline
    # (SN001/SubOrderIndex=1 a 2 évènements CAUSES mais 1 seule ligne PRODUCTION_LOG :
    # la 2e ligne CAUSES ne doit jamais être supprimée silencieusement).
    assert len(unified) == 5
    assert stats.rew_rows_unmatched_to_production == 1
    assert stats.sources_present == ["CAUSES", "QM_VALIDATION", "PRODUCTION_LOG"]
    assert stats.sources_missing == []


def test_merge_never_joins_on_machine_column(cleaned_causes, cleaned_qm, cleaned_production):
    """Le piège central : machine_production (poste de production) et
    machine_rew (poste REW) ne représentent pas le même poste physique et ne
    doivent jamais être fusionnées/confondues entre elles."""
    unified, _ = merge_all_sources(cleaned_causes, cleaned_qm, cleaned_production)

    sn001_row = unified[(unified["order_number"] == "SN001") & unified["machine_production"].notna()].iloc[0]
    assert sn001_row["machine_production"] == "LAD19_ETE_01"
    assert sn001_row["machine_rew"] == "MBC_REW_01"
    assert sn001_row["machine_production"] != sn001_row["machine_rew"]


def test_merge_preserves_causes_qm_time_gap(cleaned_causes, cleaned_qm, cleaned_production):
    unified, _ = merge_all_sources(cleaned_causes, cleaned_qm, cleaned_production)
    sn001_row = unified[(unified["order_number"] == "SN001") & unified["machine_production"].notna()].iloc[0]
    assert sn001_row["qm_user_name"] == "QM_Diane"
    assert (sn001_row["qm_create_time"] - sn001_row["causes_create_time"]).total_seconds() == pytest.approx(5, abs=1)


def test_merge_row_without_production_match_has_no_production_fields(cleaned_causes, cleaned_qm, cleaned_production):
    unified, _ = merge_all_sources(cleaned_causes, cleaned_qm, cleaned_production)
    orphan = unified[unified["machine_production"].isna()]
    assert len(orphan) == 1
    assert orphan.iloc[0]["order_number"] == "SN001"
    assert orphan.iloc[0]["machine_rew"] == "MBC_REW_01"


def test_merge_production_only_row_without_rew_data(cleaned_causes, cleaned_qm, cleaned_production):
    unified, _ = merge_all_sources(cleaned_causes, cleaned_qm, cleaned_production)
    sn004 = unified[unified["order_number"] == "SN004"]
    assert len(sn004) == 1
    assert sn004.iloc[0]["machine_production"] == "MPB10_ETE_01"
    assert pd.isna(sn004.iloc[0]["machine_rew"])
    assert pd.isna(sn004.iloc[0]["error_code"])


def test_degraded_mode_only_production(cleaned_production):
    unified, stats = merge_all_sources(None, None, cleaned_production)
    assert len(unified) == len(cleaned_production)
    assert stats.sources_present == ["PRODUCTION_LOG"]
    assert stats.sources_missing == ["CAUSES", "QM_VALIDATION"]
    assert unified["machine_rew"].isna().all()


def test_degraded_mode_only_causes(cleaned_causes):
    unified, stats = merge_all_sources(cleaned_causes, None, None)
    assert len(unified) == len(cleaned_causes)
    assert stats.sources_present == ["CAUSES"]
    assert unified["machine_production"].isna().all()
    assert unified["error_code"].notna().any()


def test_degraded_mode_no_sources():
    from models import rework_event
    unified, stats = merge_all_sources(None, None, None)
    assert unified.empty
    assert list(unified.columns) == rework_event.ALL_COLUMNS
    assert stats.sources_present == []


def test_provenance_never_lost(cleaned_causes, cleaned_qm, cleaned_production):
    unified, _ = merge_all_sources(cleaned_causes, cleaned_qm, cleaned_production)
    assert unified["source_files"].apply(len).gt(0).all()
    assert unified["source_types"].apply(len).gt(0).all()
