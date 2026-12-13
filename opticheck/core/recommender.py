"""Motor de Recomendaciones Inteligentes (Fase 2) basado en el hardware y estado detectado."""

from __future__ import annotations

from typing import List

from opticheck.models import (
    Priority,
    Recommendation,
    RiskLevel,
    SystemScanReport,
)


def generate_recommendations(report: SystemScanReport) -> List[Recommendation]:
    """Evalúa el SystemScanReport y devuelve un Plan de Acción priorizado y personalizado."""
    recs: List[Recommendation] = []

    # 1. Perfil general de hardware capaz -> advertir contra recortes agresivos
    if report.capable_hardware_profile:
        recs.append(
            Recommendation(
                id="info_capable_hardware",
                title="Priorizar fidelidad visual y estabilidad (hardware capaz detectado)",
                priority=Priority.INFORMATIVA,
                category="Perfil de Hardware",
                risk_level=RiskLevel.INFORMATIVO,
                reason=(
                    f"{report.hardware_profile_summary} "
                    "En este tipo de hardware, deshabilitar efectos visuales, ClearType o servicios del sistema "
                    "no aporta ganancias perceptibles de FPS/fluidez y suele empeorar la legibilidad de textos y funciones útiles."
                ),
                manual_steps=[
                    "Evitar scripts de 'debloat' agresivos que modifiquen VisualFXSetting o deshabiliten FontCache/VSS.",
                    "Mantener ClearType activo y resolución nativa en todos los monitores.",
                ],
                default_selected=False,
            )
        )

    # 2. Nitidez de fuentes: ClearType, Gamma, VisualFXSetting
    if report.cleartype.issues:
        preview = [
            "HKCU\\Control Panel\\Desktop -> FontSmoothing = '2' (activar suavizado)",
            "HKCU\\Control Panel\\Desktop -> FontSmoothingType = 2 (ClearType)",
            "HKCU\\Control Panel\\Desktop -> FontSmoothingGamma = 1200 (contraste equilibrado)",
            "HKCU\\Control Panel\\Desktop -> FontSmoothingOrientation = 1 (subpíxeles RGB estándar)",
            "Aplicar SPI_SETFONTSMOOTHING en la sesión activa de Windows",
        ]
        if report.cleartype.visual_fx_setting == 2:
            preview.append(
                "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\VisualEffects -> "
                "VisualFXSetting = 0 (dejar elegir a Windows para restaurar suavizado)"
            )
        if any(
            (isinstance(v.get("ClearTypeLevel"), int) and v.get("ClearTypeLevel") < 100)
            or (isinstance(v.get("GammaLevel"), int) and v.get("GammaLevel") >= 2200)
            for v in report.cleartype.avalon_displays.values()
        ):
            preview.append("HKCU\\SOFTWARE\\Microsoft\\Avalon.Graphics\\DISPLAY* -> ClearTypeLevel = 100, GammaLevel equilibrado")

        recs.append(
            Recommendation(
                id="fix_cleartype_sharpness",
                title="Restaurar nitidez de fuentes (ClearType y parámetros de suavizado)",
                priority=Priority.ALTA,
                category="Fuentes y Pantalla",
                risk_level=RiskLevel.BAJO,
                reason=(
                    "Se detectaron anomalías en la renderización de tipografías: "
                    + " | ".join(report.cleartype.issues)
                ),
                action_id="restore_cleartype",
                action_params={"fix_visual_fx": report.cleartype.visual_fx_setting == 2},
                preview_changes=preview,
                manual_steps=[
                    "Tras aplicar, puedes abrir el calibrador oficial 'cttune.exe' desde la pestaña Nitidez de Fuentes "
                    "para ajustar ClearType a tu ojo en cada monitor."
                ],
                requires_admin=False,
                default_selected=True,
            )
        )

    # 3. Caché de fuentes o servicio FontCache con problemas
    if report.font_cache.has_issue:
        recs.append(
            Recommendation(
                id="fix_font_cache",
                title="Reparar servicio y reconstruir caché de fuentes de Windows",
                priority=Priority.ALTA,
                category="Fuentes y Pantalla",
                risk_level=RiskLevel.MODERADO,
                reason=report.font_cache.note,
                action_id="rebuild_font_cache",
                preview_changes=[
                    "Configurar servicio FontCache en inicio Automático (sc config FontCache start= auto)",
                    "Detener temporalmente FontCache",
                    "Limpiar archivos de caché en %WINDIR%\\ServiceProfiles\\LocalService\\AppData\\Local\\FontCache",
                    "Reiniciar servicio FontCache para reconstrucción limpia",
                ],
                requires_admin=True,
                default_selected=True,
            )
        )

    # 4. Overrides de compatibilidad DPI problemáticos (ej. Discord u otras apps de escritorio)
    problematic_dpi = [o for o in report.dpi_overrides if o.is_problematic]
    high_dpi_monitors = [d for d in report.displays if d.dpi_percent > 100]

    if problematic_dpi:
        app_list = ", ".join(sorted({o.app_name for o in problematic_dpi}))
        dpi_context = (
            f" además tienes monitores con escalado > 100% ({', '.join(f'{d.friendly_name}: {d.dpi_percent}%' for d in high_dpi_monitors)})."
            if high_dpi_monitors
            else "."
        )
        recs.append(
            Recommendation(
                id="fix_dpi_overrides",
                title=f"Corregir overrides de compatibilidad DPI ({app_list})",
                priority=Priority.ALTA if high_dpi_monitors else Priority.MEDIA,
                category="Fuentes y Pantalla",
                risk_level=RiskLevel.BAJO if all(o.scope == "HKCU" for o in problematic_dpi) else RiskLevel.MODERADO,
                reason=(
                    f"Se detectaron {len(problematic_dpi)} override(s) de DPI que pueden causar texto borroso o "
                    f"mal escalado en aplicaciones como {app_list}{dpi_context}"
                ),
                action_id="fix_dpi_overrides",
                action_params={
                    "targets": [
                        {"scope": o.scope, "app_path": o.app_path, "flags": o.flags}
                        for o in problematic_dpi
                    ]
                },
                preview_changes=[
                    f"Eliminar/limpiar override [{o.scope}] {o.app_name} (actual: '{o.flags}') para restaurar escalado nativo"
                    for o in problematic_dpi
                ],
                requires_admin=any(o.scope == "HKLM" for o in problematic_dpi),
                default_selected=True,
            )
        )
    elif high_dpi_monitors:
        mon_desc = ", ".join(f"{d.friendly_name} ({d.dpi_percent}%)" for d in high_dpi_monitors)
        discord_note = (
            " Discord está instalado y no presenta overrides dañinos registrados."
            if report.discord_paths
            else ""
        )
        recs.append(
            Recommendation(
                id="info_high_dpi_scaling",
                title="Verificar escalado DPI > 100% en aplicaciones de escritorio",
                priority=Priority.INFORMATIVA,
                category="Fuentes y Pantalla",
                risk_level=RiskLevel.INFORMATIVO,
                reason=(
                    f"Tienes escalado de pantalla superior al 100% en {mon_desc}.{discord_note} "
                    "Si alguna aplicación específica se ve borrosa, evita forzar 'Sistema' en Propiedades > Compatibilidad > Cambiar configuración elevada de PPP."
                ),
                manual_steps=[
                    "En Configuración de Windows -> Sistema -> Pantalla -> Escala, verificar que 'Corregir escala para aplicaciones' esté activo.",
                    "En aplicaciones Chromium/Electron (Discord, VS Code, navegadores), preferir el escalado nativo sin overrides de compatibilidad.",
                ],
                default_selected=False,
            )
        )

    # 5. Chequeo de señal de video: resolución no nativa, Hz subóptimos, YCbCr 4:2:2/4:2:0 y AMD Adrenalin
    for disp in report.displays:
        if disp.native_width > 0 and (
            disp.active_width != disp.native_width or disp.active_height != disp.native_height
        ):
            recs.append(
                Recommendation(
                    id=f"display_non_native_{disp.device_name}",
                    title=f"Ajustar resolución nativa en {disp.friendly_name}",
                    priority=Priority.ALTA,
                    category="GPU y Señal de Video",
                    risk_level=RiskLevel.INFORMATIVO,
                    reason=(
                        f"El monitor '{disp.friendly_name}' está funcionando a {disp.active_width}x{disp.active_height}, "
                        f"mientras su panel nativo es {disp.native_width}x{disp.native_height}. "
                        "Usar una resolución no nativa provoca reescalado interpolado y pérdida directa de nitidez en texto."
                    ),
                    manual_steps=[
                        "Abrir Configuración de pantalla de Windows (acceso rápido en pestaña Nitidez de Fuentes).",
                        f"Seleccionar {disp.friendly_name} y establecer 'Resolución de pantalla' en {disp.native_width} x {disp.native_height} (Recomendado).",
                        "Si el texto resulta pequeño a resolución nativa, aumenta el porcentaje de Escala (125%/150%) en lugar de bajar la resolución.",
                    ],
                    default_selected=False,
                )
            )

        if disp.max_supported_hz >= 75 and disp.refresh_rate_hz > 0 and (disp.max_supported_hz - disp.refresh_rate_hz) >= 15:
            recs.append(
                Recommendation(
                    id=f"display_refresh_rate_{disp.device_name}",
                    title=f"Subir frecuencia de actualización en {disp.friendly_name} ({disp.refresh_rate_hz:.0f} Hz -> {disp.max_supported_hz:.0f} Hz)",
                    priority=Priority.MEDIA,
                    category="GPU y Señal de Video",
                    risk_level=RiskLevel.INFORMATIVO,
                    reason=(
                        f"Tu monitor '{disp.friendly_name}' soporta hasta {disp.max_supported_hz:.0f} Hz en la resolución actual, "
                        f"pero Windows está configurado a {disp.refresh_rate_hz:.0f} Hz."
                    ),
                    manual_steps=[
                        "Ir a Configuración de Windows -> Sistema -> Pantalla -> Pantalla avanzada.",
                        f"En 'Elegir una frecuencia de actualización', seleccionar {disp.max_supported_hz:.0f} Hz.",
                    ],
                    default_selected=False,
                )
            )

        if "4:2:2" in disp.color_encoding or "4:2:0" in disp.color_encoding:
            recs.append(
                Recommendation(
                    id=f"display_chroma_{disp.device_name}",
                    title=f"Cambiar formato de píxeles a RGB completo en {disp.friendly_name}",
                    priority=Priority.ALTA,
                    category="GPU y Señal de Video",
                    risk_level=RiskLevel.INFORMATIVO,
                    reason=(
                        f"La señal de video de '{disp.friendly_name}' usa formato '{disp.color_encoding}' (submuestreo de croma) "
                        f"a {disp.bits_per_color_channel} bpc vía {disp.connection_type}. "
                        "El submuestreo 4:2:2/4:2:0 reduce la resolución de color horizontal y hace que el texto fino se vea difuso o con bordes coloreados."
                    ),
                    manual_steps=(
                        report.amd_info.manual_checks
                        if report.amd_info.amd_gpu_detected
                        else [
                            "Abrir el panel de control de tu GPU (AMD Adrenalin / NVIDIA / Intel) -> Pantalla -> Formato de color/píxeles.",
                            "Seleccionar 'RGB' (4:4:4) con rango dinámico Completo (0–255).",
                            "Si usas HDMI/DP en alta frecuencia + 10 bits, prueba bajar a 8 bits RGB 4:4:4 o usar un cable DisplayPort 1.4 / HDMI 2.1 certificado.",
                        ]
                    ),
                    default_selected=False,
                )
            )

    if report.amd_info.amd_gpu_detected:
        amd_gpu_names = ", ".join(g.name for g in report.gpus if g.vendor == "AMD")
        recs.append(
            Recommendation(
                id="info_amd_adrenalin_guide",
                title=f"Revisar nitidez, escalado y formato RGB en AMD Adrenalin ({amd_gpu_names})",
                priority=Priority.MEDIA if report.amd_info.warnings else Priority.INFORMATIVA,
                category="GPU y Señal de Video",
                risk_level=RiskLevel.INFORMATIVO,
                reason=(
                    "Se detectó GPU AMD Radeon. Varios ajustes que afectan directamente la nitidez del texto "
                    "(Formato de píxeles RGB 4:4:4 vs YCbCr, Radeon Super Resolution, Nitidez de imagen / RIS y Escalado de GPU) "
                    "residen en la interfaz cerrada de AMD Software: Adrenalin Edition y no deben modificarse a ciegas por registro."
                ),
                manual_steps=report.amd_info.manual_checks,
                default_selected=False,
            )
        )

    # 6. Memoria RAM por debajo de XMP / EXPO
    if report.ram.below_expected_xmp:
        recs.append(
            Recommendation(
                id="info_ram_xmp",
                title=f"Verificar perfil XMP / EXPO de la RAM ({report.ram.configured_speed_mhz} MHz detectados)",
                priority=Priority.MEDIA,
                category="Rendimiento y Hardware",
                risk_level=RiskLevel.INFORMATIVO,
                reason=report.ram.xmp_note,
                manual_steps=[
                    "Reiniciar el equipo y entrar a la BIOS/UEFI (habitualmente tecla Supr / Del o F2).",
                    "Activar el perfil XMP (Intel) o DOCP / EXPO (AMD) en la sección de memoria.",
                    "Guardar cambios y verificar en OptiCheck o el Administrador de tareas que la velocidad subió al valor nominal.",
                ],
                default_selected=False,
            )
        )

    # 7. Plan de energía desajustado o plan personalizado de terceros en CPU moderna
    plan_lower = report.cpu.power_plan_name.lower()
    balanced_guid = "381b4222-f694-41f0-9685-ff5bb260df2e"
    is_power_saver = any(k in plan_lower for k in ("economizador", "power saver", "ahorro"))
    is_standard_balanced = report.cpu.power_plan_guid.lower() == balanced_guid or "equilibrado" in plan_lower or "balanced" in plan_lower
    is_third_party_plan = any(k in plan_lower for k in ("quickcpu", "bitsum", "ultimate", "máximo", "custom", "atlas", "revi"))

    if is_power_saver and report.capable_hardware_profile:
        recs.append(
            Recommendation(
                id="fix_power_plan",
                title="Cambiar Plan de Energía de Economizador a Equilibrado",
                priority=Priority.MEDIA,
                category="Rendimiento y Energía",
                risk_level=RiskLevel.BAJO,
                reason=(
                    f"El plan de energía activo es '{report.cpu.power_plan_name}', lo cual limita frecuencias boost "
                    f"de tu procesador ({report.cpu.name}). El plan 'Equilibrado' de Windows 10/11 ofrece el mejor balance entre respuesta y eficiencia."
                ),
                action_id="set_power_plan",
                action_params={"guid": balanced_guid, "name": "Equilibrado"},
                preview_changes=[f"Ejecutar: powercfg /setactive {balanced_guid} (Equilibrado)"],
                requires_admin=False,
                default_selected=True,
            )
        )
    elif is_third_party_plan and not is_standard_balanced and report.capable_hardware_profile:
        recs.append(
            Recommendation(
                id="fix_power_plan_third_party",
                title=f"Restaurar Plan de Energía oficial 'Equilibrado' (actual: {report.cpu.power_plan_name})",
                priority=Priority.MEDIA,
                category="Rendimiento y Energía",
                risk_level=RiskLevel.BAJO,
                reason=(
                    f"Actualmente está activo el plan personalizado '{report.cpu.power_plan_name}'. "
                    f"En procesadores modernos como {report.cpu.name}, los planes que bloquean los núcleos al 100% pueden "
                    "aumentar temperatura en reposo e interferir con la gestión oficial de boost (CPPC2). "
                    "Puedes marcar esta casilla si deseas volver al plan 'Equilibrado' de Windows (reversible)."
                ),
                action_id="set_power_plan",
                action_params={"guid": balanced_guid, "name": "Equilibrado"},
                preview_changes=[f"Ejecutar: powercfg /setactive {balanced_guid} (Equilibrado)"],
                requires_admin=False,
                default_selected=False,
            )
        )

    # 8. Almacenamiento: poco espacio libre o temporales acumulados
    low_space_parts = [
        p for p in report.storage.partitions if p.total_gb > 0 and (p.free_gb < 25.0 or (100.0 - p.used_percent) < 12.0)
    ]
    total_reclaimable = round(report.windows.temp_reclaimable_mb + report.windows.thumbcache_reclaimable_mb, 1)

    if low_space_parts:
        parts_txt = ", ".join(f"{p.mountpoint} ({p.free_gb:.1f} GB libres / {p.total_gb:.0f} GB)" for p in low_space_parts)
        recs.append(
            Recommendation(
                id="warn_low_disk_space",
                title="Poco espacio libre en unidad de almacenamiento",
                priority=Priority.ALTA,
                category="Mantención y Salud",
                risk_level=RiskLevel.BAJO,
                reason=(
                    f"Se detectó espacio libre reducido en {parts_txt}. "
                    "Los SSD/NVMe pierden rendimiento de escritura y Windows Update puede fallar cuando queda menos de 12–15% libre."
                ),
                action_id="clean_temp_and_thumbnails" if total_reclaimable >= 100 else None,
                preview_changes=(
                    [
                        f"Limpiar temporales seguros (~{report.windows.temp_reclaimable_mb:.1f} MB) en %TEMP% y C:\\Windows\\Temp",
                        f"Limpiar caché de miniaturas (~{report.windows.thumbcache_reclaimable_mb:.1f} MB)",
                    ]
                    if total_reclaimable >= 100
                    else []
                ),
                manual_steps=[
                    "Revisar archivos grandes en Descargas, Papelera y juegos/programas no utilizados desde Configuración -> Sistema -> Almacenamiento."
                ],
                default_selected=total_reclaimable >= 100,
            )
        )
    elif total_reclaimable >= 400.0:
        recs.append(
            Recommendation(
                id="clean_accumulated_temp",
                title=f"Limpiar archivos temporales y caché de miniaturas ({total_reclaimable:.0f} MB recuperables)",
                priority=Priority.MEDIA,
                category="Mantención y Salud",
                risk_level=RiskLevel.BAJO,
                reason=(
                    f"Se acumularon ~{report.windows.temp_reclaimable_mb:.1f} MB en carpetas temporales y "
                    f"~{report.windows.thumbcache_reclaimable_mb:.1f} MB en caché de miniaturas de Windows Explorer."
                ),
                action_id="clean_temp_and_thumbnails",
                preview_changes=[
                    "Eliminar solo archivos temporales no bloqueados en %TEMP% y C:\\Windows\\Temp",
                    "Eliminar cachés thumbcache_*.db no bloqueadas (Windows las regenera automáticamente)",
                ],
                default_selected=True,
            )
        )

    # 9. Salud física de discos
    unhealthy_drives = [d for d in report.storage.physical_drives if d.health_status not in ("Saludable", "Desconocido")]
    for drv in unhealthy_drives:
        recs.append(
            Recommendation(
                id=f"warn_disk_health_{drv.model}",
                title=f"Alerta de salud SMART/Storage en {drv.model}",
                priority=Priority.ALTA,
                category="Mantención y Salud",
                risk_level=RiskLevel.INFORMATIVO,
                reason=f"Windows reporta estado '{drv.health_status}' ({drv.operational_status}) para la unidad {drv.model} ({drv.media_type}).",
                manual_steps=[
                    "Realizar una copia de seguridad inmediata de tus archivos importantes.",
                    "Inspeccionar atributos SMART con la herramienta oficial del fabricante del SSD/HDD.",
                ],
                default_selected=False,
            )
        )

    # 10. Servicios esenciales deshabilitados por optimizaciones agresivas previas
    # Evitar duplicar FontCache si ya fue cubierto por fix_font_cache
    altered_services = [
        s for s in report.services if s.is_altered and not (report.font_cache.has_issue and s.name.lower() == "fontcache")
    ]
    if altered_services:
        svc_names = ", ".join(s.name for s in altered_services)
        recs.append(
            Recommendation(
                id="restore_essential_services",
                title=f"Restaurar servicios esenciales deshabilitados ({svc_names})",
                priority=Priority.ALTA if any(s.name in ("FontCache", "VSS", "EventLog") for s in altered_services) else Priority.MEDIA,
                category="Servicios y Sistema",
                risk_level=RiskLevel.MODERADO,
                reason=(
                    "Se detectaron servicios clave de Windows en modo Deshabilitado (frecuente tras optimizadores agresivos): "
                    + "; ".join(f"{s.name}: {s.impact_note}" for s in altered_services)
                ),
                action_id="restore_essential_services",
                action_params={
                    "services": [
                        {"name": s.name, "expected_start_type": s.expected_start_type}
                        for s in altered_services
                    ]
                },
                preview_changes=[
                    f"Restaurar servicio '{s.name}' a inicio {s.expected_start_type} (actual: {s.start_type})"
                    for s in altered_services
                ],
                requires_admin=True,
                default_selected=True,
            )
        )

    # Si no hubo ninguna recomendación accionable ni advertencia grave, mostrar resumen positivo
    if not any(r.priority in (Priority.ALTA, Priority.MEDIA) for r in recs):
        recs.append(
            Recommendation(
                id="info_system_healthy",
                title="Sistema bien configurado: sin anomalías críticas detectadas",
                priority=Priority.INFORMATIVA,
                category="Estado General",
                risk_level=RiskLevel.INFORMATIVO,
                reason=(
                    "ClearType, resolución nativa, servicios esenciales y espacio en disco se encuentran en estado saludable. "
                    "Puedes usar las pestañas de Nitidez de Fuentes o Mantención y Salud cuando necesites tareas puntuales."
                ),
                default_selected=False,
            )
        )

    # Ordenar por prioridad: Alta -> Media -> Informativa
    order = {Priority.ALTA: 0, Priority.MEDIA: 1, Priority.INFORMATIVA: 2}
    recs.sort(key=lambda r: order[r.priority])
    return recs
