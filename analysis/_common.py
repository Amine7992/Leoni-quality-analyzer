# analysis/_common.py
"""Petites conventions partagées par tous les modules d'analyse.

Chaque analyseur retourne un dict avec au minimum la clé "available" (bool).
Quand available=False, "note" explique pourquoi (jamais de valeur inventée
pour compenser une donnée manquante).
"""

from __future__ import annotations

import pandas as pd


def empty_result(note: str) -> dict:
    return {"available": False, "note": note}


def is_usable(df: pd.DataFrame | None, required_columns: list[str] | None = None) -> tuple[bool, str]:
    """Vérifie qu'un DataFrame est exploitable pour une analyse donnée. Retourne
    (ok, note_si_non_ok)."""
    if df is None or df.empty:
        return False, "Aucune donnée disponible pour cette analyse."
    if required_columns:
        present = [c for c in required_columns if c in df.columns and df[c].notna().any()]
        if not present:
            return False, (
                f"Aucune des colonnes nécessaires ({', '.join(required_columns)}) n'est "
                "renseignée dans les données disponibles."
            )
    return True, ""
