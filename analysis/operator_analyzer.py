# analysis/operator_analyzer.py
"""
Analyse par opératrice/opérateur (colonne `operator_name`, issue de CAUSES).

Exclut systématiquement la valeur sentinelle "Anonymous" (rencontrée dans
PRODUCTION_LOG où UserName/OperatorScanCode ne sont jamais renseignés) et
indique toujours le taux de couverture (part des évènements avec une
opératrice réellement identifiée), pour ne jamais laisser croire que le
classement couvre 100% des évènements.
"""

from __future__ import annotations

import pandas as pd

from analysis._common import is_usable
from config import config
from utils.logger import get_logger

log = get_logger("analysis.operator_analyzer")


def rework_by_operator(df: pd.DataFrame, top_n: int | None = None) -> dict:
    ok, note = is_usable(df, required_columns=["operator_name"])
    if not ok:
        return {"available": False, "note": note}

    total = len(df)
    identified = df[
        df["operator_name"].notna() & (df["operator_name"] != config.ANONYMOUS_OPERATOR_VALUE)
    ]
    coverage_rate = round(len(identified) / total * 100, 1) if total else 0.0

    counts = identified["operator_name"].value_counts()
    if top_n:
        counts = counts.head(top_n)

    return {
        "available": True,
        "counts": counts,
        "coverage_rate_pct": coverage_rate,
        "identified_events": len(identified),
        "total_events": total,
        "note": (
            f"{coverage_rate}% des évènements ont une opératrice identifiée "
            f"(hors valeur '{config.ANONYMOUS_OPERATOR_VALUE}' et valeurs manquantes)."
        ),
    }
