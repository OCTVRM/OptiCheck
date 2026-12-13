"""Gestión limpia de privilegios de Administrador (UAC) en Windows."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from typing import Sequence


def is_admin() -> bool:
    """Indica si el proceso actual corre con privilegios elevados."""
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin(extra_args: Sequence[str] | None = None) -> tuple[bool, str]:
    """Relanza la aplicación actual solicitando elevación UAC mediante ShellExecuteW."""
    if sys.platform != "win32":
        return False, "La elevación UAC solo está disponible en Windows."

    try:
        if getattr(sys, "frozen", False):
            executable = str(Path(sys.executable).resolve())
            args = list(sys.argv[1:])
        else:
            executable = str(Path(sys.executable).resolve())
            script = str(Path(sys.argv[0]).resolve())
            args = [script, *sys.argv[1:]]

        if extra_args:
            args.extend(extra_args)

        params = " ".join(f'"{a}"' if " " in a else a for a in args)
        result = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            executable,
            params,
            str(Path(executable).parent if getattr(sys, "frozen", False) else Path.cwd()),
            1,
        )
        if int(result) > 32:
            return True, "Solicitud UAC aceptada. Reiniciando con permisos de Administrador..."
        return False, f"El usuario canceló la elevación UAC o falló el relanzamiento (código {result})."
    except Exception as exc:
        return False, f"No se pudo solicitar elevación UAC: {exc}"

