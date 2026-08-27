# batch/batch_manager.py
"""
Construit un AnalysisBatch à partir d'une liste de chemins de fichiers Excel :
lecture, identification, validation, nettoyage. Ne fait jamais planter le
pipeline sur un fichier invalide - il est marqué en erreur et le traitement
continue avec les fichiers exploitables restants.

Gère aussi le registre des fichiers déjà traités (par checksum SHA-256) pour
éviter de réintégrer deux fois le même contenu à l'historique.
"""

from __future__ import annotations

import json
from pathlib import Path

from config import config
from excel.data_cleaner import clean_dataframe
from excel.excel_reader import compute_checksum, read_excel_file
from excel.excel_validator import validate_dataframe
from excel.file_identifier import identify_dataframe
from models.analysis_batch import AnalysisBatch, BatchStatus
from models.excel_file import ExcelFile, FileStatus
from utils.logger import get_logger

log = get_logger("batch.batch_manager")


def load_processed_checksums() -> dict:
    """Charge le registre {checksum: {filename, processed_at}} des fichiers déjà intégrés."""
    if not config.PROCESSED_FILES_LOG.exists():
        return {}
    try:
        with open(config.PROCESSED_FILES_LOG, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        log.warning("Registre des fichiers traités illisible (%s) : redémarrage à vide.", exc)
        return {}


def save_processed_checksums(registry: dict) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.PROCESSED_FILES_LOG, "w", encoding="utf-8") as f:
        json.dump(registry, f, indent=2, ensure_ascii=False)


def mark_checksum_processed(registry: dict, checksum: str, filename: str) -> None:
    from datetime import datetime
    registry[checksum] = {"filename": filename, "processed_at": datetime.now().isoformat()}


def _process_single_file(filepath: Path, processed_checksums: dict) -> ExcelFile:
    """Traite un fichier de bout en bout (checksum -> lecture -> identification ->
    validation -> nettoyage). Ne lève jamais d'exception : toute erreur est capturée
    et reportée sur le statut de l'ExcelFile retourné."""
    excel_file = ExcelFile(filepath=filepath)

    try:
        excel_file.checksum = compute_checksum(filepath)
    except OSError as exc:
        excel_file.mark_error(f"Impossible de lire le fichier : {exc}")
        log.error("Erreur de lecture de %s : %s", filepath.name, exc)
        return excel_file

    if excel_file.checksum in processed_checksums:
        excel_file.status = FileStatus.PROCESSED
        excel_file.error_message = (
            f"Déjà traité précédemment (identique à "
            f"{processed_checksums[excel_file.checksum]['filename']}) : ignoré."
        )
        log.info("Fichier %s déjà traité (checksum identique), ignoré.", filepath.name)
        return excel_file

    excel_file.status = FileStatus.STABLE

    try:
        raw_df = read_excel_file(filepath)
    except Exception as exc:  # noqa: BLE001 - on isole volontairement toute erreur de lecture
        excel_file.mark_error(f"Erreur de lecture Excel : {exc}")
        log.error("Erreur de lecture Excel pour %s : %s", filepath.name, exc)
        return excel_file

    file_type = identify_dataframe(raw_df)
    excel_file.file_type = file_type
    excel_file.status = (
        FileStatus.IDENTIFIED if file_type != config.FILE_TYPE_UNKNOWN else FileStatus.UNKNOWN_TYPE
    )

    issues = validate_dataframe(raw_df, file_type)
    excel_file.validation_issues = issues

    if file_type == config.FILE_TYPE_UNKNOWN:
        log.warning("Fichier %s de type inconnu : exclu du lot.", filepath.name)
        return excel_file

    try:
        cleaned_df = clean_dataframe(raw_df, source_file=filepath.name, source_type=file_type)
    except Exception as exc:  # noqa: BLE001
        excel_file.mark_error(f"Erreur de nettoyage des données : {exc}")
        log.error("Erreur de nettoyage pour %s : %s", filepath.name, exc)
        return excel_file

    excel_file.dataframe = cleaned_df
    excel_file.row_count = len(cleaned_df)
    excel_file.status = FileStatus.VALIDATED

    log.info(
        "Fichier %s traité avec succès : type=%s, %d lignes, %d issue(s).",
        filepath.name, file_type, excel_file.row_count, len(issues),
    )
    return excel_file


def build_batch(filepaths: list[Path]) -> AnalysisBatch:
    """Construit un AnalysisBatch à partir d'une liste de chemins de fichiers.
    Chaque fichier est traité indépendamment ; un échec sur l'un n'empêche pas
    le traitement des autres."""
    processed_checksums = load_processed_checksums()
    batch = AnalysisBatch()

    for filepath in filepaths:
        filepath = Path(filepath)
        if filepath.suffix.lower() not in config.ACCEPTED_EXTENSIONS:
            log.debug("Fichier %s ignoré (extension non acceptée).", filepath.name)
            continue
        excel_file = _process_single_file(filepath, processed_checksums)
        batch.add_file(excel_file)

    batch.status = BatchStatus.READY
    log.info("Lot %s constitué : %d fichier(s).", batch.batch_id, len(batch.files))
    return batch


def finalize_batch_checksums(batch: AnalysisBatch) -> None:
    """À appeler après intégration réussie à l'historique : marque les fichiers du
    lot comme traités dans le registre persistant.

    Appelée après `archive_batch()` dans le pipeline (main.py) : à ce stade,
    un fichier correctement traité porte le statut ARCHIVED (archive_file()
    l'écrase depuis VALIDATED). On accepte donc les deux statuts pour rester
    correct que la fonction soit appelée avant ou après l'archivage."""
    registry = load_processed_checksums()
    for f in batch.files:
        if f.status in (FileStatus.VALIDATED, FileStatus.ARCHIVED) and f.checksum:
            mark_checksum_processed(registry, f.checksum, f.filename)
    save_processed_checksums(registry)
