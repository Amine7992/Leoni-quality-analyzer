# tests/test_kpi_analyzer.py
from analysis.kpi_analyzer import compute_global_kpis
from excel.data_cleaner import clean_dataframe
from merge.data_merger import merge_all_sources


def test_kpis_empty_dataframe():
    import pandas as pd
    result = compute_global_kpis(pd.DataFrame())
    assert result["available"] is False
    assert result["rework_rate_global"] is None


def test_rework_rate_always_none_without_ok_products(causes_df, qm_df, production_df):
    cleaned_causes = clean_dataframe(causes_df, "causes.xlsx", "CAUSES")
    cleaned_qm = clean_dataframe(qm_df, "qm.xlsx", "QM_VALIDATION")
    cleaned_production = clean_dataframe(production_df, "production.xlsx", "PRODUCTION_LOG")
    unified, stats = merge_all_sources(cleaned_causes, cleaned_qm, cleaned_production)

    result = compute_global_kpis(unified, stats.sources_present, stats.sources_missing)

    assert result["available"] is True
    assert result["rework_rate_global"] is None
    assert "OK_PRODUCTS" in result["rework_rate_note"]
    assert result["total_rework_events"] == len(unified)
    assert set(result["lines_covered"]) <= {"MBC", "PFX", "MPB"}
