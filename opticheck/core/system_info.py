"""Detección de CPU, plan de energía, memoria RAM, almacenamiento y Windows.

Prioriza `wmi` / `psutil` (rápidos y nativos), con respaldo en PowerShell CIM y APIs Win32/Registro
para funcionar incluso en sistemas con el repositorio WMI dañado o restringido.
"""

from __future__ import annotations

import ctypes
import json
import os
import platform
import re
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from opticheck.models import (
    CpuInfo,
    PartitionInfo,
    RamInfo,
    RamModuleInfo,
    StorageDriveInfo,
    StorageInfo,
    WindowsSystemInfo,
)
from opticheck.utils.admin import is_admin
from opticheck.utils.subprocess_runner import run_command, run_powershell

try:
    import psutil
except ImportError:
    psutil = None  # type: ignore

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


SMBIOS_MEMORY_TYPES: Dict[int, str] = {
    20: "DDR",
    21: "DDR2",
    24: "DDR3",
    26: "DDR4",
    27: "LPDDR",
    28: "LPDDR2",
    29: "LPDDR3",
    30: "LPDDR4",
    34: "DDR5",
    35: "LPDDR5",
}

STORAGE_MEDIA_TYPES: Dict[int, str] = {
    0: "Desconocido",
    3: "HDD",
    4: "SSD",
    5: "SCM",
}

STORAGE_BUS_TYPES: Dict[int, str] = {
    0: "Desconocido",
    3: "ATA",
    7: "USB",
    8: "RAID",
    11: "SATA",
    12: "SD",
    17: "NVMe",
}

STORAGE_HEALTH_STATUS: Dict[int, str] = {
    0: "Saludable",
    1: "Advertencia",
    2: "Crítico",
    5: "Desconocido",
}


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def _wmi_query(class_name: str, namespace: str = "root\\cimv2") -> Optional[List[Any]]:
    """Consulta WMI nativa con inicialización COM segura para hilos secundarios (QThread)."""
    if wmi_lib is None:
        return None
    com_inited = False
    try:
        if pythoncom is not None:
            pythoncom.CoInitialize()
            com_inited = True
        conn = wmi_lib.WMI(namespace=namespace)
        return list(getattr(conn, class_name)())
    except Exception:
        return None
    finally:
        if com_inited and pythoncom is not None:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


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


def detect_power_plans() -> Tuple[str, str, List[Dict[str, str]]]:
    """Obtiene el plan de energía activo y la lista de planes disponibles vía powercfg."""
    active_guid = ""
    active_name = "Desconocido"
    plans: List[Dict[str, str]] = []

    guid_pattern = re.compile(
        r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\s*\(([^)]+)\)"
    )

    code, out, _ = run_command(["powercfg", "/list"], timeout=10)
    if code == 0 and out:
        for line in out.splitlines():
            match = guid_pattern.search(line)
            if match:
                guid, name = match.group(1).lower(), match.group(2).strip()
                is_active = "*" in line[match.end() :]
                plans.append({"guid": guid, "name": name, "active": "true" if is_active else "false"})
                if is_active:
                    active_guid = guid
                    active_name = name

    if not active_guid:
        code, out, _ = run_command(["powercfg", "/getactivescheme"], timeout=10)
        if code == 0 and out:
            match = guid_pattern.search(out)
            if match:
                active_guid = match.group(1).lower()
                active_name = match.group(2).strip()

    return active_guid, active_name, plans


def detect_cpu() -> CpuInfo:
    """Detecta modelo exacto de CPU, núcleos físicos/hilos y plan de energía activo."""
    info = CpuInfo(architecture=platform.machine() or "")

    wmi_cpus = _wmi_query("Win32_Processor")
    if wmi_cpus:
        info.name = str(getattr(wmi_cpus[0], "Name", "") or "No detectado").strip()
        info.physical_cores = sum(int(getattr(c, "NumberOfCores", 0) or 0) for c in wmi_cpus)
        info.logical_threads = sum(int(getattr(c, "NumberOfLogicalProcessors", 0) or 0) for c in wmi_cpus)
        info.max_clock_mhz = int(getattr(wmi_cpus[0], "MaxClockSpeed", 0) or 0)
    else:
        data = _ps_json(
            "Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed"
        )
        items = _as_list(data)
        if items:
            first = items[0]
            info.name = str(first.get("Name") or "No detectado").strip()
            info.physical_cores = sum(int(i.get("NumberOfCores") or 0) for i in items)
            info.logical_threads = sum(int(i.get("NumberOfLogicalProcessors") or 0) for i in items)
            info.max_clock_mhz = int(first.get("MaxClockSpeed") or 0)

    if info.physical_cores == 0 and psutil is not None:
        info.physical_cores = psutil.cpu_count(logical=False) or 0
    if info.logical_threads == 0:
        info.logical_threads = (psutil.cpu_count(logical=True) if psutil else os.cpu_count()) or 0

    if info.name == "No detectado" and winreg is not None:
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                info.name = str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
                if info.max_clock_mhz == 0:
                    try:
                        info.max_clock_mhz = int(winreg.QueryValueEx(key, "~MHz")[0])
                    except OSError:
                        pass
        except Exception:
            pass

    # Heurística de núcleos físicos si WMI/psutil no estuvieron disponibles pero el nombre incluye "12-Core"
    if info.physical_cores == 0:
        m = re.search(r"(\d+)-Core", info.name, re.IGNORECASE)
        if m:
            info.physical_cores = int(m.group(1))
        elif info.logical_threads >= 2:
            info.physical_cores = info.logical_threads // 2

    guid, name, plans = detect_power_plans()
    info.power_plan_guid = guid
    info.power_plan_name = name
    info.available_power_plans = plans
    return info


def _win32_total_ram() -> Tuple[float, float]:
    """Obtiene RAM total (GB) y % de uso mediante GlobalMemoryStatusEx (sin dependencias)."""
    if sys.platform != "win32":
        return 0.0, 0.0
    try:
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return round(stat.ullTotalPhys / (1024**3), 2), float(stat.dwMemoryLoad)
    except Exception:
        pass
    return 0.0, 0.0


def detect_ram() -> RamInfo:
    """Detecta módulos de RAM, capacidad, tipo (DDR4/DDR5) y si corre a velocidad base (sin XMP/EXPO)."""
    info = RamInfo()
    if psutil is not None:
        vm = psutil.virtual_memory()
        info.total_gb = round(vm.total / (1024**3), 2)
        info.used_percent = float(vm.percent)
    else:
        info.total_gb, info.used_percent = _win32_total_ram()

    items: List[Dict[str, Any]] = []
    wmi_mem = _wmi_query("Win32_PhysicalMemory")
    if wmi_mem:
        for m in wmi_mem:
            items.append(
                {
                    "Capacity": getattr(m, "Capacity", 0),
                    "Speed": getattr(m, "Speed", 0),
                    "ConfiguredClockSpeed": getattr(m, "ConfiguredClockSpeed", 0),
                    "SMBIOSMemoryType": getattr(m, "SMBIOSMemoryType", 0),
                    "Manufacturer": getattr(m, "Manufacturer", ""),
                    "PartNumber": getattr(m, "PartNumber", ""),
                    "DeviceLocator": getattr(m, "DeviceLocator", ""),
                }
            )
    else:
        data = _ps_json(
            "Get-CimInstance Win32_PhysicalMemory | "
            "Select-Object Capacity, Speed, ConfiguredClockSpeed, SMBIOSMemoryType, Manufacturer, PartNumber, DeviceLocator"
        )
        items = _as_list(data)

    modules: List[RamModuleInfo] = []
    for item in items:
        cap_bytes = int(item.get("Capacity") or 0)
        cap_gb = round(cap_bytes / (1024**3), 2)
        speed = int(item.get("Speed") or 0)
        configured = int(item.get("ConfiguredClockSpeed") or speed or 0)
        smbios_type = int(item.get("SMBIOSMemoryType") or 0)
        mem_type = SMBIOS_MEMORY_TYPES.get(smbios_type, "Desconocido")
        modules.append(
            RamModuleInfo(
                capacity_gb=cap_gb,
                speed_mhz=speed,
                configured_speed_mhz=configured,
                memory_type=mem_type,
                manufacturer=str(item.get("Manufacturer") or "").strip(),
                part_number=str(item.get("PartNumber") or "").strip(),
                slot=str(item.get("DeviceLocator") or "").strip(),
            )
        )

    info.modules = modules
    info.module_count = len(modules)
    if info.total_gb == 0.0 and modules:
        info.total_gb = round(sum(m.capacity_gb for m in modules), 2)

    if modules:
        configured_speeds = [m.configured_speed_mhz for m in modules if m.configured_speed_mhz > 0]
        rated_speeds = [m.speed_mhz for m in modules if m.speed_mhz > 0]
        info.configured_speed_mhz = min(configured_speeds) if configured_speeds else 0
        info.rated_speed_mhz = max(rated_speeds) if rated_speeds else info.configured_speed_mhz

        known_types = [m.memory_type for m in modules if m.memory_type != "Desconocido"]
        if known_types:
            info.memory_type = known_types[0]
        elif info.configured_speed_mhz >= 4400:
            info.memory_type = "DDR5"
        elif info.configured_speed_mhz >= 2100:
            info.memory_type = "DDR4"

        speed = info.configured_speed_mhz
        if info.memory_type == "DDR4" and 0 < speed <= 2400:
            info.below_expected_xmp = True
            info.xmp_note = (
                f"La RAM DDR4 opera a {speed} MHz (frecuencia base JEDEC). "
                "Si tus módulos soportan 3000–3600+ MHz, revisa si el perfil XMP/DOCP está activo en BIOS."
            )
        elif info.memory_type == "DDR5" and 0 < speed <= 4800:
            info.below_expected_xmp = True
            info.xmp_note = (
                f"La RAM DDR5 opera a {speed} MHz (frecuencia base JEDEC). "
                "Si tus módulos son de 5600–6000+ MHz, verifica si el perfil EXPO/XMP está activado en BIOS."
            )
        elif info.rated_speed_mhz > 0 and speed > 0 and speed < info.rated_speed_mhz:
            info.below_expected_xmp = True
            info.xmp_note = (
                f"La RAM está configurada a {speed} MHz, por debajo de la velocidad reportada ({info.rated_speed_mhz} MHz)."
            )
        else:
            info.xmp_note = (
                f"Velocidad configurada saludable ({speed} MHz, {info.memory_type})."
                if speed > 0
                else "No se pudo leer la frecuencia exacta de la RAM."
            )
    else:
        info.xmp_note = "Capacidad detectada vía Win32; ejecuta con acceso WMI habilitado para ver módulos y frecuencia MHz."

    return info


def _win32_logical_partitions() -> List[PartitionInfo]:
    """Fallback Win32 para listar discos locales fijos y su espacio libre sin psutil/WMI."""
    parts: List[PartitionInfo] = []
    if sys.platform != "win32":
        return parts
    try:
        kernel32 = ctypes.windll.kernel32
        mask = kernel32.GetLogicalDrives()
        for idx in range(26):
            if not (mask & (1 << idx)):
                continue
            root = f"{chr(65 + idx)}:\\"
            drive_type = kernel32.GetDriveTypeW(root)
            if drive_type != 3:  # DRIVE_FIXED
                continue
            free_avail = ctypes.c_uint64(0)
            total_bytes = ctypes.c_uint64(0)
            total_free = ctypes.c_uint64(0)
            if kernel32.GetDiskFreeSpaceExW(
                root,
                ctypes.byref(free_avail),
                ctypes.byref(total_bytes),
                ctypes.byref(total_free),
            ):
                tot = total_bytes.value
                fre = total_free.value
                used_pct = round(((tot - fre) / tot) * 100, 1) if tot > 0 else 0.0
                parts.append(
                    PartitionInfo(
                        mountpoint=root,
                        label="",
                        filesystem="NTFS",
                        total_gb=round(tot / (1024**3), 1),
                        free_gb=round(fre / (1024**3), 1),
                        used_percent=used_pct,
                    )
                )
    except Exception:
        pass
    return parts


def detect_storage() -> StorageInfo:
    """Detecta discos físicos (NVMe/SSD/HDD + salud) y espacio libre por partición."""
    info = StorageInfo()

    disk_items: List[Dict[str, Any]] = []
    wmi_disks = _wmi_query("MSFT_PhysicalDisk", namespace="root\\Microsoft\\Windows\\Storage")
    if wmi_disks:
        for d in wmi_disks:
            disk_items.append(
                {
                    "FriendlyName": getattr(d, "FriendlyName", ""),
                    "MediaType": getattr(d, "MediaType", 0),
                    "BusType": getattr(d, "BusType", 0),
                    "Size": getattr(d, "Size", 0),
                    "HealthStatus": getattr(d, "HealthStatus", 5),
                    "OperationalStatus": getattr(d, "OperationalStatus", ""),
                }
            )
    else:
        disks_data = _ps_json(
            "Get-CimInstance -Namespace root\\Microsoft\\Windows\\Storage -ClassName MSFT_PhysicalDisk | "
            "Select-Object FriendlyName, MediaType, BusType, Size, HealthStatus, OperationalStatus"
        )
        disk_items = _as_list(disks_data)

    for d in disk_items:
        bus_raw = d.get("BusType")
        media_raw = d.get("MediaType")
        health_raw = d.get("HealthStatus")

        bus_type = STORAGE_BUS_TYPES.get(int(bus_raw), str(bus_raw)) if isinstance(bus_raw, int) else str(bus_raw or "Desconocido")
        media_type = STORAGE_MEDIA_TYPES.get(int(media_raw), str(media_raw)) if isinstance(media_raw, int) else str(media_raw or "Desconocido")
        if bus_type == "NVMe":
            media_type = "NVMe"
        health = STORAGE_HEALTH_STATUS.get(int(health_raw), str(health_raw)) if isinstance(health_raw, int) else str(health_raw or "Desconocido")

        op_status = d.get("OperationalStatus")
        if isinstance(op_status, (list, tuple)):
            op_str = ", ".join(str(x) for x in op_status)
        else:
            op_str = str(op_status or "")

        size_gb = round(int(d.get("Size") or 0) / (1024**3), 1)
        drive = StorageDriveInfo(
            model=str(d.get("FriendlyName") or "Disco físico").strip(),
            media_type=media_type,
            bus_type=bus_type,
            size_gb=size_gb,
            health_status=health,
            operational_status=op_str,
        )
        info.physical_drives.append(drive)
        if media_type in ("NVMe", "SSD"):
            info.has_nvme_or_ssd = True

    # Fallback de registro para modelos de disco (NVMe/SCSI) si WMI Storage no respondió
    if not info.physical_drives and winreg is not None:
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Services\disk\Enum",
            ) as dk:
                count = int(winreg.QueryValueEx(dk, "Count")[0])
                for i in range(count):
                    enum_val = str(winreg.QueryValueEx(dk, str(i))[0])
                    upper_v = enum_val.upper()
                    media = "NVMe" if "NVME" in upper_v else ("SSD" if "SSD" in upper_v else "Desconocido")
                    bus = "NVMe" if "NVME" in upper_v else ("USB" if "USBSTOR" in upper_v else "SATA/SCSI")
                    model = enum_val.split("\\")[1] if "\\" in enum_val else enum_val
                    info.physical_drives.append(
                        StorageDriveInfo(
                            model=model,
                            media_type=media,
                            bus_type=bus,
                            size_gb=0.0,
                            health_status="Desconocido",
                        )
                    )
                    if media in ("NVMe", "SSD"):
                        info.has_nvme_or_ssd = True
        except OSError:
            pass

    # Particiones lógicas
    if psutil is not None:
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in part.opts or not part.fstype:
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
                info.partitions.append(
                    PartitionInfo(
                        mountpoint=part.mountpoint,
                        label="",
                        filesystem=part.fstype,
                        total_gb=round(usage.total / (1024**3), 1),
                        free_gb=round(usage.free / (1024**3), 1),
                        used_percent=round(float(usage.percent), 1),
                    )
                )
            except Exception:
                continue
    else:
        logical_data = _ps_json(
            "Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | "
            "Select-Object DeviceID, VolumeName, FileSystem, Size, FreeSpace"
        )
        for item in _as_list(logical_data):
            total = int(item.get("Size") or 0)
            free = int(item.get("FreeSpace") or 0)
            used_pct = round(((total - free) / total) * 100, 1) if total > 0 else 0.0
            info.partitions.append(
                PartitionInfo(
                    mountpoint=str(item.get("DeviceID") or "") + "\\",
                    label=str(item.get("VolumeName") or ""),
                    filesystem=str(item.get("FileSystem") or ""),
                    total_gb=round(total / (1024**3), 1),
                    free_gb=round(free / (1024**3), 1),
                    used_percent=used_pct,
                )
            )
        if not info.partitions:
            info.partitions = _win32_logical_partitions()

    return info


def estimate_safe_cleanup_sizes() -> Tuple[float, float]:
    """Calcula el espacio recuperable (MB) en temporales del usuario/Windows y caché de miniaturas."""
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

    temp_bytes = 0
    for directory in temp_dirs:
        try:
            for root, _dirs, files in os.walk(directory):
                for fname in files:
                    fpath = Path(root) / fname
                    try:
                        temp_bytes += fpath.stat().st_size
                    except OSError:
                        continue
        except OSError:
            continue

    thumb_bytes = 0
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        explorer_dir = Path(local_app) / "Microsoft" / "Windows" / "Explorer"
        if explorer_dir.exists():
            for fpath in explorer_dir.glob("thumbcache_*.db"):
                try:
                    thumb_bytes += fpath.stat().st_size
                except OSError:
                    continue

    return round(temp_bytes / (1024 * 1024), 1), round(thumb_bytes / (1024 * 1024), 1)


def detect_windows_info() -> WindowsSystemInfo:
    """Detecta edición real de Windows 10/11, compilación, permisos UAC y temporales."""
    info = WindowsSystemInfo(is_admin=is_admin())

    if winreg is not None:
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
            ) as key:
                def _q(name: str, default: Any = "") -> Any:
                    try:
                        return winreg.QueryValueEx(key, name)[0]
                    except OSError:
                        return default

                product = str(_q("ProductName", "Windows"))
                display_ver = str(_q("DisplayVersion", _q("ReleaseId", "")))
                build_str = str(_q("CurrentBuildNumber", "0"))
                ubr = int(_q("UBR", 0) or 0)
                build_num = int(build_str) if build_str.isdigit() else 0

                if build_num >= 22000 and "Windows 10" in product:
                    product = product.replace("Windows 10", "Windows 11")

                info.edition = product
                info.display_version = display_ver
                info.build_number = build_num
                info.ubr = ubr
        except Exception:
            info.edition = platform.platform()

        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\SystemRestore",
            ) as sr_key:
                rps_enabled = winreg.QueryValueEx(sr_key, "RPSessionInterval")[0]
                info.restore_points_enabled = int(rps_enabled) > 0
        except OSError:
            info.restore_points_enabled = None

    temp_mb, thumb_mb = estimate_safe_cleanup_sizes()
    info.temp_reclaimable_mb = temp_mb
    info.thumbcache_reclaimable_mb = thumb_mb
    return info
