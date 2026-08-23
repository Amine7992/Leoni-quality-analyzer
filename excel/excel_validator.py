# excel/excel_validator.py
"""
Validation non bloquante d'un DataFrame déjà identifié.
Ne lève jamais d'exception : retourne toujours une liste d'issues (vide si
tout est conforme). Un fichier avec des issues reste exploitable ; c'est
à l'appelant de décider comment réagir (log, note dans le rapport, etc.).
"""

from __future__ import annotations

import pandas as pd

from config import config
from utils.logger import get_logger

log = get_logger("excel.excel_validator")


def validate_dataframe(df: pd.DataFrame, file_type: str) -> list[str]:
    """Retourne la liste des problèmes détectés (colonnes manquantes, lignes sans
    numéro de série, DataFrame vide...). Ne modifie jamais le DataFrame."""
    issues: list[str] = []

    if df is None or df.empty:
        issues.append("Le fichier ne contient aucune ligne de données exploitable.")
        return issues

    if file_type == config.FILE_TYPE_UNKNOWN:
        issues.append(
            "Type de fichier non reconnu (aucune signature de colonnes ne correspond) : "
            "ce fichier ne sera pas intégré à l'analyse."
        )
        return issues

    expected = config.EXPECTED_COLUMNS.get(file_type, [])
    present = set(df.columns)
    missing = [c for c in expected if c not in present]
    if missing:
        issues.append(
            f"Colonnes attendues absentes pour le type {file_type} : {', '.join(missing)}."
        )

    common_missing = [c for c in config.COMMON_REQUIRED_COLUMNS if c not in present]
    if common_missing:
        issues.append(
            f"Colonnes communes du socle de fusion absentes : {', '.join(common_missing)}."
        )

    if config.SERIAL_NUMBER_COLUMN in df.columns:
        n_missing_serial = df[config.SERIAL_NUMBER_COLUMN].isna().sum()
        if n_missing_serial > 0:
            issues.append(
                f"{n_missing_serial} ligne(s) sans numéro de série "
                f"({config.SERIAL_NUMBER_COLUMN}) : elles seront exclues du traitement."
            )

    for col in config.DATE_COLUMNS:
        if col in df.columns:
            parsed = pd.to_datetime(df[col], format=config.DATE_FORMAT, errors="coerce")
            n_bad = parsed.isna().sum() - df[col].isna().sum()
            if n_bad > 0:
                issues.append(
                    f"{n_bad} valeur(s) de la colonne '{col}' ne respectent pas le format "
                    f"de date attendu ({config.DATE_FORMAT}) et seront traitées comme manquantes."
                )

    if issues:
        log.info("Validation de type %s : %d problème(s) détecté(s).", file_type, len(issues))
    return issues
