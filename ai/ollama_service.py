# ai/ollama_service.py
"""
Intégration Ollama (LLM local). Ollama ne CALCULE rien : il reçoit un résumé
JSON déjà entièrement calculé par Python (KPI, classements, anomalies
détectées) et produit uniquement du texte de synthèse (résumé, observations,
tendances, recommandations...).

Si Ollama est indisponible (service arrêté, timeout, réponse invalide), le
pipeline continue normalement : la section IA du rapport indique "Analyse IA
non disponible" sans jamais bloquer les autres sections.
"""

from __future__ import annotations

import json

import pandas as pd
import requests

from config import config
from models.ai_insight import AIInsight
from utils.logger import get_logger

log = get_logger("ai.ollama_service")

_SYSTEM_PROMPT = """Tu es un assistant d'analyse qualité industrielle pour l'usine LEONI.
On te fournit un résumé JSON déjà calculé (KPI, classements, anomalies) à propos
d'évènements de rework (reprises de produits non conformes). Tu ne dois JAMAIS
calculer ou inventer de chiffre toi-même : utilise uniquement les valeurs fournies.
Formule toute observation sur une anomalie de façon neutre et non-accusatoire
(parle de machines, lignes ou postes, jamais de personnes).
Réponds STRICTEMENT en JSON avec exactement ces clés :
{
  "summary": "résumé en 2-3 phrases",
  "observations": ["observation 1", "observation 2", ...],
  "trends": ["tendance 1", ...],
  "anomalies_to_watch": ["point à investiguer 1", ...],
  "recommendations": ["recommandation 1", ...],
  "priorities": ["priorité 1", ...]
}
N'ajoute aucun texte en dehors de ce JSON."""


def _json_default(value):
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat() if pd.notna(value) else None
    if isinstance(value, pd.Series):
        # Les clés d'un dict JSON doivent être str/int/float/bool/None : un
        # index (Multi)Index de pandas peut contenir des tuples (ex: Pareto
        # des causes indexé par (error_code, error_text)), donc on stringifie
        # systématiquement les clés.
        return {str(k): v for k, v in value.to_dict().items()}
    if isinstance(value, pd.DataFrame):
        return value.to_dict(orient="records")
    if hasattr(value, "item"):  # numpy scalar types (int64, float64...)
        return value.item()
    return str(value)


def build_structured_summary(kpis: dict, rankings: dict, anomalies: list[dict]) -> dict:
    """Assemble un résumé JSON-sérialisable à partir des sorties déjà calculées
    par les modules analysis/comparison/anomaly. N'effectue aucun calcul."""
    return {
        "kpis": kpis,
        "rankings": rankings,
        "anomalies": anomalies,
    }


def _is_ollama_reachable() -> tuple[bool, str]:
    try:
        response = requests.get(f"{config.OLLAMA_BASE_URL}/api/tags", timeout=5)
        response.raise_for_status()
        return True, ""
    except requests.exceptions.RequestException as exc:
        return False, f"Service Ollama injoignable à {config.OLLAMA_BASE_URL} ({exc})."


def request_ai_insight(structured_summary: dict) -> AIInsight:
    """Envoie le résumé structuré à Ollama et retourne un AIInsight. Ne lève
    jamais d'exception : toute erreur devient un AIInsight indisponible."""
    reachable, reason = _is_ollama_reachable()
    if not reachable:
        log.warning("Analyse IA non disponible : %s", reason)
        return AIInsight.unavailable(reason)

    try:
        payload_json = json.dumps(structured_summary, ensure_ascii=False, default=_json_default)
    except (TypeError, ValueError) as exc:
        reason = f"Impossible de sérialiser le résumé pour Ollama : {exc}"
        log.error(reason)
        return AIInsight.unavailable(reason)

    try:
        response = requests.post(
            f"{config.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": config.OLLAMA_MODEL_NAME,
                "system": _SYSTEM_PROMPT,
                "prompt": f"Voici le résumé structuré à analyser :\n{payload_json}",
                "format": "json",
                "stream": False,
            },
            timeout=config.OLLAMA_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        reason = f"Échec de l'appel à Ollama ({exc})."
        log.warning("Analyse IA non disponible : %s", reason)
        return AIInsight.unavailable(reason)

    try:
        raw_text = response.json()["response"]
        parsed = json.loads(raw_text)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        reason = f"Réponse Ollama invalide ou non-JSON ({exc})."
        log.warning("Analyse IA non disponible : %s", reason)
        return AIInsight.unavailable(reason)

    return AIInsight(
        available=True,
        summary=parsed.get("summary", ""),
        observations=list(parsed.get("observations", [])),
        trends=list(parsed.get("trends", [])),
        anomalies_to_watch=list(parsed.get("anomalies_to_watch", [])),
        recommendations=list(parsed.get("recommendations", [])),
        priorities=list(parsed.get("priorities", [])),
    )
