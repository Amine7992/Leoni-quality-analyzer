# excel/file_identifier.py
"""
Identification du type d'un fichier Excel EXCLUSIVEMENT par l'ensemble des
colonnes qu'il contient. Aucune regex ou heuristique sur le nom de fichier :
les exports LEPS n'ont aucun nom fixe ou prévisible.
"""

from __future__ import annotations

import pandas as pd

from config import config
from utils.logger import get_logger

log = get_logger("excel.file_identifier")


def identify_file_type(columns: list[str] | set[str] | pd.Index) -> str:
    """
    Détermine le type de fichier à partir de son ensemble de colonnes.

    Chaque type possède une signature = sous-ensemble de colonnes qui, si
    toutes présentes, suffit à reconnaître le type. Si plusieurs signatures
    correspondent (ne devrait pas arriver avec les signatures actuelles),
    on retient la plus spécifique (la plus grande) et on logue un avertissement
    d'ambiguïté. Si aucune signature ne correspond, retourne FILE_TYPE_UNKNOWN.
    """
    column_set = set(columns)

    matches = [
        (file_type, signature)
        for file_type, signature in config.FILE_TYPE_SIGNATURES.items()
        if signature.issubset(column_set)
    ]

    if not matches:
        log.warning(
            "Aucune signature de type ne correspond aux colonnes fournies (%d colonnes). "
            "Fichier classé UNKNOWN.",
            len(column_set),
        )
        return config.FILE_TYPE_UNKNOWN

    if len(matches) > 1:
        matches.sort(key=lambda m: len(m[1]), reverse=True)
        chosen_type = matches[0][0]
        other_types = [m[0] for m in matches[1:]]
        log.warning(
            "Ambiguïté d'identification : les signatures de %s correspondent aussi. "
            "Type retenu (signature la plus spécifique) : %s.",
            other_types, chosen_type,
        )
        return chosen_type

    return matches[0][0]


def identify_dataframe(df: pd.DataFrame) -> str:
    """Raccourci pour identifier directement à partir d'un DataFrame déjà chargé."""
    return identify_file_type(df.columns)
