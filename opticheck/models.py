"""Modelos de datos tipados para el diagnóstico, recomendaciones y acciones."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class Priority(str, Enum):
    ALTA = "Alta"
    MEDIA = "Media"
    INFORMATIVA = "Informativa"


class RiskLevel(str, Enum):
    INFORMATIVO = "Informativo (solo lectura)"
    BAJO = "Bajo (reversible)"
    MODERADO = "Moderado (requiere Admin, reversible)"


@dataclass
class CpuInfo:
    name: str = "No detectado"
    physical_cores: int = 0
    logical_threads: int = 0
    max_clock_mhz: int = 0
    architecture: str = ""
    power_plan_guid: str = ""
    power_plan_name: str = "Desconocido"
    available_power_plans: List[Dict[str, str]] = field(default_factory=list)


@dataclass
class RamModuleInfo:
    capacity_gb: float
    speed_mhz: int
    configured_speed_mhz: int
    memory_type: str
    manufacturer: str = ""
    part_number: str = ""
    slot: str = ""


@dataclass
class RamInfo:
    total_gb: float = 0.0
    used_percent: float = 0.0
    module_count: int = 0
    configured_speed_mhz: int = 0
    rated_speed_mhz: int = 0
    memory_type: str = "Desconocido"
    below_expected_xmp: bool = False
    xmp_note: str = ""
    modules: List[RamModuleInfo] = field(default_factory=list)


@dataclass
class StorageDriveInfo:
    model: str
    media_type: str  # NVMe / SSD / HDD / Desconocido
    bus_type: str
    size_gb: float
    health_status: str
    operational_status: str = ""


@dataclass
class PartitionInfo:
    mountpoint: str
    label: str
    filesystem: str
    total_gb: float
    free_gb: float
    used_percent: float


@dataclass
class StorageInfo:
    physical_drives: List[StorageDriveInfo] = field(default_factory=list)
    partitions: List[PartitionInfo] = field(default_factory=list)
    has_nvme_or_ssd: bool = False


@dataclass
class GpuInfo:
    name: str
    vendor: str  # AMD / NVIDIA / Intel / Otro
    driver_version: str
    driver_date: str = ""
    vram_mb: int = 0
    pnp_device_id: str = ""
    is_dedicated: bool = False


@dataclass
class DisplayInfo:
    device_name: str
    friendly_name: str
    is_primary: bool = False
    active_width: int = 0
    active_height: int = 0
    native_width: int = 0
    native_height: int = 0
    refresh_rate_hz: float = 0.0
    max_supported_hz: float = 0.0
    bits_per_pixel: int = 32
    bits_per_color_channel: int = 8
    color_encoding: str = "Desconocido"  # RGB, YCbCr 4:4:4, YCbCr 4:2:2, YCbCr 4:2:0
    hdr_supported: bool = False
    hdr_enabled: bool = False
    dpi_percent: int = 100
    connection_type: str = "Desconocido"


@dataclass
class AmdAdrenalinInfo:
    amd_gpu_detected: bool = False
    adrenalin_installed: bool = False
    adrenalin_running: bool = False
    services_detected: List[str] = field(default_factory=list)
    registry_findings: Dict[str, str] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    manual_checks: List[str] = field(default_factory=list)


@dataclass
class ClearTypeInfo:
    font_smoothing_reg: str = ""
    font_smoothing_live: bool = True
    font_smoothing_type: Optional[int] = None
    font_smoothing_gamma: Optional[int] = None
    font_smoothing_orientation: Optional[int] = None
    visual_fx_setting: Optional[int] = None
    avalon_displays: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    issues: List[str] = field(default_factory=list)


@dataclass
class DpiOverrideInfo:
    app_path: str
    app_name: str
    scope: str  # HKCU / HKLM
    flags: str
    is_problematic: bool
    note: str = ""


@dataclass
class ServiceStatusInfo:
    name: str
    display_name: str
    start_type: str  # Automatic, Manual, Disabled, Unknown
    state: str  # Running, Stopped, Unknown
    expected_start_type: str
    is_altered: bool
    impact_note: str = ""


@dataclass
class FontCacheInfo:
    service_state: str = "Desconocido"
    service_start_type: str = "Desconocido"
    cache_size_mb: float = 0.0
    file_count: int = 0
    has_issue: bool = False
    note: str = ""


@dataclass
class WindowsSystemInfo:
    edition: str = "Windows"
    display_version: str = ""
    build_number: int = 0
    ubr: int = 0
    is_admin: bool = False
    restore_points_enabled: Optional[bool] = None
    temp_reclaimable_mb: float = 0.0
    thumbcache_reclaimable_mb: float = 0.0


@dataclass
class SystemScanReport:
    scanned_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    windows: WindowsSystemInfo = field(default_factory=WindowsSystemInfo)
    cpu: CpuInfo = field(default_factory=CpuInfo)
    ram: RamInfo = field(default_factory=RamInfo)
    storage: StorageInfo = field(default_factory=StorageInfo)
    gpus: List[GpuInfo] = field(default_factory=list)
    displays: List[DisplayInfo] = field(default_factory=list)
    amd_info: AmdAdrenalinInfo = field(default_factory=AmdAdrenalinInfo)
    cleartype: ClearTypeInfo = field(default_factory=ClearTypeInfo)
    dpi_overrides: List[DpiOverrideInfo] = field(default_factory=list)
    discord_paths: List[str] = field(default_factory=list)
    font_cache: FontCacheInfo = field(default_factory=FontCacheInfo)
    services: List[ServiceStatusInfo] = field(default_factory=list)
    capable_hardware_profile: bool = False
    hardware_profile_summary: str = ""


@dataclass
class Recommendation:
    id: str
    title: str
    priority: Priority
    category: str
    risk_level: RiskLevel
    reason: str
    action_id: Optional[str] = None
    action_params: Dict[str, Any] = field(default_factory=dict)
    preview_changes: List[str] = field(default_factory=list)
    manual_steps: List[str] = field(default_factory=list)
    requires_admin: bool = False
    default_selected: bool = False

    @property
    def is_automated(self) -> bool:
        return self.action_id is not None


@dataclass
class BackupRecord:
    id: str
    timestamp: str
    reg_path: str
    manifest_path: str
    description: str
    actions: List[str] = field(default_factory=list)
    restore_point_created: bool = False
    restore_point_note: str = ""


@dataclass
class ActionExecutionResult:
    action_id: str
    title: str
    success: bool
    message: str
    details: List[str] = field(default_factory=list)
    requires_restart_explorer: bool = False
    requires_relog_or_reboot: bool = False

