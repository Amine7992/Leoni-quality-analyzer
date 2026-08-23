# watcher/file_watcher.py
"""
Surveillance de input_reports/ : détecte tout .xlsx déposé (nom arbitraire,
jamais interprété), attend sa stabilité (copie terminée), puis l'ajoute à un
lot en attente. Un timer se réinitialise à chaque nouveau fichier détecté ;
à son expiration, tous les fichiers en attente sont envoyés au pipeline en
un seul lot. Un déclenchement manuel est aussi disponible.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from config import config
from utils.logger import get_logger

log = get_logger("watcher.file_watcher")


def wait_for_stability(path: Path, timeout_seconds: int = 600) -> bool:
    """Attend que la taille du fichier reste inchangée pendant
    FILE_STABILITY_DELAY_SECONDS (signe que la copie est terminée).
    Retourne False si le fichier disparaît ou si le délai global est dépassé."""
    elapsed = 0
    last_size = -1
    stable_since = 0

    while elapsed < timeout_seconds:
        if not path.exists():
            log.warning("Fichier %s disparu pendant l'attente de stabilité.", path.name)
            return False
        try:
            size = path.stat().st_size
        except OSError:
            return False

        if size == last_size:
            if elapsed - stable_since >= config.FILE_STABILITY_DELAY_SECONDS:
                return True
        else:
            last_size = size
            stable_since = elapsed

        time.sleep(config.WATCHER_POLL_INTERVAL_SECONDS)
        elapsed += config.WATCHER_POLL_INTERVAL_SECONDS

    log.warning("Fichier %s : délai de stabilité dépassé (%ds).", path.name, timeout_seconds)
    return False


class _NewFileHandler(FileSystemEventHandler):
    def __init__(self, callback: Callable[[Path], None]):
        self._callback = callback

    def on_created(self, event):
        if not event.is_directory:
            self._callback(Path(event.src_path))

    def on_moved(self, event):
        # certains outils déposent le fichier sous un nom temporaire puis le renomment
        if not event.is_directory:
            self._callback(Path(event.dest_path))


class FileWatcher:
    """Surveille input_reports/ et regroupe les fichiers stabilisés en lots."""

    def __init__(self, on_batch_ready: Callable[[list[Path]], None]):
        self.on_batch_ready = on_batch_ready
        self._pending_files: set[Path] = set()
        self._lock = threading.Lock()
        self._batch_timer: threading.Timer | None = None
        self._observer = Observer()
        self._running = False

    def start(self) -> None:
        config.ensure_directories_exist()
        handler = _NewFileHandler(self._on_file_detected)
        self._observer.schedule(handler, str(config.INPUT_DIR), recursive=False)
        self._observer.start()
        self._running = True
        log.info("Watcher démarré sur %s (poll=%ds, stabilité=%ds, regroupement=%ds).",
                  config.INPUT_DIR, config.WATCHER_POLL_INTERVAL_SECONDS,
                  config.FILE_STABILITY_DELAY_SECONDS, config.BATCH_READY_DELAY_SECONDS)

    def stop(self) -> None:
        if not self._running:
            return
        self._observer.stop()
        self._observer.join()
        with self._lock:
            if self._batch_timer:
                self._batch_timer.cancel()
        self._running = False
        log.info("Watcher arrêté.")

    def _on_file_detected(self, path: Path) -> None:
        if path.suffix.lower() not in config.ACCEPTED_EXTENSIONS:
            return
        threading.Thread(target=self._handle_new_file, args=(path,), daemon=True).start()

    def _handle_new_file(self, path: Path) -> None:
        log.info("Nouveau fichier détecté : %s. Attente de stabilité...", path.name)
        if not wait_for_stability(path):
            return
        log.info("Fichier %s stabilisé, ajouté au lot en attente.", path.name)
        with self._lock:
            self._pending_files.add(path)
            self._reset_batch_timer()

    def _reset_batch_timer(self) -> None:
        if self._batch_timer:
            self._batch_timer.cancel()
        self._batch_timer = threading.Timer(config.BATCH_READY_DELAY_SECONDS, self._flush_batch)
        self._batch_timer.daemon = True
        self._batch_timer.start()

    def _flush_batch(self) -> None:
        with self._lock:
            files = sorted(self._pending_files, key=str)
            self._pending_files.clear()
        if files:
            log.info("Lot prêt (%d fichier(s)) : déclenchement du pipeline.", len(files))
            self.on_batch_ready(files)

    def trigger_manual(self) -> None:
        """Force le traitement immédiat des fichiers en attente, sans attendre
        l'expiration du timer de regroupement."""
        with self._lock:
            if self._batch_timer:
                self._batch_timer.cancel()
        self._flush_batch()
