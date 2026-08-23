# analysis/cause_analyzer.py
"""
Analyse des causes de rework (error_code / error_text, issues de CAUSES).

Ne devine jamais une cause : si le fichier CAUSES est absent du lot, toutes
les fonctions retournent `available=False` avec une note explicite plutôt
que d'inventer ou d'approximer une répartition de causes.
"""

from __future__ import annotations

import pandas as pd

from analysis._common import is_usable
from utils.logger import get_logger

log = get_logger("analysis.cause_analyzer")


def top_causes(df: pd.DataFrame, top_n: int | None = None) -> dict:
    ok, note = is_usable(df, required_columns=["error_code"])
    if not ok:
        return {"available": False, "note": "Fichier CAUSES indisponible : aucune cause de rework ne peut être analysée."}

    valid = df.dropna(subset=["error_code"])
    counts = valid.groupby(["error_code", "error_text"], dropna=False).size().sort_values(ascending=False)
    if top_n:
        counts = counts.head(top_n)

    return {
        "available": True,
        "counts": counts,
        "identified_events": len(valid),
        "total_events": len(df),
    }


def pareto_causes(df: pd.DataFrame) -> dict:
    """Analyse de Pareto : fréquence cumulée des causes (80/20)."""
    result = top_causes(df)
    if not result["available"]:
        return result

    counts = result["counts"].reset_index(name="count")
    counts["cumulative_pct"] = (counts["count"].cumsum() / counts["count"].sum() * 100).round(1)

    return {
        "available": True,
        "pareto": counts,
        "identified_events": result["identified_events"],
        "total_events": result["total_events"],
    }
