# history/rework_history.py
"""
Historique persistant des évènements REWORK, au format Parquet (repli CSV si
pyarrow indisponible). Charge/enregistre la table unifiée (schéma
models/rework_event.py), déduplique, et permet le filtrage par période.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from config import config
from models import rework_event
from utils.logger import get_logger

log = get_logger("history.rework_history")


def _empty_history() -> pd.DataFrame:
    df = pd.DataFrame(columns=rework_event.ALL_COLUMNS)
    return _enforce_dtypes(df)


def _enforce_dtypes(df: pd.DataFrame) -> pd.DataFrame:
    """Force les colonnes de date en dtype datetime64, y compris sur un
    DataFrame vide (sinon elles restent en 'object' et cassent les
    comparaisons/tri en aval)."""
    df = df.copy()
    for col in rework_event.DATETIME_COLUMNS:
        if col not in df.columns:
            df[col] = pd.Series(dtype="datetime64[ns]")
        else:
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def load_history() -> pd.DataFrame:
    """Charge l'historique depuis Parquet, ou son repli CSV, ou un historique
    vide si aucun des deux n'existe encore."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)

    if config.REWORK_HISTORY_FILE.exists():
        try:
            df = pd.read_parquet(config.REWORK_HISTORY_FILE)
            log.info("Historique chargé depuis %s : %d ligne(s).", config.REWORK_HISTORY_FILE.name, len(df))
            return _enforce_dtypes(df)
        except Exception as exc:  # noqa: BLE001
            log.warning("Lecture Parquet impossible (%s), tentative de repli CSV.", exc)

    if config.REWORK_HISTORY_FILE_CSV_FALLBACK.exists():
        df = pd.read_csv(config.REWORK_HISTORY_FILE_CSV_FALLBACK)
        # source_files/source_types sont stockées comme repr de liste en CSV.
        for col in ("source_files", "source_types"):
            if col in df.columns:
                df[col] = df[col].apply(_safe_literal_list)
        log.info("Historique chargé depuis le repli CSV : %d ligne(s).", len(df))
        return _enforce_dtypes(df)

    log.info("Aucun historique existant : démarrage à vide.")
    return _empty_history()


def _safe_literal_list(value) -> list:
    import ast
    if isinstance(value, list):
        return value
    if pd.isna(value):
        return []
    try:
        parsed = ast.literal_eval(value)
        return parsed if isinstance(parsed, list) else [value]
    except (ValueError, SyntaxError):
        return [value]


def save_history(df: pd.DataFrame) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        df.to_parquet(config.REWORK_HISTORY_FILE, index=False)
        log.info("Historique enregistré (Parquet) : %d ligne(s).", len(df))
    except Exception as exc:  # noqa: BLE001
        log.warning("Écriture Parquet impossible (%s), repli CSV.", exc)
        df.to_csv(config.REWORK_HISTORY_FILE_CSV_FALLBACK, index=False)
        log.info("Historique enregistré (CSV, repli) : %d ligne(s).", len(df))


def deduplicate(df: pd.DataFrame) -> pd.DataFrame:
    """Supprime les doublons sur la clé métier DEDUPLICATION_KEYS. En cas de
    doublon, conserve la ligne la plus récemment importée (import_date)."""
    if df.empty:
        return df

    keys = [k for k in config.DEDUPLICATION_KEYS if k in df.columns]
    if not keys:
        return df

    before = len(df)
    sortable = df.sort_values("import_date", na_position="first") if "import_date" in df.columns else df
    deduped = sortable.drop_duplicates(subset=keys, keep="last").reset_index(drop=True)
    removed = before - len(deduped)
    if removed > 0:
        log.info("Déduplication : %d doublon(s) supprimé(s) (clé : %s).", removed, keys)
    return deduped


def append_events(new_events: pd.DataFrame) -> pd.DataFrame:
    """Ajoute de nouveaux évènements REWORK unifiés à l'historique existant,
    déduplique, enregistre, et retourne l'historique mis à jour complet."""
    history = load_history()
    new_events = _enforce_dtypes(new_events)

    combined = pd.concat([history, new_events], ignore_index=True, sort=False)
    combined = _enforce_dtypes(combined)  # la concaténation avec un historique vide peut repasser les colonnes date en object
    combined = deduplicate(combined)

    save_history(combined)
    return combined


def filter_by_period(df: pd.DataFrame, start: datetime | None, end: datetime | None, date_column: str = "create_time") -> pd.DataFrame:
    """Filtre l'historique sur une période explicite [start, end] (bornes incluses).
    `start`/`end` à None = borne ouverte. Ne suppose jamais une période "actuelle" :
    l'appelant doit toujours fournir les bornes explicitement."""
    if date_column not in df.columns:
        log.warning("Colonne de date '%s' absente : filtrage par période ignoré.", date_column)
        return df

    mask = pd.Series(True, index=df.index)
    if start is not None:
        mask &= df[date_column] >= pd.Timestamp(start)
    if end is not None:
        mask &= df[date_column] <= pd.Timestamp(end)
    return df.loc[mask].copy()


def last_batch(history_before_current: pd.DataFrame, tolerance: pd.Timedelta = pd.Timedelta(hours=1)) -> pd.DataFrame | None:
    """Isole le dernier lot déjà intégré à l'historique (le "dernier
    téléchargement"), utilisé comme référence pour la comparaison automatique
    du mode `auto`.

    `history_before_current` doit être l'historique tel que chargé AVANT
    d'y ajouter le nouveau lot en cours de traitement (sinon le nouveau lot
    se comparerait à lui-même). On se base sur `import_date` (horodatage posé
    par `excel/data_cleaner.py` au moment où chaque fichier source est
    nettoyé) plutôt que sur `create_time` : c'est la date d'INTÉGRATION dans
    le système qui définit un "téléchargement", pas la date des évènements
    eux-mêmes. Les 3 fichiers d'un même lot sont traités à quelques secondes
    d'intervalle : `tolerance` regroupe tout ce qui est arrivé dans l'heure
    précédant le `import_date` le plus récent connu, pour capturer le lot
    entier même sur un gros fichier PRODUCTION_LOG plus long à nettoyer.

    Retourne `None` s'il n'existe aucun lot précédent (première exécution)."""
    if history_before_current is None or history_before_current.empty:
        return None
    if "import_date" not in history_before_current.columns:
        return None

    valid = history_before_current.dropna(subset=["import_date"])
    if valid.empty:
        return None

    most_recent_import = valid["import_date"].max()
    window_start = most_recent_import - tolerance
    return valid.loc[valid["import_date"] >= window_start].copy()
