# visualization/chart_generator.py
"""
Génération des graphiques du rapport (PNG, dans CHARTS_DIR).

Règle impérative : une fonction ne génère un graphique QUE si les données
nécessaires sont réellement disponibles - elle retourne `None` sinon
(jamais un graphique vide ou basé sur des valeurs inventées).
"""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")  # environnement sans affichage (pas de serveur X / GUI)

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from config import config
from utils.logger import get_logger

log = get_logger("visualization.chart_generator")

plt.rcParams["figure.autolayout"] = True


def _save(fig, output_name: str) -> Path:
    config.CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = config.CHARTS_DIR / output_name
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    log.info("Graphique généré : %s", output_path.name)
    return output_path


def generate_ok_vs_rework_pie(ok_count: int | None, rework_count: int | None, output_name: str = "ok_vs_rework.png") -> Path | None:
    """Camembert OK vs REWORK. Nécessite OK_PRODUCTS : retourne None tant que
    ce fichier n'est pas disponible (ok_count est alors None)."""
    if ok_count is None or rework_count is None:
        log.info("Graphique OK vs REWORK non généré : OK_PRODUCTS indisponible.")
        return None
    if ok_count + rework_count == 0:
        return None

    fig, ax = plt.subplots(figsize=(6, 6))
    ax.pie(
        [ok_count, rework_count],
        labels=["OK", "REWORK"],
        autopct="%1.1f%%",
        startangle=90,
    )
    ax.set_title("Répartition OK / REWORK")
    return _save(fig, output_name)


def generate_bar_chart(counts: pd.Series | None, title: str, xlabel: str, ylabel: str, output_name: str, top_n: int | None = 20) -> Path | None:
    """Graphique en barres générique (machine, ligne, opératrice, cause, série...)."""
    if counts is None or counts.empty:
        log.info("Graphique '%s' non généré : aucune donnée.", title)
        return None

    data = counts.head(top_n) if top_n else counts

    fig, ax = plt.subplots(figsize=(max(6, len(data) * 0.4), 5))
    data.plot(kind="bar", ax=ax, color="#3b6fa0")
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    return _save(fig, output_name)


def generate_time_evolution(series: pd.Series | None, title: str = "Évolution du rework dans le temps", output_name: str = "evolution.png") -> Path | None:
    if series is None or series.empty:
        log.info("Graphique d'évolution non généré : aucune donnée.")
        return None

    fig, ax = plt.subplots(figsize=(10, 5))
    series.plot(kind="line", ax=ax, marker="o", color="#c0392b")
    ax.set_title(title)
    ax.set_xlabel("Date")
    ax.set_ylabel("Nombre d'évènements")
    return _save(fig, output_name)


def generate_pareto_chart(pareto_df: pd.DataFrame | None, output_name: str = "pareto_causes.png", label_column: str = "error_code") -> Path | None:
    """Diagramme de Pareto des causes : barres (fréquence) + courbe (% cumulé)."""
    if pareto_df is None or pareto_df.empty:
        log.info("Diagramme de Pareto non généré : fichier CAUSES indisponible.")
        return None

    fig, ax1 = plt.subplots(figsize=(max(6, len(pareto_df) * 0.5), 5))
    labels = pareto_df[label_column].astype(str) if label_column in pareto_df.columns else pareto_df.index.astype(str)

    ax1.bar(labels, pareto_df["count"], color="#3b6fa0")
    ax1.set_xlabel("Cause")
    ax1.set_ylabel("Nombre d'évènements")
    plt.setp(ax1.get_xticklabels(), rotation=45, ha="right")

    ax2 = ax1.twinx()
    ax2.plot(labels, pareto_df["cumulative_pct"], color="#c0392b", marker="o")
    ax2.set_ylabel("% cumulé")
    ax2.set_ylim(0, 110)
    ax2.axhline(80, color="grey", linestyle="--", linewidth=1)

    ax1.set_title("Pareto des causes de rework")
    return _save(fig, output_name)


def generate_before_after_comparison(comparison_df: pd.DataFrame | None, title: str, output_name: str, top_n: int = 15) -> Path | None:
    """Barres groupées current_count vs reference_count (cf. comparison_engine)."""
    if comparison_df is None or comparison_df.empty:
        log.info("Graphique de comparaison '%s' non généré : aucune donnée.", title)
        return None

    data = comparison_df.head(top_n)
    fig, ax = plt.subplots(figsize=(max(6, len(data) * 0.5), 5))
    data[["reference_count", "current_count"]].plot(kind="bar", ax=ax, color=["#95a5a6", "#3b6fa0"])
    ax.set_title(title)
    ax.set_ylabel("Nombre d'évènements")
    ax.legend(["Référence", "Actuel"])
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    return _save(fig, output_name)
