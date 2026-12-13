"""Orquestador de Fase 3: respaldo obligatorio previo + ejecución granular de recomendaciones."""

from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from opticheck.actions.backup import create_full_backup
from opticheck.actions.executors import (
    execute_clean_temp_and_thumbnails,
    execute_fix_dpi_overrides,
    execute_rebuild_font_cache,
    execute_restore_cleartype,
    execute_restore_essential_services,
    execute_set_power_plan,
)
from opticheck.models import ActionExecutionResult, BackupRecord, Recommendation
from opticheck.utils.logger import AppLogger

ProgressCallback = Optional[Callable[[int, str], None]]

ACTION_DISPATCH = {
    "restore_cleartype": execute_restore_cleartype,
    "rebuild_font_cache": execute_rebuild_font_cache,
    "fix_dpi_overrides": execute_fix_dpi_overrides,
    "clean_temp_and_thumbnails": execute_clean_temp_and_thumbnails,
    "set_power_plan": execute_set_power_plan,
    "restore_essential_services": execute_restore_essential_services,
}


def apply_recommendations(
    recommendations: List[Recommendation],
    progress: ProgressCallback = None,
) -> Tuple[Optional[BackupRecord], List[ActionExecutionResult]]:
    """Crea respaldo obligatorio (.reg + Punto de Restauración) y luego aplica las acciones seleccionadas."""
    log = AppLogger.get()
    actionable = [r for r in recommendations if r.is_automated and r.action_id in ACTION_DISPATCH]
    if not actionable:
        return None, []

    if progress:
        progress(5, "Creando respaldo obligatorio (.reg y Punto de Restauración)...")

    titles = [r.title for r in actionable]
    backup = create_full_backup(
        description=f"Antes de aplicar {len(actionable)} recomendación(es)",
        actions=titles,
        attempt_restore_point=True,
    )

    results: List[ActionExecutionResult] = []
    total = len(actionable)
    for idx, rec in enumerate(actionable, start=1):
        pct = 20 + int((idx / total) * 75)
        if progress:
            progress(pct, f"Aplicando ({idx}/{total}): {rec.title}...")
        log.info(f"Ejecutando acción '{rec.action_id}': {rec.title}")
        fn = ACTION_DISPATCH[rec.action_id]  # type: ignore[index]
        res = fn(rec.action_params)
        results.append(res)

    if progress:
        progress(100, "Aplicación finalizada.")
    return backup, results

