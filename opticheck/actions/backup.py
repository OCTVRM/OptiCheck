"""Sistema de respaldo obligatorio (.reg consolidado + Punto de Restauración) y reversión."""

from __future__ import annotations

import ctypes
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from opticheck.core.fonts_and_services import detect_essential_services
from opticheck.core.system_info import detect_power_plans
from opticheck.models import BackupRecord
from opticheck.utils.admin import is_admin
from opticheck.utils.logger import AppLogger
from opticheck.utils.paths import get_backups_dir
from opticheck.utils.subprocess_runner import run_command, run_powershell

SPI_SETFONTSMOOTHING = 0x004B
SPI_SETFONTSMOOTHINGTYPE = 0x200B
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

# Claves de registro respaldadas por defecto antes de aplicar cualquier cambio
DEFAULT_BACKUP_KEYS: List[str] = [
    r"HKCU\Control Panel\Desktop",
    r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
    r"HKCU\Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers",
    r"HKCU\SOFTWARE\Microsoft\Avalon.Graphics",
    r"HKLM\Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers",
]


def create_windows_restore_point(description: str = "OptiCheck - Respaldo automatico") -> Tuple[bool, str]:
    """Crea un Punto de Restauración de Windows cuando Protección del Sistema está activa y hay permisos Admin."""
    if sys.platform != "win32":
        return False, "No disponible fuera de Windows."
    if not is_admin():
        return (
            False,
            "Se omitió el Punto de Restauración de Windows porque la app no está en modo Administrador "
            "(el respaldo .reg del usuario sí se creó).",
        )

    safe_desc = description.replace("'", "").replace('"', "")[:80]
    script = (
        f"Checkpoint-Computer -Description '{safe_desc}' -RestorePointType 'MODIFY_SETTINGS' -ErrorAction Stop"
    )
    code, out, err = run_powershell(script, timeout=60)
    if code == 0:
        return True, f"Punto de Restauración creado correctamente: '{safe_desc}'."

    combined = f"{out} {err}".strip()
    if "1058" in combined or "disabled" in combined.lower() or "deshabilit" in combined.lower():
        return False, "Protección del Sistema no está habilitada en la unidad C: (respaldo .reg creado correctamente)."
    if "24" in combined or "frequency" in combined.lower() or "frecuencia" in combined.lower():
        return (
            False,
            "Windows omitió el Punto de Restauración porque ya existe uno reciente (< 24h). "
            "El respaldo .reg fue creado con éxito.",
        )
    return False, f"No se pudo crear el Punto de Restauración ({combined or 'error desconocido'}). Respaldo .reg creado."


def _export_single_reg_key(reg_key: str, temp_dir: Path, idx: int) -> Optional[str]:
    """Exporta una clave específica usando reg.exe y devuelve su contenido sin la cabecera repetida."""
    out_file = temp_dir / f"part_{idx}.reg"
    code, _out, _err = run_command(["reg", "export", reg_key, str(out_file), "/y"], timeout=15)
    if code != 0 or not out_file.exists():
        return None
    try:
        raw = out_file.read_bytes()
        if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
            text = raw.decode("utf-16", errors="replace")
        else:
            text = raw.decode("utf-8", errors="replace")
        lines = text.splitlines()
        body_lines = [ln for ln in lines if ln.strip() != "Windows Registry Editor Version 5.00"]
        body = "\r\n".join(body_lines).strip()
        return body if body else None
    except Exception:
        return None


def create_full_backup(
    description: str,
    actions: List[str],
    extra_keys: Optional[List[str]] = None,
    attempt_restore_point: bool = True,
) -> BackupRecord:
    """Crea un respaldo .reg consolidado + manifiesto .json + Punto de Restauración opcional."""
    log = AppLogger.get()
    backups_dir = get_backups_dir()
    now = datetime.now()
    backup_id = now.strftime("backup_%Y%m%d_%H%M%S")
    reg_path = backups_dir / f"{backup_id}.reg"
    manifest_path = backups_dir / f"{backup_id}.json"

    keys_to_export = list(DEFAULT_BACKUP_KEYS)
    if extra_keys:
        for k in extra_keys:
            if k not in keys_to_export:
                keys_to_export.append(k)

    sections: List[str] = []
    exported_keys: List[str] = []

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for idx, reg_key in enumerate(keys_to_export):
            body = _export_single_reg_key(reg_key, tmp_path, idx)
            if body:
                sections.append(body)
                exported_keys.append(reg_key)

    header = "Windows Registry Editor Version 5.00\r\n\r\n"
    comment = (
        f"; Respaldo automatico generado por OptiCheck\r\n"
        f"; Fecha: {now.strftime('%Y-%m-%d %H:%M:%S')}\r\n"
        f"; Motivo: {description}\r\n\r\n"
    )
    reg_content = header + comment + "\r\n\r\n".join(sections) + "\r\n"
    reg_path.write_bytes(reg_content.encode("utf-16"))

    # Guardar estado previo del plan de energía y servicios esenciales para reversión integral
    active_guid, active_plan_name, _ = detect_power_plans()
    services_snapshot = {
        s.name: s.start_type for s in detect_essential_services() if s.start_type != "Unknown"
    }

    rp_ok = False
    rp_note = "Omitido por configuración."
    if attempt_restore_point:
        rp_ok, rp_note = create_windows_restore_point(f"OptiCheck: {description}")
        log.info(f"Punto de Restauración: {rp_note}")

    manifest_data = {
        "id": backup_id,
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
        "description": description,
        "actions": actions,
        "exported_keys": exported_keys,
        "reg_file": reg_path.name,
        "restore_point_created": rp_ok,
        "restore_point_note": rp_note,
        "power_plan_guid": active_guid,
        "power_plan_name": active_plan_name,
        "services_start_types": services_snapshot,
    }
    manifest_path.write_text(json.dumps(manifest_data, indent=2, ensure_ascii=False), encoding="utf-8")

    log.info(f"Respaldo creado: {reg_path.name} ({len(exported_keys)} claves exportadas).")
    return BackupRecord(
        id=backup_id,
        timestamp=manifest_data["timestamp"],
        reg_path=str(reg_path),
        manifest_path=str(manifest_path),
        description=description,
        actions=actions,
        restore_point_created=rp_ok,
        restore_point_note=rp_note,
    )


def list_backups() -> List[BackupRecord]:
    """Lista todos los respaldos .reg disponibles ordenados del más reciente al más antiguo."""
    backups_dir = get_backups_dir()
    records: List[BackupRecord] = []

    for reg_file in sorted(backups_dir.glob("*.reg"), reverse=True):
        manifest_file = reg_file.with_suffix(".json")
        if manifest_file.exists():
            try:
                data = json.loads(manifest_file.read_text(encoding="utf-8"))
                records.append(
                    BackupRecord(
                        id=str(data.get("id") or reg_file.stem),
                        timestamp=str(data.get("timestamp") or ""),
                        reg_path=str(reg_file),
                        manifest_path=str(manifest_file),
                        description=str(data.get("description") or "Respaldo de registro"),
                        actions=list(data.get("actions") or []),
                        restore_point_created=bool(data.get("restore_point_created", False)),
                        restore_point_note=str(data.get("restore_point_note") or ""),
                    )
                )
                continue
            except Exception:
                pass

        mtime = datetime.fromtimestamp(reg_file.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        records.append(
            BackupRecord(
                id=reg_file.stem,
                timestamp=mtime,
                reg_path=str(reg_file),
                manifest_path="",
                description="Respaldo manual (.reg)",
            )
        )
    return records


def _refresh_live_font_settings_from_registry() -> None:
    """Sincroniza el estado en vivo de suavizado de fuentes con el Registro tras restaurar."""
    if sys.platform != "win32":
        return
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as key:
            fs = str(winreg.QueryValueEx(key, "FontSmoothing")[0])
            fs_type = int(winreg.QueryValueEx(key, "FontSmoothingType")[0])
        enabled = fs in ("1", "2")
        ctypes.windll.user32.SystemParametersInfoW(
            SPI_SETFONTSMOOTHING,
            1 if enabled else 0,
            0,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        )
        ctypes.windll.user32.SystemParametersInfoW(
            SPI_SETFONTSMOOTHINGTYPE,
            0,
            fs_type,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        )
    except Exception:
        pass


def restore_backup(record: BackupRecord) -> Tuple[bool, str, List[str]]:
    """Revierte los cambios importando el archivo .reg respaldado y restaurando plan de energía/servicios."""
    log = AppLogger.get()
    details: List[str] = []
    reg_file = Path(record.reg_path)
    if not reg_file.exists():
        return False, f"No se encontró el archivo de respaldo: {reg_file}", details

    log.info(f"Iniciando reversión desde respaldo '{record.id}'...")

    # Importar .reg
    code, out, err = run_command(["reg", "import", str(reg_file)], timeout=30)
    if code == 0:
        details.append(f"Registro restaurado correctamente desde {reg_file.name}.")
    else:
        # Si falló por incluir HKLM sin ser Admin, avisar con claridad
        hint = " (ejecuta OptiCheck como Administrador si el respaldo incluye claves HKLM)" if not is_admin() else ""
        msg = f"reg import devolvió código {code}{hint}: {(err or out).strip()}"
        log.error(msg)
        return False, msg, details

    # Sincronizar parámetros en vivo de suavizado de fuentes
    _refresh_live_font_settings_from_registry()

    # Restaurar plan de energía y servicios si existe manifiesto
    if record.manifest_path and Path(record.manifest_path).exists():
        try:
            manifest = json.loads(Path(record.manifest_path).read_text(encoding="utf-8"))
            guid = manifest.get("power_plan_guid")
            if guid:
                p_code, _, _ = run_command(["powercfg", "/setactive", guid], timeout=10)
                if p_code == 0:
                    details.append(f"Plan de energía restaurado: {manifest.get('power_plan_name', guid)}.")

            svc_map: Dict[str, str] = manifest.get("services_start_types") or {}
            if svc_map and is_admin():
                sc_start_map = {"auto": "auto", "manual": "demand", "disabled": "disabled"}
                for svc_name, start_mode in svc_map.items():
                    sc_val = sc_start_map.get(start_mode.lower())
                    if sc_val:
                        run_command(["sc", "config", svc_name, "start=", sc_val], timeout=10)
                details.append("Tipos de inicio de servicios esenciales sincronizados con el respaldo.")
        except Exception as exc:
            details.append(f"Advertencia al leer metadatos del manifiesto: {exc}")

    log.info(f"Reversión completada para '{record.id}'.")
    return (
        True,
        "Cambios revertidos correctamente. Se recomienda reiniciar explorer.exe o cerrar sesión para reflejar todos los ajustes de fuentes/DPI.",
        details,
    )

