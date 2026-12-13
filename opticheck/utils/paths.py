"""Resolución de rutas persistentes para backups y logs (compatible con PyInstaller)."""

from __future__ import annotations

import sys
from pathlib import Path


def get_app_root() -> Path:
    """Devuelve la carpeta base donde se almacenan backups/ y logs/."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def get_backups_dir() -> Path:
    path = get_app_root() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_logs_dir() -> Path:
    path = get_app_root() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path

