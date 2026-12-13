"""Orquestador de Fase 1: escaneo completo de hardware, pantallas, GPU/AMD, fuentes y sistema."""

from __future__ import annotations

from typing import Callable, Optional

from opticheck.core.display_gpu import detect_amd_adrenalin, detect_displays, detect_gpus
from opticheck.core.fonts_and_services import (
    detect_cleartype_and_visual_fx,
    detect_discord_installations,
    detect_dpi_overrides,
    detect_essential_services,
    detect_font_cache,
)
from opticheck.core.system_info import (
    detect_cpu,
    detect_ram,
    detect_storage,
    detect_windows_info,
)
from opticheck.models import SystemScanReport
from opticheck.utils.logger import AppLogger

ProgressCallback = Optional[Callable[[int, str], None]]


def _evaluate_hardware_capability(report: SystemScanReport) -> None:
    """Evalúa si el PC posee hardware capaz donde recortes agresivos perjudican más de lo que ayudan."""
    score = 0
    highlights = []

    if report.cpu.physical_cores >= 6 or report.cpu.logical_threads >= 12:
        score += 1
        highlights.append(f"CPU multinúcleo ({report.cpu.physical_cores}C/{report.cpu.logical_threads}H)")
    if report.ram.total_gb >= 15.0:
        score += 1
        highlights.append(f"{report.ram.total_gb:.0f} GB RAM")
    if any(g.is_dedicated for g in report.gpus):
        score += 1
        ded = next(g.name for g in report.gpus if g.is_dedicated)
        highlights.append(f"GPU dedicada ({ded})")
    if report.storage.has_nvme_or_ssd:
        score += 1
        highlights.append("Almacenamiento SSD/NVMe")

    report.capable_hardware_profile = score >= 3
    if report.capable_hardware_profile:
        report.hardware_profile_summary = (
            "Equipo de alto desempeño detectado (" + ", ".join(highlights) + "). "
            "Se prioriza estabilidad, nitidez de fuentes y funciones completas de Windows sobre recortes agresivos."
        )
    else:
        report.hardware_profile_summary = (
            "Equipo estándar/modesto detectado (" + (", ".join(highlights) if highlights else "recursos moderados") + "). "
            "Se recomiendan optimizaciones seguras y reversibles manteniendo la nitidez visual."
        )


def run_full_scan(progress: ProgressCallback = None) -> SystemScanReport:
    """Ejecuta toda la Fase 1 de forma secuencial reportando avance."""
    log = AppLogger.get()
    log.info("Iniciando escaneo completo del sistema (Fase 1)...")
    report = SystemScanReport()

    def _emit(pct: int, msg: str) -> None:
        if progress:
            progress(pct, msg)

    _emit(10, "Detectando edición de Windows y espacio temporal...")
    report.windows = detect_windows_info()

    _emit(25, "Detectando CPU y plan de energía activo...")
    report.cpu = detect_cpu()

    _emit(40, "Detectando memoria RAM y configuración de frecuencia...")
    report.ram = detect_ram()

    _emit(55, "Detectando unidades NVMe/SSD/HDD y espacio libre...")
    report.storage = detect_storage()

    _emit(70, "Detectando GPU, monitores, Hz, HDR, DPI y señal de video...")
    report.gpus = detect_gpus()
    report.displays = detect_displays()
    report.amd_info = detect_amd_adrenalin(report.gpus, report.displays)

    _emit(85, "Analizando ClearType, efectos visuales, overrides DPI y servicios...")
    report.cleartype = detect_cleartype_and_visual_fx()
    report.dpi_overrides = detect_dpi_overrides()
    report.discord_paths = detect_discord_installations()
    report.font_cache = detect_font_cache()
    report.services = detect_essential_services()

    _evaluate_hardware_capability(report)

    _emit(100, "Escaneo completado.")
    log.info(
        f"Escaneo finalizado: CPU='{report.cpu.name}', RAM={report.ram.total_gb} GB, "
        f"GPUs={len(report.gpus)}, Monitores={len(report.displays)}, "
        f"Problemas ClearType={len(report.cleartype.issues)}, Overrides DPI={len(report.dpi_overrides)}."
    )
    return report

