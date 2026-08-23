# models/excel_file.py
"""Représentation d'un fichier Excel déposé dans input_reports/ et son cycle de vie."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd


class FileStatus:
    """Statuts possibles du cycle de vie d'un ExcelFile."""

    DETECTED = "DETECTED"          # vu par le watcher, pas encore stable
    STABLE = "STABLE"              # copie terminée, prêt à lire
    IDENTIFIED = "IDENTIFIED"      # type déterminé par colonnes
    UNKNOWN_TYPE = "UNKNOWN_TYPE"  # colonnes ne correspondant à aucune signature
    VALIDATED = "VALIDATED"        # colonnes attendues présentes (ou issues notées)
    PROCESSED = "PROCESSED"        # intégré à l'historique
    ARCHIVED = "ARCHIVED"          # déplacé vers archive_store/
    ERROR = "ERROR"                # échec de lecture/traitement


@dataclass
class ExcelFile:
    """Un fichier Excel unique, de sa détection à son archivage."""

    filepath: Path
    filename: str = field(init=False)
    file_type: str = "UNKNOWN"
    import_date: datetime = field(default_factory=datetime.now)
    checksum: Optional[str] = None
    status: str = FileStatus.DETECTED
    row_count: int = 0
    dataframe: Optional[pd.DataFrame] = field(default=None, repr=False)
    validation_issues: list[str] = field(default_factory=list)
    error_message: Optional[str] = None

    def __post_init__(self):
        self.filepath = Path(self.filepath)
        self.filename = self.filepath.name

    def mark_error(self, message: str) -> None:
        self.status = FileStatus.ERROR
        self.error_message = message

    def to_summary_dict(self) -> dict:
        """Représentation légère (sans le DataFrame) pour rapports/logs/JSON."""
        return {
            "filename": self.filename,
            "file_type": self.file_type,
            "import_date": self.import_date.isoformat(),
            "checksum": self.checksum,
            "status": self.status,
            "row_count": self.row_count,
            "validation_issues": list(self.validation_issues),
            "error_message": self.error_message,
        }
