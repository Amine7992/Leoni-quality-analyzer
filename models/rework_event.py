# models/rework_event.py
"""
Schéma de colonnes de l'évènement REWORK unifié, produit par merge/data_merger.py
et persisté par history/rework_history.py.

Ce n'est pas une dataclass par ligne (le volume - jusqu'à ~3595 lignes/lot -
et le besoin de vectorisation pandas rendent une dataclass par évènement
inefficace) : c'est la définition du schéma de colonnes d'un DataFrame.
"""

# Colonnes vertébrales, toujours présentes (issues de PRODUCTION_LOG en priorité,
# sinon du meilleur repli disponible parmi CAUSES/QM).
CORE_COLUMNS = [
    "order_number",        # OrderNumber -> numéro de série
    "sub_order_index",     # SubOrderIndex
    "route",                # Route (ligne : MBC / PFX / MPB)
    "route_step",           # RouteStep
    "machine_production",   # Machine du fichier PRODUCTION_LOG (poste de production)
    "create_time",          # CreateTime de référence (PRODUCTION_LOG si présent)
]

# Colonnes issues de PRODUCTION_LOG
PRODUCTION_COLUMNS = [
    "start_time",
    "complete_time",
    "work_time_production",
    "disposition_code",
    "started_quantity",
    "completed_quantity",
    "operator_scan_code",
    "user_name",
]

# Colonnes issues de CAUSES (poste REW - diagnostic de la cause)
CAUSES_COLUMNS = [
    "machine_rew",          # Machine du fichier CAUSES/QM (poste REW, distinct de machine_production)
    "work_time_rew",
    "operator_name",
    "error_code",
    "error_text",
    "comment",
    "causes_create_time",
]

# Colonnes issues de QM_VALIDATION (contrôle qualité après rework)
QM_COLUMNS = [
    "sub_assembly",
    "qm_user_name",
    "qm_user_scan_code",
    "location_dest",
    "route_dest",
    "route_step_dest",
    "operator_comment",
    "qm_create_time",
]

# Colonnes de traçabilité, jamais utilisées pour la déduplication elle-même
PROVENANCE_COLUMNS = [
    "source_files",   # liste des noms de fichiers source (traçabilité)
    "source_types",   # liste des types de fichiers ayant contribué à cette ligne (ex: ["CAUSES", "QM_VALIDATION", "PRODUCTION_LOG"])
    "import_date",    # date d'intégration dans l'historique
]

ALL_COLUMNS = CORE_COLUMNS + PRODUCTION_COLUMNS + CAUSES_COLUMNS + QM_COLUMNS + PROVENANCE_COLUMNS

# Colonnes qui doivent être de type datetime après nettoyage / concaténation.
DATETIME_COLUMNS = [
    "create_time", "start_time", "complete_time",
    "causes_create_time", "qm_create_time", "import_date",
]
