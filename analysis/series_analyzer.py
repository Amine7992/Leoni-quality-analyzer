# analysis/series_analyzer.py
"""Historique par numéro de série (order_number)."""

from __future__ import annotations

import pandas as pd

from analysis._common import is_usable
from utils.logger import get_logger

log = get_logger("analysis.series_analyzer")


def get_series_history(df: pd.DataFrame, order_number: str) -> dict:
    """Retourne l'historique complet (tous évènements rework) d'un numéro de
    série donné, trié chronologiquement."""
    ok, note = is_usable(df, required_columns=["order_number"])
    if not ok:
        return {"available": False, "note": note}

    events = df[df["order_number"] == order_number].sort_values("create_time")
    if events.empty:
        return {
            "available": False,
            "note": f"Aucun évènement rework trouvé pour le numéro de série '{order_number}'.",
        }

    return {
        "available": True,
        "order_number": order_number,
        "event_count": len(events),
        "events": events,
        "first_event": events["create_time"].min(),
        "last_event": events["create_time"].max(),
    }


def series_with_most_rework(df: pd.DataFrame, top_n: int = 10) -> dict:
    """Numéros de série ayant subi le plus d'évènements rework (repasses
    multiples) - utile pour repérer les produits problématiques récurrents."""
    ok, note = is_usable(df, required_columns=["order_number"])
    if not ok:
        return {"available": False, "note": note}

    counts = df["order_number"].value_counts().head(top_n)
    return {"available": True, "counts": counts}
