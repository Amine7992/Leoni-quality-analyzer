# models/ai_insight.py
"""Résultat structuré de l'analyse IA (Ollama), pour intégration dans les rapports."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AIInsight:
    """Sortie de ai/ollama_service.py. Si `available` est False, tous les champs
    texte sont vides et `unavailable_reason` explique pourquoi (ne bloque jamais
    le reste du pipeline)."""

    available: bool = False
    unavailable_reason: str = ""
    summary: str = ""
    observations: list[str] = field(default_factory=list)
    trends: list[str] = field(default_factory=list)
    anomalies_to_watch: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    priorities: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "available": self.available,
            "unavailable_reason": self.unavailable_reason,
            "summary": self.summary,
            "observations": self.observations,
            "trends": self.trends,
            "anomalies_to_watch": self.anomalies_to_watch,
            "recommendations": self.recommendations,
            "priorities": self.priorities,
        }

    @classmethod
    def unavailable(cls, reason: str) -> "AIInsight":
        return cls(available=False, unavailable_reason=reason)
