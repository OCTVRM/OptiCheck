"""Ejecutores seguros y reversibles para nitidez de fuentes, DPI, mantención y salud."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from opticheck.models import ActionExecutionResult
from opticheck.utils.admin import is_admin
from opticheck.utils.logger import AppLogger
from opticheck.utils.subprocess_runner import run_command, stream_command

if sys.platform == "win32":
    import winreg
else:
    winreg = None  # type: ignore

SPI_SETFONTSMOOTHING = 0x004B
SPI_SETFONTSMOOTHINGTYPE = 0x200B
SPI_SETFONTSMOOTHINGCONTRAST = 0x200D
SPI_SETFONTSMOOTHINGORIENTATION = 0x2013
FE_FONTSMOOTHINGCLEARTYPE = 2
FE_FONTSMOOTHINGORIENTATIONRGB = 1
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02


def execute_restore_cleartype(params: Dict[str, Any] | None = None) -> ActionExecutionResult:
    """Restaura ClearType, gamma equilibrado, orientación RGB y efectos visuales compatibles."""
    params = params or {}
    log = AppLogger.get()
    details: List[str] = []

    if winreg is None:
        return ActionExecutionResult("restore_cleartype", "Restaurar ClearType", False, "Solo disponible en Windows.")

    gamma = int(params.get("gamma", 1200))
    orientation = int(params.get("orientation", 1))  # 1 = RGB, 0 = BGR
    fix_visual_fx = bool(params.get("fix_visual_fx", True))

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as key:
            winreg.SetValueEx(key, "FontSmoothing", 0, winreg.REG_SZ, "2")
            winreg.SetValueEx(key, "FontSmoothingType", 0, winreg.REG_DWORD, 2)
            winreg.SetValueEx(key, "FontSmoothingGamma", 0, winreg.REG_DWORD, gamma)
            winreg.SetValueEx(key, "FontSmoothingOrientation", 0, winreg.REG_DWORD, orientation)
        details.append(
            f"Parámetros de escritorio actualizados: FontSmoothing='2', Type=2 (ClearType), Gamma={gamma}, Orientation={orientation}."
        )

        # Corregir VisualFXSetting=2 (Mejor rendimiento desactiva suavizado de bordes)
        if fix_visual_fx:
            with winreg.CreateKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
            ) as vfx_key:
                try:
                    cur = winreg.QueryValueEx(vfx_key, "VisualFXSetting")[0]
                except OSError:
                    cur = None
                if cur == 2:
                    winreg.SetValueEx(vfx_key, "VisualFXSetting", 0, winreg.REG_DWORD, 0)
                    details.append("VisualFXSetting ajustado de 2 (Mejor rendimiento) a 0 (Dejar que Windows elija).")

        # Normalizar ClearTypeLevel y GammaLevel extremos en Avalon.Graphics
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Avalon.Graphics") as av_root:
                idx = 0
                while True:
                    try:
                        disp_sub = winreg.EnumKey(av_root, idx)
                    except OSError:
                        break
                    idx += 1
                    try:
                        with winreg.OpenKey(av_root, disp_sub, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as dk:
                            try:
                                ct_lvl = winreg.QueryValueEx(dk, "ClearTypeLevel")[0]
                            except OSError:
                                ct_lvl = None
                            if isinstance(ct_lvl, int) and ct_lvl < 100:
                                winreg.SetValueEx(dk, "ClearTypeLevel", 0, winreg.REG_DWORD, 100)
                                details.append(f"Avalon.Graphics\\{disp_sub}: ClearTypeLevel restaurado de {ct_lvl} a 100.")
                            try:
                                gm_lvl = winreg.QueryValueEx(dk, "GammaLevel")[0]
                            except OSError:
                                gm_lvl = None
                            if isinstance(gm_lvl, int) and (gm_lvl < 1000 or gm_lvl >= 2200):
                                winreg.SetValueEx(dk, "GammaLevel", 0, winreg.REG_DWORD, 1800)
                                details.append(f"Avalon.Graphics\\{disp_sub}: GammaLevel equilibrado de {gm_lvl} a 1800.")
                    except OSError:
                        continue
        except OSError:
            pass

        # Aplicar en vivo a la sesión actual vía SystemParametersInfoW
        u32 = ctypes.windll.user32
        flags = SPIF_UPDATEINIFILE | SPIF_SENDCHANGE
        u32.SystemParametersInfoW(SPI_SETFONTSMOOTHING, 1, 0, flags)
        u32.SystemParametersInfoW(SPI_SETFONTSMOOTHINGTYPE, 0, FE_FONTSMOOTHINGCLEARTYPE, flags)
        u32.SystemParametersInfoW(SPI_SETFONTSMOOTHINGCONTRAST, 0, gamma, flags)
        u32.SystemParametersInfoW(SPI_SETFONTSMOOTHINGORIENTATION, 0, orientation, flags)
        details.append("Cambios aplicados inmediatamente a la sesión activa (SystemParametersInfoW).")

        log.info("Nitidez de fuentes (ClearType) restaurada correctamente.")
        return ActionExecutionResult(
            action_id="restore_cleartype",
            title="Restaurar nitidez de fuentes (ClearType)",
            success=True,
            message="ClearType y suavizado de fuentes restaurados. Reinicia apps abiertas (o explorer.exe) para notar el cambio completo.",
            details=details,
            requires_restart_explorer=True,
        )
    except Exception as exc:
        log.error(f"Error restaurando ClearType: {exc}")
        return ActionExecutionResult(
            action_id="restore_cleartype",
            title="Restaurar nitidez de fuentes (ClearType)",
            success=False,
            message=f"No se pudo actualizar ClearType: {exc}",
            details=details,
        )


def execute_rebuild_font_cache(_params: Dict[str, Any] | None = None) -> ActionExecutionResult:
    """Detiene FontCache, limpia archivos de caché corruptos/antiguos y reinicia el servicio."""
    log = AppLogger.get()
    details: List[str] = []

    if not is_admin():
        return ActionExecutionResult(
            action_id="rebuild_font_cache",
            title="Limpiar y reconstruir caché de fuentes",
            success=False,
            message="Esta acción requiere permisos de Administrador (pulsa 'Reiniciar como Administrador').",
        )

    run_command(["sc", "config", "FontCache", "start=", "auto"], timeout=10)
    run_command(["net", "stop", "FontCache", "/y"], timeout=20)
    time.sleep(0.8)

    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    cache_dir = windir / "ServiceProfiles" / "LocalService" / "AppData" / "Local" / "FontCache"
    fntcache_dat = windir / "System32" / "FNTCACHE.DAT"

    removed = 0
    skipped = 0
    if cache_dir.exists():
        for item in cache_dir.iterdir():
            if item.is_file():
                try:
                    item.unlink()
                    removed += 1
                except OSError:
                    skipped += 1

    if fntcache_dat.exists():
        try:
            fntcache_dat.unlink()
            removed += 1
        except OSError:
            skipped += 1

    code, _out, err = run_command(["net", "start", "FontCache"], timeout=20)
    details.append(f"Archivos de caché eliminados: {removed} (omitidos por uso activo: {skipped}).")
    if code == 0:
        details.append("Servicio FontCache reiniciado en modo Automático.")
    else:
        details.append(f"Aviso al iniciar FontCache: {err.strip() or 'ya estaba en ejecución'}.")

    log.info(f"Caché de fuentes reconstruida ({removed} archivos eliminados, {skipped} omitidos).")
    return ActionExecutionResult(
        action_id="rebuild_font_cache",
        title="Limpiar y reconstruir caché de fuentes",
        success=True,
        message=f"Caché de fuentes limpiada ({removed} archivos). Reinicia las aplicaciones o el PC para reconstrucción total.",
        details=details,
        requires_relog_or_reboot=True,
    )


def execute_fix_dpi_overrides(params: Dict[str, Any] | None = None) -> ActionExecutionResult:
    """Elimina overrides de compatibilidad DPI problemáticos (causantes de texto borroso en Discord y apps)."""
    params = params or {}
    targets: List[Dict[str, str]] = params.get("targets") or []
    log = AppLogger.get()
    details: List[str] = []

    if winreg is None:
        return ActionExecutionResult("fix_dpi_overrides", "Corregir overrides DPI", False, "Solo disponible en Windows.")
    if not targets:
        return ActionExecutionResult("fix_dpi_overrides", "Corregir overrides DPI", True, "No había overrides DPI pendientes.")

    layers_path = r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers"
    dpi_tokens = {"DPIUNAWARE", "GDIDPISCALING", "HIGHDPIAWARE", "HIGHDPIAWARE~"}

    fixed_count = 0
    errors: List[str] = []

    for item in targets:
        scope = item.get("scope", "HKCU")
        app_path = item.get("app_path", "")
        if not app_path:
            continue
        if scope == "HKLM" and not is_admin():
            errors.append(f"Se requiere Administrador para modificar override HKLM de {Path(app_path).name}.")
            continue

        root = winreg.HKEY_LOCAL_MACHINE if scope == "HKLM" else winreg.HKEY_CURRENT_USER
        try:
            with winreg.OpenKey(root, layers_path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
                try:
                    current_val = str(winreg.QueryValueEx(key, app_path)[0])
                except OSError:
                    continue

                # Conservar otros flags no relacionados con DPI (ej. RUNASADMIN), quitar solo tokens DPI
                tokens = [t for t in current_val.split() if t.upper() not in dpi_tokens]
                remaining = [t for t in tokens if t != "~"]
                if not remaining:
                    winreg.DeleteValue(key, app_path)
                    details.append(f"[{scope}] Eliminado override DPI en {Path(app_path).name} (era '{current_val}').")
                else:
                    new_val = "~ " + " ".join(remaining) if current_val.startswith("~") else " ".join(remaining)
                    winreg.SetValueEx(key, app_path, 0, winreg.REG_SZ, new_val)
                    details.append(f"[{scope}] Limpiado override DPI en {Path(app_path).name}: '{current_val}' -> '{new_val}'.")
                fixed_count += 1
        except OSError as exc:
            errors.append(f"Error en {Path(app_path).name}: {exc}")

    if errors:
        details.extend(errors)

    success = fixed_count > 0 or not errors
    log.info(f"Overrides DPI procesados: {fixed_count} corregidos, {len(errors)} errores.")
    return ActionExecutionResult(
        action_id="fix_dpi_overrides",
        title="Corregir overrides de compatibilidad DPI",
        success=success,
        message=(
            f"Se corrigieron {fixed_count} override(s) DPI. Cierra y vuelve a abrir las aplicaciones afectadas (ej. Discord)."
            if success
            else "No se pudieron corregir algunos overrides DPI (revisa permisos de Administrador)."
        ),
        details=details,
    )


def execute_clean_temp_and_thumbnails(_params: Dict[str, Any] | None = None) -> ActionExecutionResult:
    """Limpia únicamente temporales seguros del sistema/usuario y cachés de miniaturas no bloqueadas."""
    log = AppLogger.get()
    details: List[str] = []

    temp_dirs: List[Path] = []
    seen = set()
    for env_var in ("TEMP", "TMP"):
        val = os.environ.get(env_var)
        if val:
            p = Path(val).resolve()
            if p.exists() and str(p).lower() not in seen:
                seen.add(str(p).lower())
                temp_dirs.append(p)

    win_temp = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Temp"
    if win_temp.exists() and str(win_temp).lower() not in seen:
        temp_dirs.append(win_temp)

    freed_bytes = 0
    deleted_files = 0
    skipped_files = 0

    for directory in temp_dirs:
        try:
            for root, dirs, files in os.walk(directory, topdown=False):
                for fname in files:
                    fpath = Path(root) / fname
                    try:
                        size = fpath.stat().st_size
                        fpath.unlink()
                        freed_bytes += size
                        deleted_files += 1
                    except OSError:
                        skipped_files += 1
                for dname in dirs:
                    dpath = Path(root) / dname
                    try:
                        dpath.rmdir()
                    except OSError:
                        pass
        except OSError:
            continue

    thumb_deleted = 0
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        explorer_dir = Path(local_app) / "Microsoft" / "Windows" / "Explorer"
        if explorer_dir.exists():
            for fpath in explorer_dir.glob("thumbcache_*.db"):
                try:
                    size = fpath.stat().st_size
                    fpath.unlink()
                    freed_bytes += size
                    thumb_deleted += 1
                except OSError:
                    skipped_files += 1

    freed_mb = round(freed_bytes / (1024 * 1024), 1)
    details.append(f"Temporales eliminados: {deleted_files} archivos.")
    details.append(f"Cachés de miniaturas eliminadas: {thumb_deleted} archivos.")
    details.append(f"Archivos omitidos por estar en uso activo: {skipped_files} (comportamiento seguro normal).")

    log.info(f"Limpieza segura completada: {freed_mb} MB liberados ({deleted_files + thumb_deleted} archivos).")
    return ActionExecutionResult(
        action_id="clean_temp_and_thumbnails",
        title="Limpieza segura de temporales y miniaturas",
        success=True,
        message=f"Limpieza completada: {freed_mb} MB liberados de forma segura.",
        details=details,
    )


def execute_set_power_plan(params: Dict[str, Any] | None = None) -> ActionExecutionResult:
    """Activa un plan de energía específico mediante powercfg /setactive."""
    params = params or {}
    guid = str(params.get("guid") or "").strip()
    name = str(params.get("name") or guid)
    log = AppLogger.get()

    if not guid:
        return ActionExecutionResult("set_power_plan", "Cambiar Plan de Energía", False, "GUID de plan no especificado.")

    code, out, err = run_command(["powercfg", "/setactive", guid], timeout=10)
    if code == 0:
        log.info(f"Plan de energía activado: {name} ({guid}).")
        return ActionExecutionResult(
            action_id="set_power_plan",
            title="Cambiar Plan de Energía",
            success=True,
            message=f"Plan de energía cambiado correctamente a '{name}'.",
            details=[f"GUID aplicado: {guid}"],
        )
    msg = (err or out).strip() or f"Código de salida {code}"
    log.error(f"Error cambiando plan de energía: {msg}")
    return ActionExecutionResult(
        action_id="set_power_plan",
        title="Cambiar Plan de Energía",
        success=False,
        message=f"No se pudo cambiar el plan de energía: {msg}",
    )


def execute_restore_essential_services(params: Dict[str, Any] | None = None) -> ActionExecutionResult:
    """Restaura servicios esenciales deshabilitados a su tipo de inicio predeterminado de Windows."""
    params = params or {}
    services: List[Dict[str, str]] = params.get("services") or []
    log = AppLogger.get()
    details: List[str] = []

    if not is_admin():
        return ActionExecutionResult(
            action_id="restore_essential_services",
            title="Restaurar servicios esenciales",
            success=False,
            message="Esta acción requiere permisos de Administrador.",
        )

    sc_map = {"auto": "auto", "manual": "demand"}
    restored = 0
    for svc in services:
        name = svc.get("name", "")
        expected = svc.get("expected_start_type", "Manual").lower()
        sc_mode = sc_map.get(expected, "demand")
        code, _out, err = run_command(["sc", "config", name, "start=", sc_mode], timeout=10)
        if code == 0:
            restored += 1
            details.append(f"Servicio '{name}' restaurado a inicio {expected.capitalize()}.")
            if expected == "auto":
                run_command(["net", "start", name], timeout=15)
        else:
            details.append(f"No se pudo configurar '{name}': {err.strip()}")

    log.info(f"Servicios esenciales restaurados: {restored}/{len(services)}.")
    return ActionExecutionResult(
        action_id="restore_essential_services",
        title="Restaurar servicios esenciales",
        success=restored > 0,
        message=f"Se restauraron {restored} de {len(services)} servicio(s) esencial(es).",
        details=details,
    )


def execute_restart_explorer() -> ActionExecutionResult:
    """Reinicia explorer.exe de forma limpia para refrescar fuentes, DPI y barra de tareas."""
    log = AppLogger.get()
    if sys.platform != "win32":
        return ActionExecutionResult("restart_explorer", "Reiniciar explorer.exe", False, "Solo disponible en Windows.")

    try:
        run_command(["taskkill", "/F", "/IM", "explorer.exe"], timeout=10)
        time.sleep(0.7)
        subprocess.Popen(["explorer.exe"])
        log.info("Proceso explorer.exe reiniciado correctamente.")
        return ActionExecutionResult(
            action_id="restart_explorer",
            title="Reiniciar explorer.exe",
            success=True,
            message="Explorador de Windows (explorer.exe) reiniciado correctamente.",
        )
    except Exception as exc:
        log.error(f"Error al reiniciar explorer.exe: {exc}")
        return ActionExecutionResult(
            action_id="restart_explorer",
            title="Reiniciar explorer.exe",
            success=False,
            message=f"No se pudo reiniciar explorer.exe: {exc}",
        )


def run_dism_restore_health(
    on_line: Callable[[str], None],
    cancel_check: Optional[Callable[[], bool]] = None,
) -> ActionExecutionResult:
    """Ejecuta DISM /Online /Cleanup-Image /RestoreHealth con salida en tiempo real."""
    log = AppLogger.get()
    if not is_admin():
        on_line("ERROR: DISM requiere ejecutar OptiCheck como Administrador.")
        return ActionExecutionResult("run_dism", "DISM RestoreHealth", False, "Requiere permisos de Administrador.")

    log.info("Ejecutando DISM /Online /Cleanup-Image /RestoreHealth...")
    on_line(">>> DISM /Online /Cleanup-Image /RestoreHealth")
    code = stream_command(
        ["DISM", "/Online", "/Cleanup-Image", "/RestoreHealth"],
        on_line=on_line,
        cancel_check=cancel_check,
    )
    ok = code == 0
    msg = (
        "DISM finalizó correctamente sin errores."
        if ok
        else ("Operación DISM cancelada por el usuario." if code == -2 else f"DISM finalizó con código {code}.")
    )
    log.info(msg)
    return ActionExecutionResult("run_dism", "DISM RestoreHealth", ok, msg)


def run_sfc_scannow(
    on_line: Callable[[str], None],
    cancel_check: Optional[Callable[[], bool]] = None,
) -> ActionExecutionResult:
    """Ejecuta sfc /scannow con salida en tiempo real."""
    log = AppLogger.get()
    if not is_admin():
        on_line("ERROR: SFC requiere ejecutar OptiCheck como Administrador.")
        return ActionExecutionResult("run_sfc", "SFC /scannow", False, "Requiere permisos de Administrador.")

    log.info("Ejecutando sfc /scannow...")
    on_line(">>> sfc /scannow")
    code = stream_command(["sfc", "/scannow"], on_line=on_line, cancel_check=cancel_check)
    ok = code == 0
    msg = (
        "SFC /scannow finalizó correctamente."
        if ok
        else ("Operación SFC cancelada por el usuario." if code == -2 else f"SFC finalizó con código {code}.")
    )
    log.info(msg)
    return ActionExecutionResult("run_sfc", "SFC /scannow", ok, msg)


def open_windows_tool(target: str) -> tuple[bool, str]:
    """Abre utilidades nativas de Windows (cttune.exe, ms-settings:display, etc.)."""
    if sys.platform != "win32":
        return False, "Solo disponible en Windows."
    try:
        if target.startswith("ms-settings:"):
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            subprocess.Popen([target])
        return True, f"Abierto correctamente: {target}"
    except Exception as exc:
        return False, f"No se pudo abrir '{target}': {exc}"

