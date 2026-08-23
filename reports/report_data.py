# reports/report_data.py
"""
Structure de données partagée entre excel_report.py et pdf_report.py :
rassemble tout ce qui doit apparaître dans le rapport final, déjà calculé
par les modules analysis/comparison/anomaly/visualization/ai. Ni excel_report
ni pdf_report ne recalculent quoi que ce soit : ils se contentent de mettre
en forme ce contexte.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from models.ai_insight import AIInsight


@dataclass
class ReportContext:
    generated_at: datetime = field(default_factory=datetime.now)
    batch_id: str = ""
    files_used: list[dict] = field(default_factory=list)  # to_summary_dict() de chaque ExcelFile
    period_start: object = None
    period_end: object = None

    kpis: dict = field(default_factory=dict)
    rework_by_production_machine: dict = field(default_factory=dict)
    rework_by_rew_station: dict = field(default_factory=dict)
    rework_by_line: dict = field(default_factory=dict)
    production_volume_by_line: dict = field(default_factory=dict)
    best_quality_rate_by_line: dict = field(default_factory=dict)
    rework_by_operator: dict = field(default_factory=dict)
    top_causes: dict = field(default_factory=dict)
    pareto_causes: dict = field(default_factory=dict)
    series_with_most_rework: dict = field(default_factory=dict)
    evolution_over_time: dict = field(default_factory=dict)

    comparison_available: bool = False
    comparisons_by_dimension: dict = field(default_factory=dict)
    anomalies: list[dict] = field(default_factory=list)

    charts: dict[str, Path | None] = field(default_factory=dict)
    ai_insight: AIInsight = field(default_factory=AIInsight)

    missing_data_notes: list[str] = field(default_factory=list)

    def add_missing_note_if_unavailable(self, label: str, result: dict) -> None:
        """Ajoute une note dans la section "Données manquantes" si `result`
        (sortie standard d'un analyseur) est indisponible."""
        if isinstance(result, dict) and not result.get("available", True):
            note = result.get("note", "Analyse non disponible.")
            self.missing_data_notes.append(f"{label} : {note}")
