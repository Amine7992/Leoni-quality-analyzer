# analysis/line_analyzer.py
"""
Analyse par ligne de production (MBC, PFX, MPB - colonne `route`).

Distingue explicitement trois notions à ne jamais confondre :

- production_volume_by_line : volume observé par ligne dans les données
  disponibles. Tant qu'OK_PRODUCTS n'est pas fourni, ceci reste un volume
  d'ÉVÈNEMENTS REWORK (les seules données actuellement disponibles), pas un
  volume de production totale - la note le précise explicitement.
- rework_count_by_line : nombre d'évènements rework par ligne (toujours
  calculable avec les données actuelles).
- best_quality_rate_by_line : classement des lignes par taux de qualité
  (rework / production totale) - INCALCULABLE sans OK_PRODUCTS, retourne
  toujours None avec une note explicite, jamais de valeur inventée.
"""

from __future__ import annotations

import pandas as pd

from analysis._common import is_usable
from utils.logger import get_logger

log = get_logger("analysis.line_analyzer")

QUALITY_RATE_MISSING_NOTE = (
    "Le taux de qualité par ligne (rework / production totale) est incalculable "
    "sans le fichier OK_PRODUCTS : seul le volume de rework est connu à ce jour."
)


def rework_count_by_line(df: pd.DataFrame) -> dict:
    ok, note = is_usable(df, required_columns=["route"])
    if not ok:
        return {"available": False, "note": note}
    counts = df["route"].value_counts(dropna=True)
    return {"available": True, "counts": counts}


def production_volume_by_line(df: pd.DataFrame) -> dict:
    """Volume observé par ligne. Sans OK_PRODUCTS, c'est un volume de rework,
    pas un volume de production totale - la note le précise toujours."""
    ok, note = is_usable(df, required_columns=["route"])
    if not ok:
        return {"available": False, "note": note}
    counts = df["route"].value_counts(dropna=True)
    return {
        "available": True,
        "counts": counts,
        "note": (
            "Volume d'évènements REWORK par ligne (pas un volume de production "
            "totale : OK_PRODUCTS non disponible)."
        ),
    }


def best_quality_rate_by_line(df: pd.DataFrame) -> dict:
    return {"available": False, "note": QUALITY_RATE_MISSING_NOTE, "ranking": None}
