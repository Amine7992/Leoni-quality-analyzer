# analysis/machine_analyzer.py
"""
Analyse par machine. Distingue explicitement deux notions de "machine" -
jamais confondues, jamais fusionnées entre elles :

- machine_production : poste de production où le défaut a été détecté
  (colonne Machine de PRODUCTION_LOG).
- machine_rew : poste REW dédié où la cause a été diagnostiquée
  (colonne Machine de CAUSES/QM_VALIDATION).
"""

from __future__ import annotations

import pandas as pd

from analysis._common import is_usable
from utils.logger import get_logger

log = get_logger("analysis.machine_analyzer")


def rework_by_production_machine(df: pd.DataFrame, top_n: int | None = None) -> dict:
    ok, note = is_usable(df, required_columns=["machine_production"])
    if not ok:
        return {"available": False, "note": note}
    counts = df["machine_production"].value_counts(dropna=True)
    if top_n:
        counts = counts.head(top_n)
    return {"available": True, "counts": counts}


def rework_by_rew_station(df: pd.DataFrame, top_n: int | None = None) -> dict:
    ok, note = is_usable(df, required_columns=["machine_rew"])
    if not ok:
        return {"available": False, "note": note}
    counts = df["machine_rew"].value_counts(dropna=True)
    if top_n:
        counts = counts.head(top_n)
    return {"available": True, "counts": counts}
