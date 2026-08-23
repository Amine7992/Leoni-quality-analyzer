# models/analysis_batch.py
"""Un lot (batch) de fichiers Excel regroupés pour une analyse commune."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from models.excel_file import ExcelFile


class BatchStatus:
    OPEN = "OPEN"                # en cours de constitution (watcher accepte encore des fichiers)
    READY = "READY"              # délai expiré, prêt pour le pipeline
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass
class AnalysisBatch:
    """Regroupe 1 à 3 (bientôt 4) fichiers identifiés pour une même analyse."""

    batch_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    files: list[ExcelFile] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    status: str = BatchStatus.OPEN
    error_message: Optional[str] = None

    def add_file(self, excel_file: ExcelFile) -> None:
        self.files.append(excel_file)

    def files_by_type(self) -> dict[str, list[ExcelFile]]:
        grouped: dict[str, list[ExcelFile]] = {}
        for f in self.files:
            grouped.setdefault(f.file_type, []).append(f)
        return grouped

    def get_dataframe(self, file_type: str):
        """Retourne le DataFrame du premier fichier valide de ce type, ou None."""
        for f in self.files:
            if f.file_type == file_type and f.dataframe is not None:
                return f.dataframe
        return None

    def present_types(self) -> set[str]:
        return {f.file_type for f in self.files if f.dataframe is not None}

    def missing_types(self, expected_types: list[str]) -> list[str]:
        present = self.present_types()
        return [t for t in expected_types if t not in present]

    def to_summary_dict(self) -> dict:
        return {
            "batch_id": self.batch_id,
            "created_at": self.created_at.isoformat(),
            "status": self.status,
            "files": [f.to_summary_dict() for f in self.files],
            "error_message": self.error_message,
        }
