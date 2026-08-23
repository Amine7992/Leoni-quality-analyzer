# comparison/comparison_engine.py
"""
Comparaison entre deux ensembles de données EXPLICITEMENT fournis par
l'appelant (ex: période courante vs historique antérieur). Ne suppose
JAMAIS qu'un fichier ou un sous-ensemble est "le plus récent" - c'est
toujours à l'appelant de désigner `current` et `reference`.
"""

from __future__ import annotations

import pandas as pd

from utils.logger import get_logger

log = get_logger("comparison.comparison_engine")


def compare_totals(current_df: pd.DataFrame, reference_df: pd.DataFrame) -> dict:
    """Compare le nombre total d'évènements entre deux ensembles."""
    current_count = len(current_df) if current_df is not None else 0
    reference_count = len(reference_df) if reference_df is not None else 0

    absolute_diff = current_count - reference_count
    pct_diff = _safe_pct_change(current_count, reference_count)

    return {
        "available": True,
        "current_count": current_count,
        "reference_count": reference_count,
        "absolute_diff": absolute_diff,
        "pct_diff": pct_diff,
    }


def compare_counts_by_dimension(current_df: pd.DataFrame, reference_df: pd.DataFrame, column: str) -> dict:
    """Compare la répartition par dimension (machine, ligne, opératrice, cause...)
    entre deux ensembles. Retourne un DataFrame indexé par valeur de la dimension
    avec current_count, reference_count, absolute_diff, pct_diff."""
    if current_df is None or column not in current_df.columns:
        return {"available": False, "note": f"Colonne '{column}' absente de l'ensemble courant."}
    if reference_df is None or column not in reference_df.columns:
        return {"available": False, "note": f"Colonne '{column}' absente de l'ensemble de référence."}

    current_counts = current_df[column].value_counts(dropna=True)
    reference_counts = reference_df[column].value_counts(dropna=True)

    comparison = pd.DataFrame({
        "current_count": current_counts,
        "reference_count": reference_counts,
    }).fillna(0).astype({"current_count": int, "reference_count": int})

    comparison["absolute_diff"] = comparison["current_count"] - comparison["reference_count"]
    comparison["pct_diff"] = comparison.apply(
        lambda row: _safe_pct_change(row["current_count"], row["reference_count"]), axis=1
    )
    comparison = comparison.sort_values("current_count", ascending=False)

    return {"available": True, "comparison": comparison}


def _safe_pct_change(current: float, reference: float) -> float | None:
    """Variation relative en %, ou None si la référence vaut 0 (division impossible
    - jamais d'invention d'un pourcentage arbitraire)."""
    if reference == 0:
        return None
    return round((current - reference) / reference * 100, 1)
