# analysis/kpi_analyzer.py
"""
KPI globaux calculés sur la table REWORK unifiée.

Choix de conception assumé : le projet ne traite QUE les évènements REWORK
(câblages défectueux/KO). Les câblages OK ne sont ni fournis ni requis (trop
volumineux pour être intégrés au dataset) : il n'existe donc aucune notion de
taux de rework global (rework / production totale) ni d'équilibrage OK/KO
dans ce module. Tous les KPI ci-dessous portent uniquement sur le volume et
la répartition des évènements KO connus.
"""

from __future__ import annotations

import pandas as pd

from config import config
from utils.logger import get_logger

log = get_logger("analysis.kpi_analyzer")


def compute_global_kpis(df: pd.DataFrame, sources_present: list[str] | None = None, sources_missing: list[str] | None = None) -> dict:
    """Calcule les KPI globaux disponibles à partir des évènements REWORK (KO).

    `sources_present`/`sources_missing` (types de fichiers du dernier lot
    fusionné) sont facultatifs et servent uniquement à documenter la
    couverture des données dans le résultat.
    """
    sources_present = sources_present or []
    sources_missing = sources_missing or []

    if df is None or df.empty:
        return {
            "available": False,
            "note": "Aucun évènement REWORK disponible pour calculer les KPI.",
        }

    total_rework_events = len(df)
    unique_order_numbers = df["order_number"].nunique(dropna=True) if "order_number" in df.columns else 0

    period_start = df["create_time"].min() if "create_time" in df.columns else pd.NaT
    period_end = df["create_time"].max() if "create_time" in df.columns else pd.NaT

    lines_covered = sorted(
        set(df["route"].dropna().unique()) & set(config.PRODUCTION_LINES)
    ) if "route" in df.columns else []

    lines_unknown = sorted(
        set(df["route"].dropna().unique()) - set(config.PRODUCTION_LINES)
    ) if "route" in df.columns else []

    has_causes = "error_code" in df.columns and df["error_code"].notna().any()
    has_qm = "qm_user_name" in df.columns and df["qm_user_name"].notna().any()
    has_production = "machine_production" in df.columns and df["machine_production"].notna().any()

    return {
        "available": True,
        "total_rework_events": total_rework_events,
        "unique_order_numbers": int(unique_order_numbers),
        "period_start": period_start,
        "period_end": period_end,
        "lines_covered": lines_covered,
        "lines_unknown": lines_unknown,
        "data_coverage": {
            "causes_diagnostic_available": bool(has_causes),
            "qm_validation_available": bool(has_qm),
            "production_log_available": bool(has_production),
        },
        "sources_present_last_batch": sources_present,
        "sources_missing_last_batch": sources_missing,
    }
