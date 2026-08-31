# dashboard/dashboard_generator.py
"""
Dashboard HTML autonome (aucune dépendance externe ni accès réseau), généré
et ouvert automatiquement juste après le traitement d'un lot - même
déclencheur que le pipeline existant (fin de `run_pipeline()` dans main.py,
mode `manual` comme mode `auto`).

Ne recalcule jamais rien : met uniquement en forme les données déjà
calculées dans le ReportContext (KPI, classements, anomalies, IA), exactement
comme reports/excel_report.py et reports/pdf_report.py. Le bouton d'export
pointe vers le fichier PDF déjà généré par ce module - aucun nouveau système
de génération de rapport n'est créé ici. Le rapport Excel continue d'être
généré par reports/excel_report.py (utilisé ailleurs dans le pipeline) mais
n'est plus exposé depuis le dashboard.
"""

from __future__ import annotations

import html
import webbrowser
from datetime import datetime
from pathlib import Path

from config import config
from models.analysis_batch import AnalysisBatch
from reports.report_data import ReportContext
from utils.logger import get_logger
from visualization.chart_generator import format_label, prepare_pie_data

log = get_logger("dashboard.dashboard_generator")

_PRIORITY_LABELS = {"HIGH": "Élevée", "MEDIUM": "Moyenne", "LOW": "Faible"}


# Camemberts dont l'image ne porte plus aucun libellé (cf. generate_pie_chart) :
# associe chaque nom de graphique (clé de context.charts) au résultat
# d'analyse du ReportContext contenant les décomptes correspondants, pour
# reconstruire la même légende (couleurs/valeurs) en HTML sous l'image.
_PIE_CHART_SOURCES = {
    "Répartition des causes (camembert)": lambda context: context.top_causes.get("counts"),
    "Répartition par ligne (camembert)": lambda context: context.rework_by_line.get("counts"),
}

_STATUS_LABELS = {
    "PROCESSED": "Déjà traité (ignoré)",
    "VALIDATED": "Traité",
    "ARCHIVED": "Traité",
    "UNKNOWN_TYPE": "Type de fichier non reconnu",
    "ERROR": "Erreur de lecture",
}


def _e(value) -> str:
    """Échappe une valeur pour insertion sûre dans le HTML (défense en
    profondeur : les noms de fichiers/messages d'erreur viennent de fichiers
    déposés par un tiers, jamais interprétés comme du HTML)."""
    return html.escape(str(value), quote=True)


# ============================================================
# CSS - palette professionnelle unique, cohérente avec le bleu/rouge déjà
# utilisés dans visualization/chart_generator.py.
# ============================================================

_CSS = """
:root {
  --color-bg: #f4f6f9;
  --color-surface: #ffffff;
  --color-border: #e2e8f0;
  --color-text: #1a2433;
  --color-text-muted: #64748b;
  --color-primary: #2c5b8a;
  --color-primary-dark: #1e3f61;
  --color-accent: #c0392b;
  --color-success: #1e8a5f;
  --color-warning: #e67e22;
  --color-high: #c0392b;
  --color-medium: #e67e22;
  --color-low: #7f8c8d;
  --radius: 12px;
  --shadow: 0 1px 3px rgba(16, 24, 40, 0.08), 0 1px 2px rgba(16, 24, 40, 0.06);
}

* { box-sizing: border-box; }

body {
  margin: 0;
  background: var(--color-bg);
  color: var(--color-text);
  font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, Arial, sans-serif;
  line-height: 1.5;
}

.page {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px 20px 60px;
}

header.app-header {
  background: linear-gradient(135deg, var(--color-primary-dark), var(--color-primary));
  color: #fff;
  border-radius: var(--radius);
  padding: 28px 32px;
  margin-bottom: 24px;
  box-shadow: var(--shadow);
}

header.app-header h1 {
  margin: 0 0 6px;
  font-size: 1.6rem;
  font-weight: 700;
  letter-spacing: 0.2px;
}

header.app-header .meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 22px;
  font-size: 0.9rem;
  color: rgba(255, 255, 255, 0.88);
}

.banner {
  border-radius: var(--radius);
  padding: 14px 18px;
  margin-bottom: 20px;
  font-size: 0.92rem;
  border: 1px solid transparent;
}

.banner-warning {
  background: #fff7ed;
  border-color: #fed7aa;
  color: #9a4a0a;
}

.banner-error {
  background: #fef2f2;
  border-color: #fecaca;
  color: #991b1b;
}

.banner ul { margin: 6px 0 0; padding-left: 20px; }

section { margin-bottom: 28px; }

section > h2 {
  font-size: 1.05rem;
  font-weight: 700;
  color: var(--color-primary-dark);
  margin: 0 0 14px;
  padding-bottom: 8px;
  border-bottom: 2px solid var(--color-border);
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(200px, 100%), 1fr));
  gap: 16px;
}

.kpi-card {
  background: var(--color-surface);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 18px 20px;
  border-left: 4px solid var(--color-primary);
  min-width: 0;
  overflow-wrap: anywhere;
}

.kpi-card .kpi-value {
  font-size: clamp(1.05rem, 1.2vw + 0.75rem, 1.7rem);
  font-weight: 700;
  color: var(--color-primary-dark);
  line-height: 1.25;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.kpi-card .kpi-label {
  font-size: 0.82rem;
  color: var(--color-text-muted);
  margin-top: 4px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.kpi-card .kpi-sub {
  font-size: 0.82rem;
  color: var(--color-text-muted);
  margin-top: 6px;
}

.charts-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(320px, 100%), 1fr));
  gap: 18px;
}

.chart-card {
  background: var(--color-surface);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 14px;
  min-width: 0;
}

.chart-card img {
  max-width: 100%;
  height: auto;
  display: block;
  margin: 0 auto;
  border-radius: 6px;
}

.chart-card .chart-title {
  font-weight: 600;
  font-size: 0.88rem;
  margin: 4px 4px 10px;
  color: var(--color-text);
}

.pie-legend {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(170px, 100%), 1fr));
  gap: 8px 18px;
  margin: 14px 4px 4px;
  padding-top: 12px;
  border-top: 1px solid var(--color-border);
}

.pie-legend-item {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: 0.84rem;
  color: var(--color-text);
}

.pie-legend-swatch {
  flex-shrink: 0;
  width: 12px;
  height: 12px;
  border-radius: 3px;
}

.pie-legend-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pie-legend-value {
  margin-left: auto;
  flex-shrink: 0;
  color: var(--color-text-muted);
  font-variant-numeric: tabular-nums;
}

@media (max-width: 480px) {
  .pie-legend { grid-template-columns: 1fr; }
}

.two-col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 18px;
  align-items: start;
}

@media (max-width: 820px) {
  .two-col { grid-template-columns: 1fr; }
}

.card {
  background: var(--color-surface);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 20px 22px;
}

.ai-badge {
  display: inline-block;
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  padding: 3px 10px;
  border-radius: 999px;
  margin-bottom: 12px;
}

.ai-badge-llm { background: #e6f4ea; color: var(--color-success); }
.ai-badge-fallback { background: #fef3e2; color: var(--color-warning); }

.card h3 {
  font-size: 0.9rem;
  margin: 16px 0 6px;
  color: var(--color-primary-dark);
}

.card h3:first-of-type { margin-top: 0; }

.card ul { margin: 0; padding-left: 20px; }
.card li { margin-bottom: 4px; }

.anomaly-item {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 10px 0;
  border-bottom: 1px solid var(--color-border);
}

.anomaly-item:last-child { border-bottom: none; }

.priority-pill {
  flex-shrink: 0;
  font-size: 0.7rem;
  font-weight: 700;
  text-transform: uppercase;
  color: #fff;
  padding: 2px 9px;
  border-radius: 999px;
  white-space: nowrap;
}

.priority-high { background: var(--color-high); }
.priority-medium { background: var(--color-medium); }
.priority-low { background: var(--color-low); }

.muted { color: var(--color-text-muted); font-size: 0.9rem; }

.table-scroll {
  overflow-x: auto;
}

table.files-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.88rem;
}

table.files-table th, table.files-table td {
  text-align: left;
  padding: 9px 12px;
  border-bottom: 1px solid var(--color-border);
}

table.files-table th {
  color: var(--color-text-muted);
  font-weight: 600;
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.status-pill {
  display: inline-block;
  font-size: 0.75rem;
  font-weight: 600;
  padding: 2px 9px;
  border-radius: 999px;
}

.status-ok { background: #e6f4ea; color: var(--color-success); }
.status-warn { background: #fef3e2; color: var(--color-warning); }
.status-error { background: #fef2f2; color: var(--color-high); }

.export-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

.export-bar a.btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: var(--color-primary);
  color: #fff;
  text-decoration: none;
  font-weight: 600;
  font-size: 0.9rem;
  padding: 11px 20px;
  border-radius: 8px;
  box-shadow: var(--shadow);
  transition: background 0.15s ease;
}

.export-bar a.btn:hover { background: var(--color-primary-dark); }

footer.app-footer {
  text-align: center;
  color: var(--color-text-muted);
  font-size: 0.8rem;
  margin-top: 30px;
}

@media (max-width: 600px) {
  header.app-header { padding: 20px; }
  .page { padding: 16px 12px 40px; }
}
"""


def _page_shell(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="page">
{body}
</div>
</body>
</html>
"""


# ============================================================
# Sections - dashboard nominal (lot exploité avec succès)
# ============================================================

def _header_html(context: ReportContext) -> str:
    period = ""
    if context.period_start is not None and context.period_end is not None:
        try:
            period = f"Période : {context.period_start:%d/%m/%Y} → {context.period_end:%d/%m/%Y}"
        except (TypeError, ValueError):
            period = ""
    return f"""
<header class="app-header">
  <h1>LEONI Quality Analyzer — Dashboard REWORK</h1>
  <div class="meta">
    <span>Lot {_e(context.batch_id)}</span>
    <span>{_e(period)}</span>
    <span>Généré le {context.generated_at:%d/%m/%Y à %H:%M}</span>
  </div>
</header>
"""


def _warning_banner_html(context: ReportContext) -> str:
    problem_files = [f for f in context.files_used if f.get("status") in ("ERROR", "UNKNOWN_TYPE")]
    if not context.missing_data_notes and not problem_files:
        return ""

    items = []
    for note in context.missing_data_notes:
        items.append(f"<li>{_e(note)}</li>")
    for f in problem_files:
        label = _STATUS_LABELS.get(f.get("status"), f.get("status"))
        reason = f.get("error_message") or ""
        items.append(f"<li><strong>{_e(f.get('filename'))}</strong> — {_e(label)}{' : ' + _e(reason) if reason else ''}</li>")

    return f"""
<div class="banner banner-warning">
  <strong>Ce lot a été traité avec des données partielles.</strong>
  <ul>{''.join(items)}</ul>
</div>
"""


def _top_entry(result: dict) -> tuple[str, int] | None:
    if not result.get("available"):
        return None
    counts = result.get("counts")
    if counts is None or counts.empty:
        return None
    return format_label(counts.index[0]), int(counts.iloc[0])


def _kpi_cards_html(context: ReportContext) -> str:
    kpis = context.kpis
    cards = []

    if kpis.get("available"):
        cards.append(("Évènements REWORK", f"{kpis['total_rework_events']:,}".replace(",", " "), "sur ce lot"))
        cards.append(("Commandes uniques concernées", f"{kpis['unique_order_numbers']:,}".replace(",", " "), "numéros de série distincts"))
        lines = ", ".join(kpis.get("lines_covered") or []) or "aucune ligne reconnue"
        cards.append(("Lignes couvertes", lines, ""))
    else:
        cards.append(("KPI", "N/A", kpis.get("note", "")))

    for title, result in (
        ("Cause la plus fréquente", context.top_causes),
        ("Machine de production la plus impactée", context.rework_by_production_machine),
        ("Opératrice la plus sollicitée", context.rework_by_operator),
    ):
        entry = _top_entry(result)
        if entry:
            label, count = entry
            cards.append((title, label, f"{count} évènement(s)"))
        else:
            cards.append((title, "N/A", "donnée indisponible pour ce lot"))

    html_cards = "".join(
        f"""<div class="kpi-card">
  <div class="kpi-value">{_e(value)}</div>
  <div class="kpi-label">{_e(label)}</div>
  {f'<div class="kpi-sub">{_e(sub)}</div>' if sub else ''}
</div>"""
        for label, value, sub in cards
    )
    return f"""
<section>
  <h2>Indicateurs clés</h2>
  <div class="kpi-grid">{html_cards}</div>
</section>
"""


def _pie_legend_html(context: ReportContext, name: str) -> str:
    source = _PIE_CHART_SOURCES.get(name)
    if source is None:
        return ""
    items = prepare_pie_data(source(context))
    if not items:
        return ""
    rows = []
    for item in items:
        value_str = f"{item['value']:,}".replace(",", " ")
        rows.append(f"""<div class="pie-legend-item">
  <span class="pie-legend-swatch" style="background:{_e(item['color'])}"></span>
  <span class="pie-legend-label">{_e(item['label'])}</span>
  <span class="pie-legend-value">{value_str} ({item['pct']:.1f}%)</span>
</div>""")
    rows = "".join(rows)
    return f'<div class="pie-legend">{rows}</div>'


def _charts_section_html(context: ReportContext, dashboard_dir: Path) -> str:
    available = {name: path for name, path in context.charts.items() if path is not None}
    if not available:
        return """
<section>
  <h2>Graphiques</h2>
  <p class="muted">Aucun graphique disponible pour ce lot (données insuffisantes).</p>
</section>
"""
    cards = []
    for name, path in available.items():
        try:
            rel_path = Path(path).resolve().relative_to(dashboard_dir.resolve())
        except ValueError:
            import os
            rel_path = Path(os.path.relpath(Path(path).resolve(), start=dashboard_dir.resolve()))
        cards.append(f"""<div class="chart-card">
  <div class="chart-title">{_e(name)}</div>
  <img src="{_e(rel_path.as_posix())}" alt="{_e(name)}" loading="lazy">
  {_pie_legend_html(context, name)}
</div>""")

    return f"""
<section>
  <h2>Graphiques</h2>
  <div class="charts-grid">{''.join(cards)}</div>
</section>
"""


def _anomalies_html(context: ReportContext) -> str:
    if not context.anomalies:
        return '<p class="muted">Aucune anomalie détectée sur cette période.</p>'
    items = []
    for a in context.anomalies[:10]:
        priority = a.get("priority", "LOW")
        pill_class = {"HIGH": "priority-high", "MEDIUM": "priority-medium", "LOW": "priority-low"}.get(priority, "priority-low")
        items.append(f"""<div class="anomaly-item">
  <span class="priority-pill {pill_class}">{_e(_PRIORITY_LABELS.get(priority, priority))}</span>
  <span>{_e(a.get('message', ''))}</span>
</div>""")
    return "".join(items)


def _build_fallback_observations(context: ReportContext) -> list[str]:
    """Repli par règles métier simples quand Ollama est indisponible : ne
    réutilise QUE des messages déjà produits par anomaly_detector.py (jamais
    de nouveau calcul), pour rester fidèle aux données déjà validées."""
    return [a["message"] for a in context.anomalies[:5]]


def _ai_section_html(context: ReportContext) -> str:
    insight = context.ai_insight

    if insight.available:
        blocks = ['<span class="ai-badge ai-badge-llm">Analyse IA (Ollama)</span>']
        if insight.summary:
            blocks.append(f"<p>{_e(insight.summary)}</p>")
        for title, items in (
            ("Observations", insight.observations),
            ("Tendances", insight.trends),
            ("Points à surveiller", insight.anomalies_to_watch),
            ("Recommandations", insight.recommendations),
            ("Priorités", insight.priorities),
        ):
            if items:
                lis = "".join(f"<li>{_e(i)}</li>" for i in items)
                blocks.append(f"<h3>{_e(title)}</h3><ul>{lis}</ul>")
        return "".join(blocks)

    fallback = _build_fallback_observations(context)
    blocks = [
        '<span class="ai-badge ai-badge-fallback">Analyse automatique (règles métier) — IA indisponible</span>',
        f'<p class="muted">{_e(insight.unavailable_reason or "Service IA non disponible.")}</p>',
    ]
    if fallback:
        lis = "".join(f"<li>{_e(i)}</li>" for i in fallback)
        blocks.append(f"<h3>Points à surveiller (détection automatique)</h3><ul>{lis}</ul>")
    else:
        blocks.append('<p class="muted">Aucune anomalie détectée automatiquement sur ce lot.</p>')
    return "".join(blocks)


def _insights_section_html(context: ReportContext) -> str:
    return f"""
<section>
  <h2>Analyse et anomalies</h2>
  <div class="two-col">
    <div class="card">
      <h3 style="margin-top:0;">Anomalies à investiguer</h3>
      {_anomalies_html(context)}
    </div>
    <div class="card">
      {_ai_section_html(context)}
    </div>
  </div>
</section>
"""


def _status_pill(status: str) -> str:
    css_class = "status-ok"
    if status in ("ERROR",):
        css_class = "status-error"
    elif status in ("UNKNOWN_TYPE", "PROCESSED"):
        css_class = "status-warn"
    label = _STATUS_LABELS.get(status, status)
    return f'<span class="status-pill {css_class}">{_e(label)}</span>'


def _files_section_html(context: ReportContext) -> str:
    if not context.files_used:
        return ""
    rows = []
    for f in context.files_used:
        rows.append(f"""<tr>
  <td>{_e(f.get('filename'))}</td>
  <td>{_e(f.get('file_type'))}</td>
  <td>{f.get('row_count', 0)}</td>
  <td>{_status_pill(f.get('status'))}</td>
</tr>""")
    return f"""
<section>
  <h2>Fichiers de ce lot</h2>
  <div class="card">
    <div class="table-scroll">
      <table class="files-table">
        <thead><tr><th>Fichier</th><th>Type</th><th>Lignes</th><th>Statut</th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </div>
  </div>
</section>
"""


def _export_section_html(dashboard_dir: Path, pdf_path: Path | None) -> str:
    import os

    if pdf_path is None:
        return ""
    rel = os.path.relpath(Path(pdf_path).resolve(), start=dashboard_dir.resolve())
    button = f'<a class="btn" href="{_e(Path(rel).as_posix())}" download>{_e("Exporter le rapport PDF")}</a>'
    return f"""
<section>
  <h2>Export</h2>
  <div class="export-bar">{button}</div>
</section>
"""


def _render_full_dashboard(context: ReportContext, output_path: Path, pdf_path: Path | None) -> str:
    dashboard_dir = output_path.parent
    body = "".join([
        _header_html(context),
        _warning_banner_html(context),
        _kpi_cards_html(context),
        _charts_section_html(context, dashboard_dir),
        _insights_section_html(context),
        _export_section_html(dashboard_dir, pdf_path),
        _files_section_html(context),
        '<footer class="app-footer">LEONI Quality Analyzer — dashboard généré automatiquement après traitement du lot.</footer>',
    ])
    return _page_shell(f"Dashboard REWORK — lot {context.batch_id}", body)


# ============================================================
# Dashboard d'erreur - lot déposé mais aucune donnée exploitable
# (fichiers vides, mal formatés, ou tous de type inconnu).
# ============================================================

def _render_error_dashboard(batch: AnalysisBatch, reason: str) -> str:
    files = [f.to_summary_dict() for f in batch.files]
    rows = []
    for f in files:
        reason_txt = f.get("error_message") or "; ".join(f.get("validation_issues") or []) or "—"
        rows.append(f"""<tr>
  <td>{_e(f.get('filename'))}</td>
  <td>{_e(f.get('file_type'))}</td>
  <td>{_status_pill(f.get('status'))}</td>
  <td>{_e(reason_txt)}</td>
</tr>""")

    files_table = f"""<div class="table-scroll">
<table class="files-table">
  <thead><tr><th>Fichier</th><th>Type détecté</th><th>Statut</th><th>Détail</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table>
</div>""" if rows else '<p class="muted">Aucun fichier dans ce lot.</p>'

    body = f"""
<header class="app-header">
  <h1>LEONI Quality Analyzer — Dashboard REWORK</h1>
  <div class="meta">
    <span>Lot {_e(batch.batch_id)}</span>
    <span>Généré le {datetime.now():%d/%m/%Y à %H:%M}</span>
  </div>
</header>
<div class="banner banner-error">
  <strong>Aucun rapport n'a pu être généré pour ce lot.</strong>
  <p style="margin:8px 0 0;">{_e(reason)}</p>
</div>
<section>
  <h2>Détail des fichiers déposés</h2>
  <div class="card">{files_table}</div>
</section>
<footer class="app-footer">Déposez des fichiers .xlsx valides dans input_reports/ pour relancer une analyse.</footer>
"""
    return _page_shell(f"Dashboard REWORK — lot {batch.batch_id} (erreur)", body)


# ============================================================
# API publique
# ============================================================

def generate_dashboard(context: ReportContext, pdf_path: Path | None = None) -> Path:
    """Génère le dashboard HTML du lot traité avec succès, à côté des
    rapports Excel/PDF déjà générés dans REPORTS_DIR. Ne modifie jamais le
    contenu de `context` : mise en forme uniquement."""
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = config.REPORTS_DIR / f"dashboard_leoni_{timestamp}.html"

    content = _render_full_dashboard(context, output_path, pdf_path)
    output_path.write_text(content, encoding="utf-8")
    log.info("Dashboard généré : %s", output_path)
    return output_path


def generate_error_dashboard(batch: AnalysisBatch, reason: str) -> Path:
    """Génère un dashboard minimal quand un lot n'a produit aucune donnée
    exploitable (fichiers vides, mal formatés, ou tous de type inconnu),
    plutôt que de laisser l'utilisateur sans retour visuel."""
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = config.REPORTS_DIR / f"dashboard_leoni_{timestamp}_erreur.html"

    content = _render_error_dashboard(batch, reason)
    output_path.write_text(content, encoding="utf-8")
    log.info("Dashboard d'erreur généré : %s", output_path)
    return output_path


def open_dashboard(path: Path) -> None:
    """Ouvre le dashboard dans le navigateur par défaut du poste. N'échoue
    jamais le pipeline : une erreur d'ouverture (pas de navigateur configuré,
    environnement headless...) est seulement journalisée."""
    if not config.DASHBOARD_AUTO_OPEN:
        log.info("Ouverture automatique du dashboard désactivée (DASHBOARD_AUTO_OPEN=False).")
        return
    try:
        webbrowser.open(path.resolve().as_uri())
        log.info("Dashboard ouvert dans le navigateur : %s", path.name)
    except Exception as exc:  # noqa: BLE001 - ne doit jamais faire planter le pipeline
        log.warning("Impossible d'ouvrir automatiquement le dashboard (%s). Fichier disponible : %s", exc, path)
