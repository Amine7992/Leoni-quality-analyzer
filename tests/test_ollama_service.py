# tests/test_ollama_service.py
"""
Vérifie que le pipeline IA ne bloque jamais rien : Ollama indisponible ->
AIInsight indisponible avec une raison explicite. Vérifie aussi la
sérialisation JSON du résumé structuré, notamment pour les Series à
MultiIndex (ex: Pareto des causes indexé par (error_code, error_text)),
qui a été une régression réelle rencontrée pendant le développement.
"""

import json

import pandas as pd

from ai.ollama_service import _json_default, build_structured_summary, request_ai_insight
from models.ai_insight import AIInsight


def test_request_ai_insight_unavailable_does_not_raise():
    # La fixture autouse _disable_ollama_in_tests simule l'indisponibilité.
    result = request_ai_insight({"kpis": {}})
    assert isinstance(result, AIInsight)
    assert result.available is False
    assert result.unavailable_reason


def test_structured_summary_serializes_multiindex_series():
    counts = pd.Series(
        [3, 1],
        index=pd.MultiIndex.from_tuples([("E01", "Soudure"), ("E02", "Connecteur")], names=["error_code", "error_text"]),
    )
    summary = build_structured_summary(kpis={"total": 4}, rankings={"top_causes": counts}, anomalies=[])
    # Ne doit jamais lever TypeError ("keys must be str...") comme observé
    # avant la correction de _json_default.
    payload = json.dumps(summary, default=_json_default)
    parsed = json.loads(payload)
    assert parsed["rankings"]["top_causes"] == {"('E01', 'Soudure')": 3, "('E02', 'Connecteur')": 1}


def test_structured_summary_serializes_timestamps_and_numpy_scalars():
    import numpy as np
    summary = {
        "period_start": pd.Timestamp("2026-06-24 08:55:11"),
        "total": np.int64(42),
    }
    payload = json.dumps(summary, default=_json_default)
    parsed = json.loads(payload)
    assert parsed["period_start"] == "2026-06-24T08:55:11"
    assert parsed["total"] == 42
