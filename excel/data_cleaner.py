# excel/data_cleaner.py
"""
Nettoyage d'un DataFrame déjà identifié et validé :
- parsing des colonnes de date (format dd-mm-yyyy hh:mm:ss)
- trim des colonnes texte
- suppression des lignes sans numéro de série (OrderNumber)
- ajout des colonnes de provenance (source_file, source_type)

Chaque fonction est pure (retourne un nouveau DataFrame, ne modifie pas
l'original en place) pour rester testable indépendamment.
"""

from __future__ import annotations

import pandas as pd

from config import config
from utils.logger import get_logger

log = get_logger("excel.data_cleaner")


def parse_dates(df: pd.DataFrame) -> pd.DataFrame:
    """Convertit les colonnes de date connues en datetime. Les valeurs qui ne
    respectent pas le format attendu deviennent NaT (jamais d'exception)."""
    df = df.copy()
    for col in config.DATE_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], format=config.DATE_FORMAT, errors="coerce")
    return df


def trim_text_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Supprime les espaces superflus en début/fin des colonnes texte (object)."""
    df = df.copy()
    text_columns = df.select_dtypes(include=["object", "str"]).columns
    for col in text_columns:
        df[col] = df[col].apply(lambda v: v.strip() if isinstance(v, str) else v)
    return df


def drop_rows_without_serial_number(df: pd.DataFrame) -> pd.DataFrame:
    """Supprime les lignes sans OrderNumber : sans numéro de série, un évènement
    ne peut être rattaché à aucun produit et est inutilisable pour l'historique."""
    if config.SERIAL_NUMBER_COLUMN not in df.columns:
        return df.copy()

    before = len(df)
    cleaned = df.dropna(subset=[config.SERIAL_NUMBER_COLUMN]).copy()
    dropped = before - len(cleaned)
    if dropped > 0:
        log.info("%d ligne(s) supprimée(s) : %s manquant.", dropped, config.SERIAL_NUMBER_COLUMN)
    return cleaned


def add_provenance(df: pd.DataFrame, source_file: str, source_type: str) -> pd.DataFrame:
    """Ajoute les colonnes de traçabilité source_file / source_type / import_date.
    Ces colonnes ne sont jamais utilisées pour la déduplication, uniquement pour
    savoir d'où vient chaque ligne."""
    df = df.copy()
    df["source_file"] = source_file
    df["source_type"] = source_type
    df["import_date"] = pd.Timestamp.now()
    return df


def clean_dataframe(df: pd.DataFrame, source_file: str, source_type: str) -> pd.DataFrame:
    """Pipeline complet de nettoyage, dans l'ordre : dates -> trim -> serial -> provenance."""
    df = parse_dates(df)
    df = trim_text_columns(df)
    df = drop_rows_without_serial_number(df)
    df = add_provenance(df, source_file=source_file, source_type=source_type)
    return df
