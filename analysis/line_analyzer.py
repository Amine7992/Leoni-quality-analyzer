# analysis/line_analyzer.py
"""
Analyse par ligne de production (MBC, PFX, MPB - colonne `route`).

Le projet ne traite que les évènements REWORK (câblages KO) : il n'existe
aucun taux de qualité par ligne (rework / production totale), puisqu'aucun
volume de production totale (câblages OK) n'est fourni ni requis. La seule
métrique disponible est le nombre d'évènements rework par ligne.
"""

from __future__ import annotations

import pandas as pd

from analysis._common import is_usable
from utils.logger import get_logger

log = get_logger("analysis.line_analyzer")


def rework_count_by_line(df: pd.DataFrame) -> dict:
    ok, note = is_usable(df, required_columns=["route"])
    if not ok:
        return {"available": False, "note": note}
    counts = df["route"].value_counts(dropna=True)
    return {"available": True, "counts": counts}
