# tests/test_analysis_modules.py
import pandas as pd

from analysis import cause_analyzer, line_analyzer, operator_analyzer
from anomaly.anomaly_detector import ELIGIBLE_DIMENSIONS, detect_dimension_anomalies
from comparison.comparison_engine import compare_counts_by_dimension


def _unified_sample():
    return pd.DataFrame({
        "order_number": ["SN1", "SN2", "SN3", "SN4"],
        "route": ["MBC", "MBC", "PFX", "PFX"],
        "machine_production": ["M1", "M1", "M2", "M2"],
        "machine_rew": ["R1", "R1", "R2", None],
        "operator_name": ["Alice", "Anonymous", None, "Bob"],
        "error_code": ["E01", "E01", None, "E02"],
        "error_text": ["Soudure", "Soudure", None, "Fissure"],
    })


def test_operator_analyzer_excludes_anonymous_and_reports_coverage():
    df = _unified_sample()
    result = operator_analyzer.rework_by_operator(df)
    assert result["available"] is True
    assert "Anonymous" not in result["counts"].index
    assert result["identified_events"] == 2  # Alice, Bob
    assert result["coverage_rate_pct"] == 50.0


def test_line_analyzer_rework_count_by_line():
    df = _unified_sample()
    result = line_analyzer.rework_count_by_line(df)
    assert result["available"] is True
    assert result["counts"]["MBC"] == 2
    assert result["counts"]["PFX"] == 2


def test_cause_analyzer_handles_missing_causes_file():
    df = pd.DataFrame({"order_number": ["SN1"], "route": ["MBC"]})  # pas de error_code
    result = cause_analyzer.top_causes(df)
    assert result["available"] is False
    assert "CAUSES" in result["note"]


def test_operator_dimension_never_eligible_for_anomaly_detection():
    assert "operator_name" not in ELIGIBLE_DIMENSIONS
    result = detect_dimension_anomalies({"available": True, "comparison": pd.DataFrame()}, "operator_name")
    assert result["available"] is False


def test_comparison_engine_never_assumes_which_dataset_is_recent():
    current = _unified_sample()
    reference = _unified_sample().iloc[:2]
    result = compare_counts_by_dimension(current, reference, "route")
    assert result["available"] is True
    comparison = result["comparison"]
    assert comparison.loc["MBC", "reference_count"] == 2
    assert comparison.loc["PFX", "reference_count"] == 0
