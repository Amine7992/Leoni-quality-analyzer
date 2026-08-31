# config/config.py
"""
Configuration centrale du projet LEONI QUALITY ANALYZER.
Toute valeur modifiable (chemins, colonnes attendues, seuils...) doit être
définie ICI et nulle part ailleurs.
"""

from pathlib import Path

# ============================================================
# 1. CHEMINS DU PROJET
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_DIR = BASE_DIR / "input_reports"
ARCHIVE_DIR = BASE_DIR / "archive_store"
CHARTS_DIR = BASE_DIR / "charts"
REPORTS_DIR = BASE_DIR / "generated_reports"
LOGS_DIR = BASE_DIR / "logs"
DATA_DIR = BASE_DIR / "data"

REWORK_HISTORY_FILE = DATA_DIR / "rework_history.parquet"
REWORK_HISTORY_FILE_CSV_FALLBACK = DATA_DIR / "rework_history.csv"
PROCESSED_FILES_LOG = DATA_DIR / "processed_files.json"  # checksums des fichiers déjà traités

ALL_DIRS = [INPUT_DIR, ARCHIVE_DIR, CHARTS_DIR, REPORTS_DIR, LOGS_DIR, DATA_DIR]


def ensure_directories_exist():
    """Crée tous les dossiers nécessaires au projet s'ils n'existent pas encore."""
    for directory in ALL_DIRS:
        directory.mkdir(parents=True, exist_ok=True)


# ============================================================
# 2. EXTENSIONS ACCEPTÉES
# ============================================================

ACCEPTED_EXTENSIONS = [".xlsx"]

# En-tête réel : la ligne 1 de tes fichiers contient un titre
# ("Rework Statistics - WebReports"), les vrais noms de colonnes
# sont sur la ligne 2. On lit donc avec header=1 (index 0-based).
EXCEL_HEADER_ROW = 1
EXCEL_SHEET_NAME = "Sheet1"


# ============================================================
# 3. TYPES DE FICHIERS — identification par colonnes
# ============================================================
# Chaque type est identifié par un ENSEMBLE de colonnes qui lui est
# propre (présentes UNIQUEMENT dans ce type, d'après l'échantillon
# du 22-27 juin 2026). Le nom réel du fichier (__1_, __2_, ...) n'est
# JAMAIS utilisé pour l'identification : il peut changer à chaque export.

FILE_TYPE_CAUSES = "CAUSES"                # ex-fichier "1" : cause du rework
FILE_TYPE_QM = "QM_VALIDATION"             # ex-fichier "2" : contrôle qualité / destination
FILE_TYPE_PRODUCTION_LOG = "PRODUCTION_LOG"  # ex-fichier "3" : volumétrie toutes machines/lignes
FILE_TYPE_UNKNOWN = "UNKNOWN"

# Choix de conception assumé : le projet ne traite QUE les évènements REWORK
# (câblages défectueux/KO), à partir de ces 3 types de fichiers. Les câblages
# OK ne sont ni fournis ni requis (trop volumineux pour être intégrés au
# dataset) : il n'existe volontairement aucun 4e type de fichier "produits
# OK" ni aucune notion d'équilibrage OK/KO dans le système.

# Colonnes distinctives = colonnes qui, si présentes, suffisent à
# reconnaître le type (pas besoin que TOUTES les colonnes du fichier
# matchent, juste ce sous-ensemble caractéristique).
FILE_TYPE_SIGNATURES = {
    FILE_TYPE_CAUSES: {"ErrorCode", "ErrorText"},
    FILE_TYPE_QM: {"QMUserName", "Route_Dest", "RouteStep_Dest"},
    FILE_TYPE_PRODUCTION_LOG: {"DispositionCode", "StartedQuantity", "CompletedQuantity"},
}

# Colonnes communes attendues sur TOUS les fichiers rework (socle minimal
# pour fusion/déduplication)
COMMON_REQUIRED_COLUMNS = {"OrderNumber", "SubOrderIndex", "Route", "RouteStep", "Machine", "CreateTime"}

# Colonnes complètes attendues par type (pour la validation stricte, non bloquante)
EXPECTED_COLUMNS = {
    FILE_TYPE_CAUSES: [
        "OrderNumber", "SubOrderIndex", "Route", "RouteStep", "Machine",
        "WorkTime", "OperatorName", "ErrorCode", "ErrorText", "Comment",
        "NodeName", "CreateTime",
    ],
    FILE_TYPE_QM: [
        "OrderNumber", "SubAssembly", "SubOrderIndex", "Route", "RouteStep",
        "Machine", "OperatorName", "QMUserName", "QMUserScanCode",
        "Location_Dest", "Route_Dest", "RouteStep_Dest", "OperatorComment",
        "NodeName", "CreateTime",
    ],
    FILE_TYPE_PRODUCTION_LOG: [
        "OrderNumber", "SubOrderIndex", "Route", "RouteStep", "Machine",
        "StartTime", "CompleteTime", "WorkTime", "DispositionCode",
        "StartedQuantity", "CompletedQuantity", "OperatorScanCode",
        "NodeName", "UserName", "CreateTime",
    ],
}


# ============================================================
# 4. IDENTIFIANTS MÉTIER
# ============================================================

SERIAL_NUMBER_COLUMN = "OrderNumber"  # confirmé : le numéro de série = OrderNumber

# Clé de déduplication d'un évènement rework à travers les fichiers/lots,
# appliquée sur la table REWORK UNIFIÉE (schéma models/rework_event.py, donc
# noms de colonnes en snake_case). Le couple OrderNumber+SubOrderIndex+
# CreateTime identifie un évènement unique une fois fusionné ; machine_rew
# est ajoutée car deux évènements distincts peuvent partager les mêmes
# OrderNumber+SubOrderIndex+CreateTime à des postes REW différents.
# NB: on utilise machine_rew (poste REW) et non machine_production, car
# c'est la colonne Machine des fichiers CAUSES/QM qui a servi à identifier
# l'évènement de rework à l'origine ; machine_production peut être absente
# (PRODUCTION_LOG manquant) sans empêcher la déduplication.
# On ajoute source_files/source_types uniquement pour la traçabilité,
# jamais pour la déduplication elle-même.
DEDUPLICATION_KEYS = ["order_number", "sub_order_index", "machine_rew", "create_time"]

# Tolérance en secondes pour rapprocher un même évènement logué à
# quelques secondes d'écart entre le fichier CAUSES et le fichier QM
# (observé : ~3 à 7s d'écart pour le même évènement, au même poste REW).
MERGE_TIME_TOLERANCE_SECONDS = 15

# Tolérance pour rattacher CAUSES+QM (poste REW) à PRODUCTION_LOG (poste de
# production). Piège connu : la colonne Machine diffère entre les deux (poste
# de production détecté vs poste REW de diagnostic) -> jointure sur
# OrderNumber+SubOrderIndex UNIQUEMENT, avec tolérance temporelle large car
# l'écart observé va de quelques minutes à ~24h.
PRODUCTION_MERGE_TIME_TOLERANCE = "2D"  # pandas Timedelta string, marge de sécurité sur 24h observées


# ============================================================
# 5. LIGNES DE PRODUCTION
# ============================================================

PRODUCTION_LINES = ["MBC", "PFX", "MPB"]  # MPB confirmée comme 3e ligne

# Le regroupement Machine -> Ligne se fait via la colonne Route/RouteStep
# fournie directement dans les fichiers (ex: Route="MBC"), PAS par
# parsing du nom de la machine (les noms de machine ne sont pas assez
# réguliers dans le fichier PRODUCTION_LOG pour être fiables : LAD35_ETE_01,
# PFX61_ETE_01, etc. -- on garde Route comme source de vérité).
LINE_SOURCE_COLUMN = "Route"


# ============================================================
# 6. FORMAT DE DATE
# ============================================================

DATE_FORMAT = "%d-%m-%Y %H:%M:%S"  # ex: "24-06-2026 08:55:11"
DATE_COLUMNS = ["CreateTime", "StartTime", "CompleteTime"]


# ============================================================
# 7. WATCHER
# ============================================================

WATCHER_POLL_INTERVAL_SECONDS = 5
# Délai d'inactivité après lequel un fichier fraîchement déposé est
# considéré comme complètement copié et prêt à être lu.
FILE_STABILITY_DELAY_SECONDS = 10
# Délai d'attente après détection du 1er fichier d'un lot avant de
# lancer l'analyse, pour laisser le temps aux autres fichiers d'arriver.
BATCH_READY_DELAY_SECONDS = 60


# ============================================================
# 8. SEUILS D'ANOMALIES (à ajuster avec l'expérience terrain)
# ============================================================

ANOMALY_REWORK_RATE_INCREASE_THRESHOLD_PCT = 20  # +20% relatif = signal
ANOMALY_MIN_SAMPLE_SIZE = 10  # ne pas déclencher d'anomalie sur un échantillon trop petit


# ============================================================
# 9. OLLAMA
# ============================================================

OLLAMA_MODEL_NAME = "llama3.2"  # à ajuster selon le modèle installé localement
OLLAMA_BASE_URL = "http://localhost:11434"
# Mesuré sur un lot hebdomadaire réel (~3600 évènements) en inférence CPU (sans
# GPU) : ~90s (prompt_eval + génération). 60s était trop court et provoquait un
# timeout systématique ("Read timed out"). Marge conservée pour des lots plus
# volumineux ou une machine plus chargée.
OLLAMA_TIMEOUT_SECONDS = 240


# ============================================================
# 10. LOGGING
# ============================================================

LOG_FILE = LOGS_DIR / "leoni_quality_analyzer.log"
LOG_LEVEL = "INFO"

# Valeur sentinelle rencontrée dans PRODUCTION_LOG quand aucune opératrice
# n'est identifiable (UserName / OperatorScanCode).
ANONYMOUS_OPERATOR_VALUE = "Anonymous"

# Valeur de DispositionCode qui signale une ligne de rework dans PRODUCTION_LOG.
DISPOSITION_CODE_REWORK = "Rework"


# ============================================================
# 11. DASHBOARD
# ============================================================

# Si True, le dashboard HTML généré après chaque lot (cf.
# dashboard/dashboard_generator.py) s'ouvre automatiquement dans le
# navigateur par défaut du poste, juste après la génération des rapports
# Excel/PDF. Désactivé dans les tests (tests/conftest.py) pour ne jamais
# ouvrir de fenêtre de navigateur pendant une exécution automatisée.
DASHBOARD_AUTO_OPEN = True
