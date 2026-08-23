# merge/data_merger.py
"""
Fusion des 3 (bientôt 4) sources en une table REWORK unifiée.

Stratégie (cf. contexte métier - piège de la colonne Machine) :

1. CAUSES et QM_VALIDATION sont deux vues du MÊME évènement, saisies au même
   poste REW dédié (ex: MBC_REW_01), à quelques secondes d'écart. On les
   fusionne sur OrderNumber+SubOrderIndex+Machine avec un rapprochement
   temporel étroit (merge_asof, tolérance MERGE_TIME_TOLERANCE_SECONDS).

2. Le résultat ("rew_df", vue du poste REW) est ensuite rattaché à
   PRODUCTION_LOG sur OrderNumber+SubOrderIndex UNIQUEMENT - jamais sur
   Machine, car la colonne Machine de PRODUCTION_LOG (poste de production où
   le défaut est détecté) et celle de CAUSES/QM (poste REW où la cause est
   diagnostiquée) ne représentent PAS le même poste physique pour un même
   évènement. Le rapprochement temporel est large (tolérance de plusieurs
   jours, l'écart observé allant de quelques minutes à ~24h).

3. PRODUCTION_LOG est la colonne vertébrale (source la plus complète, seule à
   couvrir la ligne MPB) : c'est elle qui porte le référentiel de temps final
   (`create_time`) et les colonnes canoniques `route`/`route_step`.

Pour éviter toute ambiguïté de suffixage pandas (et donc toute perte de
colonne silencieuse), chaque source est renommée vers des noms UNIQUES dès
la préparation, avant toute fusion : aucune fusion ne s'appuie sur les
suffixes automatiques de `merge_asof`/`merge`, sauf sur les clés on/by
elles-mêmes (qui restent volontairement partagées).

Aucune ligne n'est supprimée silencieusement : les lignes sans CreateTime
exploitable (NaT) sont exclues du rapprochement temporel puis
réintégrées telles quelles (champs de l'autre source à NaN), et le nombre
de lignes "orphelines" (non rattachées faute de correspondance dans la
tolérance) est comptabilisé dans les statistiques de fusion retournées.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from config import config
from models import rework_event
from utils.logger import get_logger

log = get_logger("merge.data_merger")


@dataclass
class MergeStats:
    """Statistiques de traçabilité de la fusion, utiles pour les tests et le
    rapport final (section "Données manquantes")."""

    causes_rows_in: int = 0
    qm_rows_in: int = 0
    production_rows_in: int = 0
    causes_rows_excluded_no_time: int = 0
    qm_rows_excluded_no_time: int = 0
    production_rows_excluded_no_time: int = 0
    rew_rows_unmatched_to_production: int = 0
    output_rows: int = 0
    sources_present: list[str] = field(default_factory=list)
    sources_missing: list[str] = field(default_factory=list)


def _split_valid_time(df: pd.DataFrame, time_col: str = "CreateTime") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sépare les lignes avec un CreateTime exploitable (mergeables) des lignes
    sans CreateTime (NaT), qui seront réintégrées après coup sans correspondance."""
    if df is None:
        return None, None
    has_time = df[time_col].notna()
    return df.loc[has_time].copy(), df.loc[~has_time].copy()


def _prepare_causes(causes_df: pd.DataFrame) -> pd.DataFrame:
    df = causes_df.copy()
    df["causes_create_time"] = df["CreateTime"]
    df = df.rename(columns={
        "Route": "route_causes",
        "RouteStep": "route_step_causes",
        "WorkTime": "work_time_rew",
        "OperatorName": "operator_name",
        "ErrorCode": "error_code",
        "ErrorText": "error_text",
        "Comment": "comment",
        "NodeName": "node_name_causes",
        "source_file": "source_file_causes",
        "source_type": "source_type_causes",
        "import_date": "import_date_causes",
    })
    # OrderNumber, SubOrderIndex, Machine, CreateTime restent inchangées : ce
    # sont les clés on/by de la fusion CAUSES<->QM.
    return df


def _prepare_qm(qm_df: pd.DataFrame) -> pd.DataFrame:
    df = qm_df.copy()
    df["qm_create_time"] = df["CreateTime"]
    df = df.rename(columns={
        "SubAssembly": "sub_assembly",
        "Route": "route_qm",
        "RouteStep": "route_step_qm",
        "OperatorName": "operator_name_qm",
        "QMUserName": "qm_user_name",
        "QMUserScanCode": "qm_user_scan_code",
        "Location_Dest": "location_dest",
        "Route_Dest": "route_dest",
        "RouteStep_Dest": "route_step_dest",
        "OperatorComment": "operator_comment",
        "NodeName": "node_name_qm",
        "source_file": "source_file_qm",
        "source_type": "source_type_qm",
        "import_date": "import_date_qm",
    })
    return df


def _prepare_production(production_df: pd.DataFrame) -> pd.DataFrame:
    df = production_df.copy()
    df = df.rename(columns={
        "Route": "route",
        "RouteStep": "route_step",
        "Machine": "machine_production",
        "StartTime": "start_time",
        "CompleteTime": "complete_time",
        "WorkTime": "work_time_production",
        "DispositionCode": "disposition_code",
        "StartedQuantity": "started_quantity",
        "CompletedQuantity": "completed_quantity",
        "OperatorScanCode": "operator_scan_code",
        "NodeName": "node_name_production",
        "UserName": "user_name",
        "source_file": "source_file_production",
        "source_type": "source_type_production",
        "import_date": "import_date_production",
    })
    # OrderNumber, SubOrderIndex, CreateTime restent inchangées : clés on/by
    # de la fusion avec rew_df. Machine est volontairement RENOMMÉE ici (donc
    # exclue de toute fusion ultérieure) : cf. piège documenté en tête de module.
    return df


def merge_causes_and_qm(causes_df: pd.DataFrame | None, qm_df: pd.DataFrame | None, stats: MergeStats) -> pd.DataFrame | None:
    """Étape 1 : fusionne CAUSES et QM_VALIDATION (vue "poste REW"). Gère les cas
    où l'une des deux sources (ou les deux) est absente."""
    stats.causes_rows_in = len(causes_df) if causes_df is not None else 0
    stats.qm_rows_in = len(qm_df) if qm_df is not None else 0

    causes_ready = _prepare_causes(causes_df) if causes_df is not None and not causes_df.empty else None
    qm_ready = _prepare_qm(qm_df) if qm_df is not None and not qm_df.empty else None

    if causes_ready is None and qm_ready is None:
        return None
    if causes_ready is None:
        return qm_ready
    if qm_ready is None:
        return causes_ready

    causes_valid, causes_no_time = _split_valid_time(causes_ready)
    qm_valid, qm_no_time = _split_valid_time(qm_ready)
    stats.causes_rows_excluded_no_time = len(causes_no_time)
    stats.qm_rows_excluded_no_time = len(qm_no_time)

    causes_valid = causes_valid.sort_values("CreateTime").reset_index(drop=True)
    qm_valid = qm_valid.sort_values("CreateTime").reset_index(drop=True)

    merged = pd.merge_asof(
        causes_valid, qm_valid,
        on="CreateTime",
        by=["OrderNumber", "SubOrderIndex", "Machine"],
        tolerance=pd.Timedelta(seconds=config.MERGE_TIME_TOLERANCE_SECONDS),
        direction="nearest",
    )

    # Réintégration des lignes sans CreateTime exploitable, jamais perdues.
    leftover = pd.concat([causes_no_time, qm_no_time], ignore_index=True, sort=False)
    result = pd.concat([merged, leftover], ignore_index=True, sort=False)
    return result


def merge_with_production(rew_df: pd.DataFrame | None, production_df: pd.DataFrame | None, stats: MergeStats) -> pd.DataFrame | None:
    """Étape 2 : rattache la vue "poste REW" (rew_df) à PRODUCTION_LOG, la
    source la plus complète, sur OrderNumber+SubOrderIndex uniquement."""
    stats.production_rows_in = len(production_df) if production_df is not None else 0

    production_ready = _prepare_production(production_df) if production_df is not None and not production_df.empty else None

    if production_ready is None and rew_df is None:
        return None
    if production_ready is None:
        return rew_df
    if rew_df is None or rew_df.empty:
        return production_ready

    production_valid, production_no_time = _split_valid_time(production_ready)
    rew_valid, rew_no_time = _split_valid_time(rew_df)
    stats.production_rows_excluded_no_time = len(production_no_time)

    production_valid = production_valid.sort_values("CreateTime").reset_index(drop=True)
    rew_valid = rew_valid.sort_values("CreateTime").reset_index(drop=True)
    rew_valid = rew_valid.reset_index().rename(columns={"index": "_rew_row_id"})

    merged = pd.merge_asof(
        production_valid, rew_valid,
        on="CreateTime",
        by=["OrderNumber", "SubOrderIndex"],
        tolerance=pd.Timedelta(config.PRODUCTION_MERGE_TIME_TOLERANCE),
        direction="nearest",
    )

    matched_ids = set(merged["_rew_row_id"].dropna().unique())
    unmatched_rew = rew_valid[~rew_valid["_rew_row_id"].isin(matched_ids)]
    stats.rew_rows_unmatched_to_production = len(unmatched_rew) + len(rew_no_time)
    if stats.rew_rows_unmatched_to_production > 0:
        log.warning(
            "%d ligne(s) CAUSES/QM n'ont pas pu être rattachées à un évènement "
            "PRODUCTION_LOG (hors tolérance temporelle ou CreateTime manquant) : "
            "conservées telles quelles, sans donnée de production associée.",
            stats.rew_rows_unmatched_to_production,
        )

    merged = merged.drop(columns=["_rew_row_id"])
    unmatched_rew = unmatched_rew.drop(columns=["_rew_row_id"])

    # Jamais de perte silencieuse : les lignes sans production associée
    # (orphelines ou hors tolérance) et les lignes de production sans
    # CreateTime exploitable sont réintégrées telles quelles.
    result = pd.concat([merged, unmatched_rew, production_no_time], ignore_index=True, sort=False)
    return result


def _coalesce(df: pd.DataFrame, *candidates: str) -> pd.Series:
    result = pd.Series([pd.NA] * len(df), index=df.index, dtype="object")
    for col in candidates:
        if col in df.columns:
            result = result.combine_first(df[col])
    return result


def _to_unified_schema(merged_df: pd.DataFrame) -> pd.DataFrame:
    """Sélectionne/renomme les colonnes du DataFrame fusionné vers le schéma
    unifié défini dans models/rework_event.py, et calcule la provenance."""
    if merged_df is None or merged_df.empty:
        return pd.DataFrame(columns=rework_event.ALL_COLUMNS)

    df = merged_df
    out = pd.DataFrame(index=df.index)

    out["order_number"] = _coalesce(df, "OrderNumber")
    out["sub_order_index"] = _coalesce(df, "SubOrderIndex")
    out["route"] = _coalesce(df, "route", "route_causes", "route_qm")
    out["route_step"] = _coalesce(df, "route_step", "route_step_causes", "route_step_qm")
    out["machine_production"] = _coalesce(df, "machine_production")
    out["create_time"] = _coalesce(df, "CreateTime")

    for col in rework_event.PRODUCTION_COLUMNS:
        out[col] = _coalesce(df, col)

    out["machine_rew"] = _coalesce(df, "Machine")
    for col in ["work_time_rew", "operator_name", "error_code", "error_text", "comment", "causes_create_time"]:
        out[col] = _coalesce(df, col)

    for col in rework_event.QM_COLUMNS:
        out[col] = _coalesce(df, col)

    source_file_cols = [c for c in ["source_file_causes", "source_file_qm", "source_file_production"] if c in df.columns]
    source_type_cols = [c for c in ["source_type_causes", "source_type_qm", "source_type_production"] if c in df.columns]
    import_date_cols = [c for c in ["import_date_causes", "import_date_qm", "import_date_production"] if c in df.columns]

    out["source_files"] = df[source_file_cols].apply(
        lambda row: [v for v in row if pd.notna(v)], axis=1
    ) if source_file_cols else [[] for _ in range(len(df))]
    out["source_types"] = df[source_type_cols].apply(
        lambda row: [v for v in row if pd.notna(v)], axis=1
    ) if source_type_cols else [[] for _ in range(len(df))]
    out["import_date"] = _coalesce(df, *import_date_cols) if import_date_cols else pd.NaT

    for col in rework_event.DATETIME_COLUMNS:
        out[col] = pd.to_datetime(out[col], errors="coerce")

    return out.reset_index(drop=True)


def merge_all_sources(
    causes_df: pd.DataFrame | None,
    qm_df: pd.DataFrame | None,
    production_df: pd.DataFrame | None,
) -> tuple[pd.DataFrame, MergeStats]:
    """Point d'entrée principal : fusionne les 3 sources disponibles (0 à 3)
    en une table REWORK unifiée, jamais bloquant, jamais de perte silencieuse."""
    stats = MergeStats()

    present, missing = [], []
    for name, d in (
        (config.FILE_TYPE_CAUSES, causes_df),
        (config.FILE_TYPE_QM, qm_df),
        (config.FILE_TYPE_PRODUCTION_LOG, production_df),
    ):
        (present if d is not None and not d.empty else missing).append(name)
    stats.sources_present = present
    stats.sources_missing = missing

    if not present:
        log.warning("Aucune source de données disponible pour la fusion.")
        return pd.DataFrame(columns=rework_event.ALL_COLUMNS), stats

    rew_df = merge_causes_and_qm(causes_df, qm_df, stats)
    merged = merge_with_production(rew_df, production_df, stats)
    unified = _to_unified_schema(merged)
    stats.output_rows = len(unified)

    log.info(
        "Fusion terminée : %d ligne(s) en sortie (sources: %s ; manquantes: %s).",
        stats.output_rows, present, missing,
    )
    return unified, stats
