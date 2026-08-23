# analysis/rework_analyzer.py
"""Comptages et évolution transverses du rework (toutes dimensions confondues)."""

from __future__ import annotations

import pandas as pd

from analysis._common import is_usable
from utils.logger import get_logger

log = get_logger("analysis.rework_analyzer")


def count_total(df: pd.DataFrame) -> dict:
    ok, note = is_usable(df)
    if not ok:
        return {"available": False, "note": note}
    return {"available": True, "total_events": len(df)}


def evolution_over_time(df: pd.DataFrame, freq: str = "D") -> dict:
    """Évolution du nombre d'évènements rework par période (freq pandas :
    'D' jour, 'W' semaine, 'ME' mois...)."""
    ok, note = is_usable(df, required_columns=["create_time"])
    if not ok:
        return {"available": False, "note": note}

    series = df.dropna(subset=["create_time"]).set_index("create_time").resample(freq).size()
    return {
        "available": True,
        "freq": freq,
        "series": series,
        "excluded_rows_missing_date": int(df["create_time"].isna().sum()),
    }


def counts_by_disposition_code(df: pd.DataFrame) -> dict:
    ok, note = is_usable(df, required_columns=["disposition_code"])
    if not ok:
        return {"available": False, "note": note}
    counts = df["disposition_code"].value_counts(dropna=True)
    return {"available": True, "counts": counts}
