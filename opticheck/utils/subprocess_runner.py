"""Ejecución segura de subprocesos en Windows sin ventanas emergentes y con streaming."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Callable, List, Optional, Tuple


def _no_window_kwargs() -> dict:
    kwargs: dict = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        kwargs["startupinfo"] = startupinfo
    return kwargs


def decode_windows_bytes(raw: bytes) -> str:
    """Decodifica salida de utilidades de Windows (maneja UTF-16LE de SFC, UTF-8 y OEM CP850/CP1252)."""
    if not raw:
        return ""
    if b"\x00" in raw:
        try:
            return raw.decode("utf-16-le", errors="replace").replace("\x00", "")
        except Exception:
            pass
    for enc in ("utf-8", "cp850", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def run_command(
    args: List[str],
    timeout: int = 30,
) -> Tuple[int, str, str]:
    """Ejecuta un comando de forma síncrona (para usar dentro de workers) y retorna (code, stdout, stderr)."""
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            timeout=timeout,
            **_no_window_kwargs(),
        )
        return (
            proc.returncode,
            decode_windows_bytes(proc.stdout),
            decode_windows_bytes(proc.stderr),
        )
    except subprocess.TimeoutExpired:
        return -1, "", f"Tiempo de espera agotado ({timeout}s) ejecutando: {' '.join(args)}"
    except FileNotFoundError:
        return -1, "", f"Ejecutable no encontrado: {args[0]}"
    except Exception as exc:
        return -1, "", str(exc)


def run_powershell(script: str, timeout: int = 30) -> Tuple[int, str, str]:
    """Ejecuta un script corto de PowerShell sin perfil ni ventana visible."""
    wrapped = f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; {script}"
    return run_command(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            wrapped,
        ],
        timeout=timeout,
    )


def stream_command(
    args: List[str],
    on_line: Callable[[str], None],
    cancel_check: Optional[Callable[[], bool]] = None,
) -> int:
    """Ejecuta un comando largo (ej. DISM, SFC) enviando líneas de salida en tiempo real."""
    try:
        proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
            **_no_window_kwargs(),
        )
    except Exception as exc:
        on_line(f"Error al iniciar comando: {exc}")
        return -1

    assert proc.stdout is not None
    buffer = bytearray()

    try:
        while True:
            if cancel_check and cancel_check():
                proc.terminate()
                on_line("Operación cancelada por el usuario.")
                return -2

            chunk = proc.stdout.read(256)
            if not chunk:
                break
            buffer.extend(chunk)

            # Normalizar bloques UTF-16LE (típico de sfc /scannow) o líneas normales
            text = decode_windows_bytes(bytes(buffer))
            if "\n" in text or "\r" in text:
                normalized = text.replace("\r\n", "\n").replace("\r", "\n")
                parts = normalized.split("\n")
                for line in parts[:-1]:
                    cleaned = line.strip()
                    if cleaned:
                        on_line(cleaned)
                tail = parts[-1]
                buffer = bytearray(tail.encode("utf-8", errors="ignore"))

        if buffer:
            tail_text = decode_windows_bytes(bytes(buffer)).strip()
            if tail_text:
                on_line(tail_text)

        return proc.wait()
    except Exception as exc:
        on_line(f"Error leyendo salida del comando: {exc}")
        try:
            proc.kill()
        except Exception:
            pass
        return -1

