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

# Palette qualitative partagée par tous les camemberts, pour rester visuellement
# cohérente avec le bleu/rouge déjà utilisés sur les barres et le Pareto.
_PIE_COLORS = [
    "#3b6fa0", "#c0392b", "#e67e22", "#27ae60", "#8e44ad",
    "#16a085", "#d35400", "#2c3e50", "#7f8c8d", "#2980b9",
]


def format_label(index_value) -> str:
    """Aplatit une valeur d'index (simple ou tuple, ex: (error_code, error_text)
    issu d'un groupby multi-colonnes) en libellé lisible pour un graphique.
    Partagé avec dashboard/dashboard_generator.py pour éviter toute divergence
    d'affichage entre les graphiques et les cartes du dashboard."""
    if isinstance(index_value, tuple):
        return " - ".join(str(v) for v in index_value if pd.notna(v))
    return str(index_value)


def _save(fig, output_name: str) -> Path:
    config.CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = config.CHARTS_DIR / output_name
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    log.info("Graphique généré : %s", output_path.name)
    return output_path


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


def prepare_pie_data(counts: pd.Series | None, top_n: int | None = 8) -> list[dict] | None:
    """Regroupe une répartition catégorielle (cause, ligne...) et calcule la
    part (%) de chaque catégorie, avec la même couleur que celle utilisée par
    `generate_pie_chart`. Les catégories au-delà de `top_n` sont regroupées
    sous "Autres" pour rester lisible.

    Source de vérité unique pour le camembert (PNG, sans libellés) et la
    légende HTML affichée à côté (dashboard) : les deux doivent toujours
    montrer exactement les mêmes libellés, valeurs et couleurs."""
    if counts is None or counts.empty:
        return None

    data = counts.sort_values(ascending=False)
    if top_n and len(data) > top_n:
        others_total = data.iloc[top_n:].sum()
        data = pd.concat([data.head(top_n), pd.Series({"Autres": others_total})])

    total = data.sum()
    return [
        {
            "label": format_label(idx),
            "value": int(value),
            "pct": (value / total * 100) if total else 0.0,
            "color": _PIE_COLORS[i % len(_PIE_COLORS)],
        }
        for i, (idx, value) in enumerate(data.items())
    ]


def generate_pie_chart(counts: pd.Series | None, title: str, output_name: str, top_n: int | None = 8) -> Path | None:
    """Camembert générique de répartition d'une dimension catégorielle (cause,
    ligne...). Aucun libellé sur ou autour des parts (illisible dès qu'une
    catégorie domine largement, cas fréquent sur les causes de rework) : les
    libellés/valeurs correspondants sont affichés à côté, dans une légende
    HTML construite à partir de `prepare_pie_data` (même couleurs, mêmes %)."""
    items = prepare_pie_data(counts, top_n=top_n)
    if not items:
        log.info("Camembert '%s' non généré : aucune donnée.", title)
        return None

    fig, ax = plt.subplots(figsize=(7, 7))
    ax.pie(
        [item["value"] for item in items],
        colors=[item["color"] for item in items],
        startangle=90,
        wedgeprops={"linewidth": 1, "edgecolor": "white"},
    )
    ax.set_title(title)
    ax.axis("equal")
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
