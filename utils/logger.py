# utils/logger.py
"""
Logging centralisé (fichier + console) pour tout le projet.
Chaque module fait `from utils.logger import get_logger` puis
`log = get_logger(__name__)`.
"""

import logging
import sys

from config import config

_CONFIGURED = False


def _configure_root():
    global _CONFIGURED
    if _CONFIGURED:
        return

    config.ensure_directories_exist()

    root = logging.getLogger("leoni")
    root.setLevel(config.LOG_LEVEL)
    root.propagate = False

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(config.LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root.addHandler(console_handler)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Retourne un logger enfant de 'leoni', avec handlers fichier+console déjà attachés."""
    _configure_root()
    return logging.getLogger(f"leoni.{name}")
