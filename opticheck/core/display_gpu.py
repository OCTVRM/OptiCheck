"""Detección de GPU, monitores, señal de video (DPI, Hz, HDR, RGB/YCbCr) y chequeo AMD Adrenalin."""

from __future__ import annotations

import ctypes
import json
import os
import sys
from ctypes import wintypes
from typing import Any, Dict, List, Optional, Tuple

from opticheck.models import AmdAdrenalinInfo, DisplayInfo, GpuInfo
from opticheck.utils.subprocess_runner import run_powershell

try:
    import pythoncom
    import wmi as wmi_lib
except Exception:
    pythoncom = None  # type: ignore
    wmi_lib = None  # type: ignore

if sys.platform == "win32":
    import winreg
else:
    winreg = None  # type: ignore

# ---------------------------------------------------------------------------
# Constantes y estructuras Win32 para DisplayConfig y DPI por monitor
# ---------------------------------------------------------------------------
QDC_ONLY_ACTIVE_PATHS = 0x00000002
DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME = 1
DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME = 2
DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_PREFERRED_MODE = 3
DISPLAYCONFIG_DEVICE_INFO_GET_ADVANCED_COLOR_INFO = 9
DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE = 1
DISPLAYCONFIG_MODE_INFO_TYPE_TARGET = 2

COLOR_ENCODING_MAP = {
    0: "RGB",
    1: "YCbCr 4:4:4",
    2: "YCbCr 4:2:2",
    3: "YCbCr 4:2:0",
    4: "Intensidad",
}

OUTPUT_TECH_MAP = {
    -1: "Otro",
    0: "HD15 (VGA)",
    1: "S-Video",
    2: "Compuesto",
    3: "Componente",
    4: "DVI",
    5: "HDMI",
    6: "LVDS",
    8: "D-JPN",
    9: "SDI",
    10: "DisplayPort externo",
    11: "DisplayPort interno (eDP)",
    12: "UDI externo",
    13: "UDI interno",
    14: "SDTV Dongle",
    15: "Miracast",
    0x80000000: "Interno",
}

MONITOR_DEFAULTTONEAREST = 2
MDT_EFFECTIVE_DPI = 0
ENUM_CURRENT_SETTINGS = -1


class LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class DISPLAYCONFIG_RATIONAL(ctypes.Structure):
    _fields_ = [("Numerator", wintypes.UINT), ("Denominator", wintypes.UINT)]


class DISPLAYCONFIG_2DREGION(ctypes.Structure):
    _fields_ = [("cx", wintypes.UINT), ("cy", wintypes.UINT)]


class DISPLAYCONFIG_VIDEO_SIGNAL_INFO(ctypes.Structure):
    _fields_ = [
        ("pixelRate", ctypes.c_uint64),
        ("hSyncFreq", DISPLAYCONFIG_RATIONAL),
        ("vSyncFreq", DISPLAYCONFIG_RATIONAL),
        ("activeSize", DISPLAYCONFIG_2DREGION),
        ("totalSize", DISPLAYCONFIG_2DREGION),
        ("videoStandard", wintypes.UINT),
        ("scanLineOrdering", wintypes.UINT),
    ]


class DISPLAYCONFIG_TARGET_MODE(ctypes.Structure):
    _fields_ = [("targetVideoSignalInfo", DISPLAYCONFIG_VIDEO_SIGNAL_INFO)]


class DISPLAYCONFIG_SOURCE_MODE(ctypes.Structure):
    _fields_ = [
        ("width", wintypes.UINT),
        ("height", wintypes.UINT),
        ("pixelFormat", wintypes.UINT),
        ("position_x", wintypes.LONG),
        ("position_y", wintypes.LONG),
    ]


class DISPLAYCONFIG_MODE_INFO_UNION(ctypes.Union):
    _fields_ = [
        ("targetMode", DISPLAYCONFIG_TARGET_MODE),
        ("sourceMode", DISPLAYCONFIG_SOURCE_MODE),
    ]


class DISPLAYCONFIG_MODE_INFO(ctypes.Structure):
    _fields_ = [
        ("infoType", wintypes.UINT),
        ("id", wintypes.UINT),
        ("adapterId", LUID),
        ("u", DISPLAYCONFIG_MODE_INFO_UNION),
    ]


class DISPLAYCONFIG_PATH_SOURCE_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", LUID),
        ("id", wintypes.UINT),
        ("modeInfoIdx", wintypes.UINT),
        ("statusFlags", wintypes.UINT),
    ]


class DISPLAYCONFIG_PATH_TARGET_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", LUID),
        ("id", wintypes.UINT),
        ("modeInfoIdx", wintypes.UINT),
        ("outputTechnology", wintypes.UINT),
        ("rotation", wintypes.UINT),
        ("scaling", wintypes.UINT),
        ("refreshRate", DISPLAYCONFIG_RATIONAL),
        ("scanLineOrdering", wintypes.UINT),
        ("targetAvailable", wintypes.BOOL),
        ("statusFlags", wintypes.UINT),
    ]


class DISPLAYCONFIG_PATH_INFO(ctypes.Structure):
    _fields_ = [
        ("sourceInfo", DISPLAYCONFIG_PATH_SOURCE_INFO),
        ("targetInfo", DISPLAYCONFIG_PATH_TARGET_INFO),
        ("flags", wintypes.UINT),
    ]


class DISPLAYCONFIG_DEVICE_INFO_HEADER(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.UINT),
        ("size", wintypes.UINT),
        ("adapterId", LUID),
        ("id", wintypes.UINT),
    ]


class DISPLAYCONFIG_SOURCE_DEVICE_NAME(ctypes.Structure):
    _fields_ = [
        ("header", DISPLAYCONFIG_DEVICE_INFO_HEADER),
        ("viewGdiDeviceName", ctypes.c_wchar * 32),
    ]


class DISPLAYCONFIG_TARGET_DEVICE_NAME(ctypes.Structure):
    _fields_ = [
        ("header", DISPLAYCONFIG_DEVICE_INFO_HEADER),
        ("flags", wintypes.UINT),
        ("outputTechnology", wintypes.UINT),
        ("edidManufactureId", ctypes.c_uint16),
        ("edidProductCodeId", ctypes.c_uint16),
        ("connectorInstance", wintypes.UINT),
        ("monitorFriendlyDeviceName", ctypes.c_wchar * 64),
        ("monitorDevicePath", ctypes.c_wchar * 128),
    ]


class DISPLAYCONFIG_TARGET_PREFERRED_MODE(ctypes.Structure):
    _fields_ = [
        ("header", DISPLAYCONFIG_DEVICE_INFO_HEADER),
        ("width", wintypes.UINT),
        ("height", wintypes.UINT),
        ("targetMode", DISPLAYCONFIG_TARGET_MODE),
    ]


class DISPLAYCONFIG_GET_ADVANCED_COLOR_INFO(ctypes.Structure):
    _fields_ = [
        ("header", DISPLAYCONFIG_DEVICE_INFO_HEADER),
        ("value", wintypes.UINT),
        ("colorEncoding", wintypes.UINT),
        ("bitsPerColorChannel", wintypes.UINT),
    ]


class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", ctypes.c_wchar * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPosition_x", wintypes.LONG),
        ("dmPosition_y", wintypes.LONG),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", ctypes.c_wchar * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", ctypes.c_wchar * 32),
    ]


def _ps_json(script: str, timeout: int = 20) -> Any:
    code, out, _ = run_powershell(f"{script} | ConvertTo-Json -Depth 4 -Compress", timeout=timeout)
    if code != 0 or not out.strip():
        return None
    try:
        return json.loads(out.strip())
    except json.JSONDecodeError:
        return None


def _as_list(data: Any) -> List[Dict[str, Any]]:
    if data is None:
        return []
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _classify_gpu(name: str, pnp: str, vram_mb: int) -> Tuple[str, bool]:
    upper_name = name.upper()
    upper_pnp = pnp.upper()
    if "VEN_1002" in upper_pnp or "AMD" in upper_name or "RADEON" in upper_name:
        vendor = "AMD"
    elif "VEN_10DE" in upper_pnp or "NVIDIA" in upper_name or "GEFORCE" in upper_name or "RTX" in upper_name:
        vendor = "NVIDIA"
    elif "VEN_8086" in upper_pnp or "INTEL" in upper_name:
        vendor = "Intel"
    else:
        vendor = "Otro"

    is_virtual = any(k in upper_name for k in ("MICROSOFT BASIC", "PARSEC", "VIRTUAL", "REMOTE", "CITRIX"))
    is_integrated = any(
        k in upper_name
        for k in ("UHD GRAPHICS", "HD GRAPHICS", "IRIS", "RADEON(TM) GRAPHICS", "VEGA 8", "VEGA 7")
    )
    is_dedicated = not is_virtual and (
        vendor == "NVIDIA"
        or (vendor == "AMD" and not is_integrated and any(k in upper_name for k in ("RX ", "PRO ", "RADEON VII", "XT", "R9", "R7")))
        or (vendor == "Intel" and "ARC" in upper_name)
        or (vram_mb >= 3500 and not is_integrated)
    )
    return vendor, is_dedicated


def _detect_gpus_from_registry() -> List[GpuInfo]:
    """Respaldo rápido leyendo la clase de adaptadores de pantalla en el Registro de Windows."""
    gpus: List[GpuInfo] = []
    if winreg is None:
        return gpus

    video_class = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, video_class) as cls_key:
            for i in range(16):
                try:
                    sub_name = winreg.EnumKey(cls_key, i)
                except OSError:
                    break
                if not sub_name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(cls_key, sub_name) as dev_key:
                        def _q(val_name: str, default: Any = "") -> Any:
                            try:
                                return winreg.QueryValueEx(dev_key, val_name)[0]
                            except OSError:
                                return default

                        name = str(_q("DriverDesc", "")).strip()
                        if not name:
                            continue
                        driver_ver = str(_q("DriverVersion", "Desconocida"))
                        driver_date = str(_q("DriverDate", ""))
                        match_id = str(_q("MatchingDeviceId", "")).upper()

                        qw_mem = _q("HardwareInformation.qwMemorySize", None)
                        vram_mb = 0
                        if isinstance(qw_mem, int) and qw_mem > 0:
                            vram_mb = int(qw_mem // (1024 * 1024))
                        else:
                            mem_bin = _q("HardwareInformation.MemorySize", None)
                            if isinstance(mem_bin, int) and mem_bin > 0:
                                vram_mb = int(mem_bin // (1024 * 1024))
                            elif isinstance(mem_bin, bytes) and len(mem_bin) >= 4:
                                vram_mb = int(int.from_bytes(mem_bin[:4], "little") // (1024 * 1024))

                        vendor, is_dedicated = _classify_gpu(name, match_id, vram_mb)
                        gpus.append(
                            GpuInfo(
                                name=name,
                                vendor=vendor,
                                driver_version=driver_ver,
                                driver_date=driver_date,
                                vram_mb=vram_mb,
                                pnp_device_id=match_id,
                                is_dedicated=is_dedicated,
                            )
                        )
                except OSError:
                    continue
    except OSError:
        pass
    return gpus


def detect_gpus() -> List[GpuInfo]:
    """Detecta GPUs instaladas, fabricante, driver y VRAM (WMI -> CIM -> Registro)."""
    gpus: List[GpuInfo] = []
    raw_items: List[Dict[str, Any]] = []

    if wmi_lib is not None:
        com_inited = False
        try:
            if pythoncom is not None:
                pythoncom.CoInitialize()
                com_inited = True
            conn = wmi_lib.WMI()
            for vc in conn.Win32_VideoController():
                raw_items.append(
                    {
                        "Name": getattr(vc, "Name", ""),
                        "DriverVersion": getattr(vc, "DriverVersion", ""),
                        "DriverDate": getattr(vc, "DriverDate", ""),
                        "AdapterRAM": getattr(vc, "AdapterRAM", 0),
                        "PNPDeviceID": getattr(vc, "PNPDeviceID", ""),
                    }
                )
        except Exception:
            raw_items = []
        finally:
            if com_inited and pythoncom is not None:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

    if not raw_items:
        data = _ps_json(
            "Get-CimInstance Win32_VideoController | "
            "Select-Object Name, DriverVersion, DriverDate, AdapterRAM, PNPDeviceID"
        )
        raw_items = _as_list(data)

    for item in raw_items:
        name = str(item.get("Name") or "GPU desconocida").strip()
        pnp = str(item.get("PNPDeviceID") or "").upper()
        vram_bytes = int(item.get("AdapterRAM") or 0)
        vram_mb = int(vram_bytes / (1024 * 1024)) if vram_bytes > 0 else 0
        vendor, is_dedicated = _classify_gpu(name, pnp, vram_mb)

        driver_date_raw = str(item.get("DriverDate") or "")
        if "Date(" in driver_date_raw:
            driver_date = ""
        elif len(driver_date_raw) >= 8 and driver_date_raw[:8].isdigit():
            driver_date = f"{driver_date_raw[:4]}-{driver_date_raw[4:6]}-{driver_date_raw[6:8]}"
        else:
            driver_date = driver_date_raw[:10]

        gpus.append(
            GpuInfo(
                name=name,
                vendor=vendor,
                driver_version=str(item.get("DriverVersion") or "Desconocida"),
                driver_date=driver_date,
                vram_mb=vram_mb,
                pnp_device_id=pnp,
                is_dedicated=is_dedicated,
            )
        )

    if not gpus:
        gpus = _detect_gpus_from_registry()
    else:
        # Win32_VideoController.AdapterRAM es uint32 (desborda a 0 o 4095 MB en GPUs > 4 GB).
        # Enriquecer VRAM con HardwareInformation.qwMemorySize (64-bit) desde el Registro.
        reg_gpus = _detect_gpus_from_registry()
        for gpu in gpus:
            if gpu.vram_mb <= 0 or gpu.vram_mb in (4095, 4096):
                match = next(
                    (rg for rg in reg_gpus if rg.name.lower() == gpu.name.lower() and rg.vram_mb > gpu.vram_mb),
                    None,
                )
                if match is not None:
                    gpu.vram_mb = match.vram_mb
                    _, gpu.is_dedicated = _classify_gpu(gpu.name, gpu.pnp_device_id, gpu.vram_mb)
    return gpus


def _get_monitor_dpi_map() -> Dict[str, Tuple[int, bool]]:
    """Devuelve {gdi_device_name: (dpi_percent, is_primary)} usando EnumDisplayMonitors + GetDpiForMonitor."""
    result: Dict[str, Tuple[int, bool]] = {}
    if sys.platform != "win32":
        return result

    user32 = ctypes.windll.user32
    shcore = getattr(ctypes.windll, "shcore", None)

    # Asegurar que nuestra consulta lea DPI real por monitor (sin virtualización)
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    except Exception:
        try:
            if shcore is not None:
                shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        except Exception:
            pass

    MONITORENUMPROC = ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HMONITOR,
        wintypes.HDC,
        ctypes.POINTER(wintypes.RECT),
        wintypes.LPARAM,
    )

    def _callback(hmonitor, _hdc, _lprect, _lparam):
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmonitor, ctypes.byref(mi)):
            device = mi.szDevice
            is_primary = bool(mi.dwFlags & 1)
            dpi_x = wintypes.UINT(96)
            dpi_y = wintypes.UINT(96)
            dpi_pct = 100
            if shcore is not None:
                try:
                    hr = shcore.GetDpiForMonitor(hmonitor, MDT_EFFECTIVE_DPI, ctypes.byref(dpi_x), ctypes.byref(dpi_y))
                    if hr == 0 and dpi_x.value > 0:
                        dpi_pct = int(round((dpi_x.value / 96.0) * 100))
                except Exception:
                    pass
            result[device] = (dpi_pct, is_primary)
        return True

    try:
        user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(_callback), 0)
    except Exception:
        pass
    return result


def _get_max_supported_hz(device_name: str, width: int, height: int) -> Tuple[float, int]:
    """Consulta EnumDisplaySettingsExW para obtener la máxima frecuencia soportada en la resolución dada y bpp."""
    if sys.platform != "win32" or not device_name:
        return 0.0, 32

    user32 = ctypes.windll.user32
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    current_bpp = 32
    max_hz = 0.0

    if user32.EnumDisplaySettingsExW(device_name, ENUM_CURRENT_SETTINGS, ctypes.byref(dm), 0):
        current_bpp = int(dm.dmBitsPerPel or 32)
        if dm.dmDisplayFrequency:
            max_hz = float(dm.dmDisplayFrequency)

    mode_num = 0
    while True:
        dm_iter = DEVMODEW()
        dm_iter.dmSize = ctypes.sizeof(DEVMODEW)
        if not user32.EnumDisplaySettingsExW(device_name, mode_num, ctypes.byref(dm_iter), 0):
            break
        if dm_iter.dmPelsWidth == width and dm_iter.dmPelsHeight == height:
            if float(dm_iter.dmDisplayFrequency) > max_hz:
                max_hz = float(dm_iter.dmDisplayFrequency)
        mode_num += 1
        if mode_num > 1000:
            break

    return max_hz, current_bpp


def detect_displays() -> List[DisplayInfo]:
    """Detecta todos los monitores activos: resolución activa/nativa, Hz, profundidad color, HDR, RGB/YCbCr y DPI%."""
    displays: List[DisplayInfo] = []
    if sys.platform != "win32":
        return displays

    user32 = ctypes.windll.user32
    dpi_map = _get_monitor_dpi_map()

    num_paths = wintypes.UINT(0)
    num_modes = wintypes.UINT(0)
    err = user32.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(num_paths), ctypes.byref(num_modes))
    if err == 0 and num_paths.value > 0:
        paths = (DISPLAYCONFIG_PATH_INFO * num_paths.value)()
        modes = (DISPLAYCONFIG_MODE_INFO * num_modes.value)()
        err = user32.QueryDisplayConfig(
            QDC_ONLY_ACTIVE_PATHS,
            ctypes.byref(num_paths),
            paths,
            ctypes.byref(num_modes),
            modes,
            None,
        )
        if err == 0:
            for idx in range(num_paths.value):
                path = paths[idx]
                src = path.sourceInfo
                tgt = path.targetInfo

                # Nombre GDI de origen (\\.\DISPLAY1)
                src_name_req = DISPLAYCONFIG_SOURCE_DEVICE_NAME()
                src_name_req.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME
                src_name_req.header.size = ctypes.sizeof(DISPLAYCONFIG_SOURCE_DEVICE_NAME)
                src_name_req.header.adapterId = src.adapterId
                src_name_req.header.id = src.id
                gdi_name = f"\\\\.\\DISPLAY{idx + 1}"
                if user32.DisplayConfigGetDeviceInfo(ctypes.byref(src_name_req)) == 0:
                    if src_name_req.viewGdiDeviceName:
                        gdi_name = src_name_req.viewGdiDeviceName

                # Nombre amigable del monitor y tipo de conector
                tgt_name_req = DISPLAYCONFIG_TARGET_DEVICE_NAME()
                tgt_name_req.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME
                tgt_name_req.header.size = ctypes.sizeof(DISPLAYCONFIG_TARGET_DEVICE_NAME)
                tgt_name_req.header.adapterId = tgt.adapterId
                tgt_name_req.header.id = tgt.id
                friendly_name = f"Monitor {idx + 1}"
                conn_type = OUTPUT_TECH_MAP.get(int(tgt.outputTechnology), "Desconocido")
                if user32.DisplayConfigGetDeviceInfo(ctypes.byref(tgt_name_req)) == 0:
                    if tgt_name_req.monitorFriendlyDeviceName:
                        friendly_name = tgt_name_req.monitorFriendlyDeviceName.strip()
                    conn_type = OUTPUT_TECH_MAP.get(int(tgt_name_req.outputTechnology), conn_type)

                # Resolución activa (desde sourceMode o targetMode)
                active_w, active_h = 0, 0
                if src.modeInfoIdx < num_modes.value:
                    sm = modes[src.modeInfoIdx]
                    if sm.infoType == DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
                        active_w = int(sm.u.sourceMode.width)
                        active_h = int(sm.u.sourceMode.height)

                # Frecuencia de actualización exacta
                refresh_hz = 0.0
                if tgt.refreshRate.Denominator > 0:
                    refresh_hz = round(tgt.refreshRate.Numerator / tgt.refreshRate.Denominator, 2)
                elif tgt.modeInfoIdx < num_modes.value:
                    tm = modes[tgt.modeInfoIdx]
                    if tm.infoType == DISPLAYCONFIG_MODE_INFO_TYPE_TARGET:
                        vs = tm.u.targetMode.targetVideoSignalInfo.vSyncFreq
                        if vs.Denominator > 0:
                            refresh_hz = round(vs.Numerator / vs.Denominator, 2)

                # Resolución nativa preferida del panel
                native_w, native_h = active_w, active_h
                pref_req = DISPLAYCONFIG_TARGET_PREFERRED_MODE()
                pref_req.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_PREFERRED_MODE
                pref_req.header.size = ctypes.sizeof(DISPLAYCONFIG_TARGET_PREFERRED_MODE)
                pref_req.header.adapterId = tgt.adapterId
                pref_req.header.id = tgt.id
                if user32.DisplayConfigGetDeviceInfo(ctypes.byref(pref_req)) == 0:
                    if pref_req.width > 0 and pref_req.height > 0:
                        native_w = int(pref_req.width)
                        native_h = int(pref_req.height)

                # Color avanzado: HDR, profundidad por canal (8/10/12 bpc) y formato de píxeles (RGB vs YCbCr)
                hdr_supported = False
                hdr_enabled = False
                bpc = 8
                color_encoding = "Desconocido"

                adv_req = DISPLAYCONFIG_GET_ADVANCED_COLOR_INFO()
                adv_req.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_ADVANCED_COLOR_INFO
                adv_req.header.size = ctypes.sizeof(DISPLAYCONFIG_GET_ADVANCED_COLOR_INFO)
                adv_req.header.adapterId = tgt.adapterId
                adv_req.header.id = tgt.id
                if user32.DisplayConfigGetDeviceInfo(ctypes.byref(adv_req)) == 0:
                    val = int(adv_req.value)
                    hdr_supported = bool(val & 0x1)
                    hdr_enabled = bool(val & 0x2)
                    bpc = int(adv_req.bitsPerColorChannel or 8)
                    color_encoding = COLOR_ENCODING_MAP.get(int(adv_req.colorEncoding), f"Código {adv_req.colorEncoding}")

                dpi_pct, is_primary = dpi_map.get(gdi_name, (100, idx == 0))
                max_hz, bpp = _get_max_supported_hz(gdi_name, active_w, active_h)

                displays.append(
                    DisplayInfo(
                        device_name=gdi_name,
                        friendly_name=friendly_name,
                        is_primary=is_primary,
                        active_width=active_w,
                        active_height=active_h,
                        native_width=native_w,
                        native_height=native_h,
                        refresh_rate_hz=refresh_hz,
                        max_supported_hz=max(max_hz, refresh_hz),
                        bits_per_pixel=bpp,
                        bits_per_color_channel=bpc,
                        color_encoding=color_encoding,
                        hdr_supported=hdr_supported,
                        hdr_enabled=hdr_enabled,
                        dpi_percent=dpi_pct,
                        connection_type=conn_type,
                    )
                )

    # Fallback básico con EnumDisplaySettings si DisplayConfig no devolvió nada
    if not displays:
        for gdi_name, (dpi_pct, is_primary) in dpi_map.items():
            dm = DEVMODEW()
            dm.dmSize = ctypes.sizeof(DEVMODEW)
            if user32.EnumDisplaySettingsExW(gdi_name, ENUM_CURRENT_SETTINGS, ctypes.byref(dm), 0):
                displays.append(
                    DisplayInfo(
                        device_name=gdi_name,
                        friendly_name=gdi_name.replace("\\\\.\\", ""),
                        is_primary=is_primary,
                        active_width=int(dm.dmPelsWidth),
                        active_height=int(dm.dmPelsHeight),
                        native_width=int(dm.dmPelsWidth),
                        native_height=int(dm.dmPelsHeight),
                        refresh_rate_hz=float(dm.dmDisplayFrequency),
                        max_supported_hz=float(dm.dmDisplayFrequency),
                        bits_per_pixel=int(dm.dmBitsPerPel or 32),
                        dpi_percent=dpi_pct,
                    )
                )

    return displays


def detect_amd_adrenalin(gpus: List[GpuInfo], displays: List[DisplayInfo]) -> AmdAdrenalinInfo:
    """Inspecciona en solo lectura el estado de GPU AMD, servicios Adrenalin y claves de registro relevantes."""
    info = AmdAdrenalinInfo()
    info.amd_gpu_detected = any(g.vendor == "AMD" for g in gpus)

    # Buscar servicios AMD instalados
    svc_data = _ps_json(
        "Get-CimInstance Win32_Service | "
        "Where-Object { $_.Name -match 'AMD|atie|Radeon' -or $_.DisplayName -match 'AMD|Radeon' } | "
        "Select-Object Name, DisplayName, State"
    )
    for svc in _as_list(svc_data):
        name = str(svc.get("DisplayName") or svc.get("Name") or "")
        state = str(svc.get("State") or "")
        info.services_detected.append(f"{name} ({state})")

    # Verificar si RadeonSoftware / Adrenalin está instalado o ejecutándose
    proc_data = _ps_json(
        "Get-Process -ErrorAction SilentlyContinue | "
        "Where-Object { $_.ProcessName -match 'RadeonSoftware|AMDRSServ|atiesrxx' } | "
        "Select-Object ProcessName"
    )
    if _as_list(proc_data):
        info.adrenalin_running = True
        info.adrenalin_installed = True

    if winreg is not None:
        # Revisar existencia de carpeta de configuración de AMD CN (Adrenalin)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\AMD\CN"):
                info.adrenalin_installed = True
                info.registry_findings["HKCU\\Software\\AMD\\CN"] = "Presente (AMD Software: Adrenalin detectado)"
        except OSError:
            pass

        # Inspección segura de solo lectura en el controlador de video AMD
        video_class = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        interesting_keywords = (
            "PIXELFORMAT",
            "GPUSCALING",
            "SCALING",
            "SHARPEN",
            "RSR",
            "SUPERRESOLUTION",
            "YCBCR",
            "CHROMA",
            "FREESYNC",
            "DALR6",
        )
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, video_class) as cls_key:
                for i in range(16):
                    try:
                        sub_name = winreg.EnumKey(cls_key, i)
                    except OSError:
                        break
                    if not sub_name.isdigit():
                        continue
                    try:
                        with winreg.OpenKey(cls_key, sub_name) as dev_key:
                            try:
                                provider = str(winreg.QueryValueEx(dev_key, "ProviderName")[0])
                            except OSError:
                                provider = ""
                            try:
                                match_id = str(winreg.QueryValueEx(dev_key, "MatchingDeviceId")[0]).upper()
                            except OSError:
                                match_id = ""

                            if "AMD" not in provider.upper() and "VEN_1002" not in match_id:
                                continue

                            info.amd_gpu_detected = True
                            # Leer valores clave sin modificar nada
                            idx = 0
                            while True:
                                try:
                                    val_name, val_data, _ = winreg.EnumValue(dev_key, idx)
                                except OSError:
                                    break
                                idx += 1
                                upper_vn = val_name.upper()
                                if any(k in upper_vn for k in interesting_keywords):
                                    display_val = val_data.hex() if isinstance(val_data, bytes) else str(val_data)
                                    if len(display_val) > 60:
                                        display_val = display_val[:57] + "..."
                                    info.registry_findings[f"Class\\{sub_name}\\{val_name}"] = display_val
                    except OSError:
                        continue
        except OSError:
            pass

    # Analizar señal real de los monitores para advertencias de nitidez/color
    for disp in displays:
        if "4:2:2" in disp.color_encoding or "4:2:0" in disp.color_encoding:
            info.warnings.append(
                f"{disp.friendly_name} usa submuestreo de croma '{disp.color_encoding}', "
                "lo que provoca bordes con halo de color y texto menos nítido en monitores de PC."
            )
        if disp.native_width > 0 and (
            disp.active_width != disp.native_width or disp.active_height != disp.native_height
        ):
            info.warnings.append(
                f"{disp.friendly_name} está en {disp.active_width}x{disp.active_height} en lugar de su "
                f"resolución nativa {disp.native_width}x{disp.native_height}, generando reescalado borroso."
            )

    if info.amd_gpu_detected:
        info.manual_checks = [
            "Formato de píxeles (crítico para nitidez de texto): En AMD Software: Adrenalin Edition -> "
            "Juegos -> Pantalla -> 'Formato de píxeles' -> seleccionar 'RGB 4:4:4 Estándar de píxeles PC (RGB completo)'. "
            "Evitar YCbCr 4:2:2 o 4:2:0 en monitores de PC.",
            "Radeon Super Resolution (RSR): En Juegos -> Gráficos -> comprobar que 'Radeon Super Resolution' esté DESACTIVADO "
            "para escritorio/uso general, ya que fuerza resoluciones no nativas reescaladas.",
            "Nitidez de imagen de Radeon (RIS / Image Sharpening): En Juegos -> Gráficos -> revisar 'Nitidez de imagen de Radeon'. "
            "Un porcentaje excesivo (80–100%) genera artefactos/halos alrededor de las letras; mantenerlo desactivado en escritorio o moderado (20–40%) solo por juego.",
            "Escalado de GPU: En Juegos -> Pantalla -> si el monitor está en su resolución nativa, mantener 'Escalado de GPU' desactivado "
            "(o 'Mantener relación de aspecto' si necesitas escalar contenido antiguo).",
            "Nota técnica: Los perfiles globales de Adrenalin (RSR, RIS, formato de píxeles) se administran desde la interfaz interna de AMD "
            "y no es seguro alterarlos por registro directamente; ajústalos desde AMD Software: Adrenalin Edition.",
        ]

    return info
