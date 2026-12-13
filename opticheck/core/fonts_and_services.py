"""Detección de ClearType, efectos visuales, overrides DPI, caché de fuentes y servicios alterados."""

from __future__ import annotations

import ctypes
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from opticheck.models import (
    ClearTypeInfo,
    DpiOverrideInfo,
    FontCacheInfo,
    ServiceStatusInfo,
)
from opticheck.utils.subprocess_runner import run_command, run_powershell

if sys.platform == "win32":
    import winreg
else:
    winreg = None  # type: ignore

SPI_GETFONTSMOOTHING = 0x004A

# Servicios esenciales que suelen ser deshabilitados por scripts agresivos de "optimización"
ESSENTIAL_SERVICES_BASELINE: List[Dict[str, str]] = [
    {
        "name": "FontCache",
        "display": "Servicio de caché de fuentes de Windows",
        "expected": "Auto",
        "impact": "Deshabilitarlo degrada la carga y nitidez de tipografías en Windows y aplicaciones modernas.",
    },
    {
        "name": "VSS",
        "display": "Instantáneas de volumen (Volume Shadow Copy)",
        "expected": "Manual",
        "impact": "Necesario para crear Puntos de Restauración de Windows y respaldos seguros.",
    },
    {
        "name": "wuauserv",
        "display": "Windows Update",
        "expected": "Manual",
        "impact": "Necesario para parches de seguridad, drivers y reparación con DISM.",
    },
    {
        "name": "BITS",
        "display": "Servicio de transferencia inteligente en segundo plano",
        "expected": "Manual",
        "impact": "Requerido por Windows Update, Microsoft Store y descargas confiables del sistema.",
    },
    {
        "name": "EventLog",
        "display": "Registro de eventos de Windows",
        "expected": "Auto",
        "impact": "Fundamental para diagnosticar errores de drivers, pantallas azules y estabilidad.",
    },
    {
        "name": "WSearch",
        "display": "Windows Search",
        "expected": "Auto",
        "impact": "Suele deshabilitarse innecesariamente en PCs con SSD/NVMe; afecta búsqueda del menú Inicio.",
    },
]

COMMON_DESKTOP_APPS = {
    "discord.exe",
    "update.exe",
    "spotify.exe",
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "code.exe",
    "steam.exe",
    "whatsapp.exe",
    "obs64.exe",
    "slack.exe",
    "teams.exe",
    "ms-teams.exe",
    "telegram.exe",
}

PROBLEMATIC_DPI_FLAGS = ("DPIUNAWARE", "GDIDPISCALING", "HIGHDPIAWARE")


def _reg_read_value(root: Any, subkey: str, name: str, default: Any = None) -> Any:
    if winreg is None:
        return default
    try:
        with winreg.OpenKey(root, subkey) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return default


def detect_cleartype_and_visual_fx() -> ClearTypeInfo:
    """Inspecciona el estado real y de registro de ClearType, suavizado de fuentes y efectos visuales."""
    info = ClearTypeInfo()

    # Estado EN VIVO en la sesión de Windows
    if sys.platform == "win32":
        try:
            enabled = ctypes.c_bool(False)
            if ctypes.windll.user32.SystemParametersInfoW(SPI_GETFONTSMOOTHING, 0, ctypes.byref(enabled), 0):
                info.font_smoothing_live = bool(enabled.value)
        except Exception:
            pass

    if winreg is None:
        return info

    desktop_key = r"Control Panel\Desktop"
    fs_reg = _reg_read_value(winreg.HKEY_CURRENT_USER, desktop_key, "FontSmoothing", "")
    info.font_smoothing_reg = str(fs_reg)

    fs_type = _reg_read_value(winreg.HKEY_CURRENT_USER, desktop_key, "FontSmoothingType", None)
    info.font_smoothing_type = int(fs_type) if fs_type is not None else None

    fs_gamma = _reg_read_value(winreg.HKEY_CURRENT_USER, desktop_key, "FontSmoothingGamma", None)
    info.font_smoothing_gamma = int(fs_gamma) if fs_gamma is not None else None

    fs_orient = _reg_read_value(winreg.HKEY_CURRENT_USER, desktop_key, "FontSmoothingOrientation", None)
    info.font_smoothing_orientation = int(fs_orient) if fs_orient is not None else None

    vfx = _reg_read_value(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
        "VisualFXSetting",
        None,
    )
    info.visual_fx_setting = int(vfx) if vfx is not None else None

    # Parámetros DirectWrite / WPF por monitor en Avalon.Graphics
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Avalon.Graphics") as av_key:
            idx = 0
            while True:
                try:
                    disp_name = winreg.EnumKey(av_key, idx)
                except OSError:
                    break
                idx += 1
                disp_vals: Dict[str, Any] = {}
                try:
                    with winreg.OpenKey(av_key, disp_name) as sub_key:
                        for vname in ("ClearTypeLevel", "GammaLevel", "PixelStructure", "EnhancedContrastLevel"):
                            try:
                                disp_vals[vname] = winreg.QueryValueEx(sub_key, vname)[0]
                            except OSError:
                                pass
                except OSError:
                    pass
                if disp_vals:
                    info.avalon_displays[disp_name] = disp_vals
    except OSError:
        pass

    # Diagnóstico de problemas detectados
    if not info.font_smoothing_live or info.font_smoothing_reg not in ("2", "1"):
        info.issues.append(
            f"El suavizado de fuentes está desactivado (registro='{info.font_smoothing_reg}', sesión en vivo={info.font_smoothing_live})."
        )
    if info.font_smoothing_type is None or info.font_smoothing_type != 2:
        info.issues.append(
            f"FontSmoothingType tiene valor {info.font_smoothing_type} (debería ser 2 para ClearType)."
        )
    if info.font_smoothing_gamma is not None and (info.font_smoothing_gamma < 1000 or info.font_smoothing_gamma > 2200):
        info.issues.append(
            f"FontSmoothingGamma está fuera del rango normal ({info.font_smoothing_gamma}; rango estándar: 1000–2200, típico 1200–1400)."
        )
    if info.visual_fx_setting == 2:
        info.issues.append(
            "Los Efectos Visuales están en 'Ajustar para obtener el mejor rendimiento' (VisualFXSetting=2), "
            "perfil que suele desactivar el suavizado de bordes de fuentes de pantalla."
        )
    for disp_key, vals in info.avalon_displays.items():
        ct_lvl = vals.get("ClearTypeLevel")
        gamma_lvl = vals.get("GammaLevel")
        if ct_lvl == 0:
            info.issues.append(f"ClearTypeLevel está en 0 (desactivado) para {disp_key} en Avalon.Graphics.")
        elif isinstance(ct_lvl, int) and 0 < ct_lvl < 100:
            info.issues.append(
                f"ClearTypeLevel está reducido ({ct_lvl}/100) para {disp_key} en Avalon.Graphics (puede reducir nitidez en apps WPF/DirectWrite)."
            )
        if isinstance(gamma_lvl, int) and gamma_lvl >= 2200:
            info.issues.append(
                f"GammaLevel en Avalon.Graphics\\{disp_key} está al máximo ({gamma_lvl}); valores típicos equilibrados están entre 1200 y 1800."
            )

    return info


def detect_discord_installations() -> List[str]:
    """Localiza ejecutables reales de Discord instalados para verificación de DPI."""
    paths: List[str] = []
    local_app = os.environ.get("LOCALAPPDATA")
    if not local_app:
        return paths

    for folder_name in ("Discord", "DiscordPTB", "DiscordCanary"):
        base = Path(local_app) / folder_name
        if not base.exists():
            continue
        for exe in sorted(base.glob("app-*/Discord*.exe"), reverse=True):
            paths.append(str(exe))
            break
    return paths


def detect_dpi_overrides() -> List[DpiOverrideInfo]:
    """Lee overrides de compatibilidad DPI en HKCU y HKLM (destacando Discord y apps de escritorio)."""
    overrides: List[DpiOverrideInfo] = []
    if winreg is None:
        return overrides

    layers_path = r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers"
    scopes = [
        ("HKCU", winreg.HKEY_CURRENT_USER),
        ("HKLM", winreg.HKEY_LOCAL_MACHINE),
    ]

    for scope_name, root in scopes:
        try:
            with winreg.OpenKey(root, layers_path) as key:
                idx = 0
                while True:
                    try:
                        app_path, flags_val, _ = winreg.EnumValue(key, idx)
                    except OSError:
                        break
                    idx += 1
                    flags_str = str(flags_val or "").strip()
                    upper_flags = flags_str.upper()

                    if not any(tok in upper_flags for tok in PROBLEMATIC_DPI_FLAGS):
                        continue

                    app_name = Path(app_path).name
                    is_common = app_name.lower() in COMMON_DESKTOP_APPS
                    is_blurry_flag = "DPIUNAWARE" in upper_flags or "GDIDPISCALING" in upper_flags
                    is_problematic = is_blurry_flag or (is_common and "HIGHDPIAWARE" in upper_flags)

                    if is_blurry_flag:
                        note = (
                            "Usa escalado por sistema/GDI (DPIUNAWARE/GDIDPISCALING), "
                            "causa directa de texto borroso en monitores con DPI > 100%."
                        )
                    elif is_common:
                        note = (
                            "Override manual de compatibilidad DPI en aplicación moderna (Electron/Chromium); "
                            "puede interferir con el escalado nativo del programa."
                        )
                    else:
                        note = "Override de compatibilidad DPI configurado."

                    overrides.append(
                        DpiOverrideInfo(
                            app_path=app_path,
                            app_name=app_name,
                            scope=scope_name,
                            flags=flags_str,
                            is_problematic=is_problematic,
                            note=note,
                        )
                    )
        except OSError:
            continue

    return overrides


def _read_service_start_from_registry(service_name: str) -> str:
    """Lee el tipo de inicio de un servicio directamente desde HKLM\\SYSTEM\\CurrentControlSet\\Services."""
    if winreg is None:
        return "Unknown"
    mapping = {0: "Boot", 1: "System", 2: "Auto", 3: "Manual", 4: "Disabled"}
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            rf"SYSTEM\CurrentControlSet\Services\{service_name}",
        ) as key:
            val = int(winreg.QueryValueEx(key, "Start")[0])
            return mapping.get(val, "Unknown")
    except OSError:
        return "Unknown"


def _query_service_state_sc(service_name: str) -> str:
    code, out, _ = run_command(["sc", "query", service_name], timeout=8)
    if code == 0 and out:
        upper = out.upper()
        if "RUNNING" in upper:
            return "Running"
        if "STOPPED" in upper:
            return "Stopped"
        if "PAUSED" in upper:
            return "Paused"
    return "Unknown"


def detect_font_cache() -> FontCacheInfo:
    """Revisa el servicio FontCache y el estado/tamaño de la caché de fuentes de Windows."""
    info = FontCacheInfo()

    code, out, _ = run_powershell(
        "Get-CimInstance Win32_Service -Filter \"Name='FontCache'\" | "
        "Select-Object State, StartMode | ConvertTo-Json -Compress",
        timeout=15,
    )
    if code == 0 and out.strip():
        try:
            data = json.loads(out.strip())
            info.service_state = str(data.get("State") or "Desconocido")
            info.service_start_type = str(data.get("StartMode") or "Desconocido")
        except json.JSONDecodeError:
            pass

    if info.service_start_type in ("Desconocido", "Unknown"):
        info.service_start_type = _read_service_start_from_registry("FontCache")
    if info.service_state in ("Desconocido", "Unknown"):
        info.service_state = _query_service_state_sc("FontCache")

    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    cache_dir = windir / "ServiceProfiles" / "LocalService" / "AppData" / "Local" / "FontCache"
    fntcache_dat = windir / "System32" / "FNTCACHE.DAT"

    total_bytes = 0
    file_count = 0
    if cache_dir.exists():
        try:
            for item in cache_dir.iterdir():
                if item.is_file():
                    file_count += 1
                    try:
                        total_bytes += item.stat().st_size
                    except OSError:
                        pass
        except OSError:
            pass

    if fntcache_dat.exists():
        try:
            total_bytes += fntcache_dat.stat().st_size
            file_count += 1
        except OSError:
            pass

    info.cache_size_mb = round(total_bytes / (1024 * 1024), 2)
    info.file_count = file_count

    notes = []
    if info.service_start_type.lower() == "disabled" or info.service_state.lower() != "running":
        info.has_issue = True
        notes.append(
            f"El servicio FontCache está '{info.service_state}' (inicio: {info.service_start_type}); "
            "debe estar en ejecución automática."
        )
    if info.cache_size_mb > 150.0:
        info.has_issue = True
        notes.append(f"La caché de fuentes ocupa {info.cache_size_mb} MB (inusualmente grande; conviene reconstruirla).")

    info.note = " ".join(notes) if notes else f"Servicio activo ({info.service_state}), caché normal ({info.cache_size_mb} MB)."
    return info


def detect_essential_services() -> List[ServiceStatusInfo]:
    """Detecta servicios esenciales de Windows que hayan sido deshabilitados por optimizadores previos."""
    results: List[ServiceStatusInfo] = []
    names_filter = " OR ".join(f"Name='{s['name']}'" for s in ESSENTIAL_SERVICES_BASELINE)
    code, out, _ = run_powershell(
        f"Get-CimInstance Win32_Service -Filter \"{names_filter}\" | "
        "Select-Object Name, DisplayName, StartMode, State | ConvertTo-Json -Compress",
        timeout=15,
    )
    by_name: Dict[str, Dict[str, Any]] = {}
    if code == 0 and out.strip():
        try:
            parsed = json.loads(out.strip())
            if isinstance(parsed, dict):
                parsed = [parsed]
            for item in parsed:
                by_name[str(item.get("Name") or "").lower()] = item
        except json.JSONDecodeError:
            pass

    for baseline in ESSENTIAL_SERVICES_BASELINE:
        key = baseline["name"].lower()
        found = by_name.get(key)
        start_mode = str(found.get("StartMode") or "Unknown") if found else _read_service_start_from_registry(baseline["name"])
        state = str(found.get("State") or "Unknown") if found else _query_service_state_sc(baseline["name"])
        display = str(found.get("DisplayName") or baseline["display"]) if found else baseline["display"]

        is_altered = start_mode.lower() == "disabled"
        results.append(
            ServiceStatusInfo(
                name=baseline["name"],
                display_name=display,
                start_type=start_mode,
                state=state,
                expected_start_type=baseline["expected"],
                is_altered=is_altered,
                impact_note=baseline["impact"],
            )
        )
    return results
