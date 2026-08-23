# excel/excel_reader.py
"""Lecture des fichiers Excel LEPS + calcul de checksum SHA-256 (déduplication de fichiers)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

from config import config
from utils.logger import get_logger

log = get_logger("excel.excel_reader")


def compute_checksum(filepath: Path) -> str:
    """SHA-256 du contenu binaire du fichier, pour détecter les fichiers déjà traités
    même si redéposés sous un nom différent."""
    sha256 = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def read_excel_file(filepath: Path) -> pd.DataFrame:
    """
    Lit un fichier Excel LEPS.

    header=EXCEL_HEADER_ROW car la ligne 1 contient un titre libre
    ("Rework Statistics - WebReports") et les vrais noms de colonnes sont
    en ligne 2 (index 1, 0-based).
    """
    filepath = Path(filepath)
    try:
        df = pd.read_excel(
            filepath,
            sheet_name=config.EXCEL_SHEET_NAME,
            header=config.EXCEL_HEADER_ROW,
            engine="openpyxl",
        )
    except ValueError as exc:
        # Le nom de feuille peut varier ; on retente sur la première feuille disponible.
        log.warning(
            "Feuille '%s' introuvable dans %s (%s). Repli sur la première feuille.",
            config.EXCEL_SHEET_NAME, filepath.name, exc,
        )
        df = pd.read_excel(
            filepath,
            sheet_name=0,
            header=config.EXCEL_HEADER_ROW,
            engine="openpyxl",
        )

    # Colonnes fantômes ("Unnamed: N") issues de cellules vides adjacentes au tableau.
    df = df.loc[:, ~df.columns.astype(str).str.match(r"^Unnamed: \d+$")]
    df.columns = [str(c).strip() for c in df.columns]

    # Lignes entièrement vides (fin de tableau avec mise en forme résiduelle).
    df = df.dropna(how="all")

    log.info("Lecture de %s : %d lignes, %d colonnes.", filepath.name, len(df), len(df.columns))
    return df
