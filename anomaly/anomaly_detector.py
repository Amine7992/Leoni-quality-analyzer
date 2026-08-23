# anomaly/anomaly_detector.py
"""
Détection d'anomalies à partir d'une comparaison (cf. comparison/comparison_engine.py)
entre deux ensembles de données explicitement fournis.

Règles impératives :
- Formulation TOUJOURS non-accusatoire : "la machine X présente une hausse..."
  jamais "l'opératrice X...". Pour cette raison, la détection d'anomalies
  n'est volontairement PAS appliquée à la dimension opérateur/opératrice -
  seules les dimensions machine, ligne et cause sont éligibles.
- Seuils configurables (config.ANOMALY_REWORK_RATE_INCREASE_THRESHOLD_PCT,
  config.ANOMALY_MIN_SAMPLE_SIZE) : ne jamais coder un seuil en dur ici.
- Ne déclenche jamais sur un échantillon de référence trop petit (bruit
  statistique) : une variation de +200% sur 2 évènements n'est pas un signal.
"""

from __future__ import annotations

from config import config
from utils.logger import get_logger

log = get_logger("anomaly.anomaly_detector")

PRIORITY_HIGH = "HIGH"
PRIORITY_MEDIUM = "MEDIUM"
PRIORITY_LOW = "LOW"

# Dimensions volontairement éligibles à la détection automatique - "operator"
# est délibérément exclu (cf. docstring du module).
ELIGIBLE_DIMENSIONS = {"machine_production", "machine_rew", "route", "error_code"}

_DIMENSION_LABELS = {
    "machine_production": "la machine de production",
    "machine_rew": "le poste REW",
    "route": "la ligne",
    "error_code": "la cause",
}


def detect_dimension_anomalies(comparison_result: dict, dimension: str) -> dict:
    """Analyse le résultat de comparison_engine.compare_counts_by_dimension()
    pour une dimension donnée et retourne les points à investiguer."""
    if dimension not in ELIGIBLE_DIMENSIONS:
        return {
            "available": False,
            "note": f"Dimension '{dimension}' non éligible à la détection automatique d'anomalies.",
        }

    if not comparison_result.get("available"):
        return {"available": False, "note": comparison_result.get("note", "Comparaison indisponible.")}

    label = _DIMENSION_LABELS.get(dimension, dimension)
    comparison = comparison_result["comparison"]
    anomalies = []

    for value, row in comparison.iterrows():
        reference_count = row["reference_count"]
        pct_diff = row["pct_diff"]

        if reference_count < config.ANOMALY_MIN_SAMPLE_SIZE:
            continue  # échantillon de référence trop petit pour être significatif
        if pct_diff is None or pct_diff < config.ANOMALY_REWORK_RATE_INCREASE_THRESHOLD_PCT:
            continue

        priority = _priority_for_pct(pct_diff)
        anomalies.append({
            "dimension": dimension,
            "value": value,
            "current_count": int(row["current_count"]),
            "reference_count": int(row["reference_count"]),
            "pct_diff": pct_diff,
            "priority": priority,
            "message": (
                f"{label.capitalize()} '{value}' présente une hausse du nombre "
                f"d'évènements rework de {pct_diff}% par rapport à la période de "
                f"référence ({int(row['reference_count'])} -> {int(row['current_count'])} "
                "évènements) - à investiguer."
            ),
        })

    anomalies.sort(key=lambda a: a["pct_diff"], reverse=True)
    return {"available": True, "anomalies": anomalies}


def _priority_for_pct(pct_diff: float) -> str:
    threshold = config.ANOMALY_REWORK_RATE_INCREASE_THRESHOLD_PCT
    if pct_diff >= threshold * 3:
        return PRIORITY_HIGH
    if pct_diff >= threshold * 1.5:
        return PRIORITY_MEDIUM
    return PRIORITY_LOW


def detect_all_anomalies(comparisons_by_dimension: dict[str, dict]) -> dict:
    """`comparisons_by_dimension` : {dimension: résultat de compare_counts_by_dimension()}.
    Agrège les anomalies de toutes les dimensions éligibles fournies."""
    all_anomalies = []
    notes = []

    for dimension, comparison_result in comparisons_by_dimension.items():
        if dimension not in ELIGIBLE_DIMENSIONS:
            continue
        result = detect_dimension_anomalies(comparison_result, dimension)
        if result["available"]:
            all_anomalies.extend(result["anomalies"])
        else:
            notes.append(f"{dimension} : {result['note']}")

    all_anomalies.sort(key=lambda a: a["pct_diff"], reverse=True)
    log.info("%d anomalie(s) détectée(s) au total.", len(all_anomalies))

    return {"available": True, "anomalies": all_anomalies, "notes": notes}
