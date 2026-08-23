# archive/archive_manager.py
"""Déplace les fichiers traités vers archive_store/<date>/ pour garder
input_reports/ propre et conserver un historique brut consultable."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from config import config
from models.excel_file import ExcelFile, FileStatus
from utils.logger import get_logger

log = get_logger("archive.archive_manager")


def archive_file(excel_file: ExcelFile, archive_date: datetime | None = None) -> Path | None:
    """Déplace un fichier vers archive_store/YYYY-MM-DD/. Ne déplace jamais un
    fichier en erreur (il reste dans input_reports/ pour investigation manuelle)."""
    if excel_file.status in (FileStatus.ERROR, FileStatus.UNKNOWN_TYPE):
        log.warning(
            "Fichier %s non archivé (statut %s) : laissé dans %s pour investigation "
            "(ex: futur fichier OK_PRODUCTS tant que sa signature n'est pas configurée).",
            excel_file.filename, excel_file.status, config.INPUT_DIR,
        )
        return None

    if not excel_file.filepath.exists():
        log.warning("Fichier %s introuvable au moment de l'archivage (déjà déplacé ?).", excel_file.filename)
        return None

    archive_date = archive_date or datetime.now()
    day_dir = config.ARCHIVE_DIR / archive_date.strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)

    destination = day_dir / excel_file.filename
    destination = _avoid_name_collision(destination)

    shutil.move(str(excel_file.filepath), str(destination))
    excel_file.filepath = destination
    excel_file.status = FileStatus.ARCHIVED
    log.info("Fichier %s archivé vers %s.", excel_file.filename, destination)
    return destination


def _avoid_name_collision(destination: Path) -> Path:
    """Les noms de fichiers LEPS sont arbitraires : deux lots différents
    peuvent déposer un fichier de même nom le même jour. On ajoute un suffixe
    numérique plutôt que d'écraser silencieusement."""
    if not destination.exists():
        return destination
    stem, suffix = destination.stem, destination.suffix
    counter = 1
    while True:
        candidate = destination.with_name(f"{stem}__{counter}{suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def archive_batch(files: list[ExcelFile]) -> list[Path]:
    """Archive tous les fichiers traitables d'un lot (ceux en erreur restent en place)."""
    archived = []
    now = datetime.now()
    for f in files:
        path = archive_file(f, archive_date=now)
        if path is not None:
            archived.append(path)
    return archived
