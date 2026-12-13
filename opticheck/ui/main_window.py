"""Ventana principal de OptiCheck: cabecera UAC, barra de progreso y 4 pestañas."""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from opticheck import __app_name__, __version__
from opticheck.actions.backup import create_full_backup, list_backups, restore_backup
from opticheck.actions.executors import (
    execute_clean_temp_and_thumbnails,
    execute_fix_dpi_overrides,
    execute_rebuild_font_cache,
    execute_restart_explorer,
    execute_restore_cleartype,
    execute_set_power_plan,
    run_dism_restore_health,
    run_sfc_scannow,
)
from opticheck.core.system_info import estimate_safe_cleanup_sizes
from opticheck.models import ActionExecutionResult, BackupRecord, Recommendation, SystemScanReport
from opticheck.ui.styles import APP_STYLESHEET, status_pill_style
from opticheck.ui.tabs.diagnostics_tab import DiagnosticsTab
from opticheck.ui.tabs.fonts_display_tab import FontsDisplayTab
from opticheck.ui.tabs.history_tab import HistoryTab
from opticheck.ui.tabs.maintenance_tab import MaintenanceTab
from opticheck.ui.workers import (
    ApplyRecommendationsWorker,
    ScanWorker,
    SingleTaskWorker,
    StreamCommandWorker,
)
from opticheck.utils.admin import is_admin, relaunch_as_admin
from opticheck.utils.logger import AppLogger


class MainWindow(QMainWindow):
    _log_signal = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{__app_name__} v{__version__} — Diagnóstico y Optimización Segura de Windows")
        self.resize(1180, 780)
        self.setStyleSheet(APP_STYLESHEET)

        self._report: Optional[SystemScanReport] = None
        self._scan_worker: Optional[ScanWorker] = None
        self._apply_worker: Optional[ApplyRecommendationsWorker] = None
        self._single_worker: Optional[SingleTaskWorker] = None
        self._stream_worker: Optional[StreamCommandWorker] = None

        self._build_ui()
        self._connect_signals()

        # Suscribir la UI al logger central de forma segura entre hilos (vía Signal)
        self._log_signal.connect(self.history_tab.append_log)
        AppLogger.get().subscribe(self._on_log_message)

        self.refresh_backups()
        # Fase 1 automática al iniciar la aplicación
        QTimer.singleShot(150, self.start_scan)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Barra superior
        header = QFrame()
        header.setObjectName("HeaderBar")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(18, 12, 18, 12)
        h_layout.setSpacing(12)

        brand_box = QVBoxLayout()
        brand_box.setSpacing(2)
        title = QLabel(f"{__app_name__}")
        title.setObjectName("AppTitle")
        subtitle = QLabel("Diagnóstico inteligente de hardware, nitidez de fuentes y mantención reversible para Windows 10/11")
        subtitle.setObjectName("AppSubtitle")
        brand_box.addWidget(title)
        brand_box.addWidget(subtitle)
        h_layout.addLayout(brand_box, stretch=1)

        admin_ok = is_admin()
        self.uac_pill = QLabel("Administrador (UAC)" if admin_ok else "Modo estándar (sin UAC)")
        self.uac_pill.setStyleSheet(status_pill_style(admin_ok))
        h_layout.addWidget(self.uac_pill)

        if not admin_ok:
            self.btn_elevate = QPushButton("Reiniciar como Administrador")
            self.btn_elevate.setObjectName("WarningButton")
            self.btn_elevate.clicked.connect(self._on_relaunch_admin)
            h_layout.addWidget(self.btn_elevate)

        self.btn_scan = QPushButton("Analizar mi PC")
        self.btn_scan.setObjectName("PrimaryButton")
        self.btn_scan.clicked.connect(self.start_scan)
        h_layout.addWidget(self.btn_scan)

        main_layout.addWidget(header)

        # Contenido principal con las 4 pestañas obligatorias
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(14, 12, 14, 10)
        body_layout.setSpacing(8)

        self.tabs = QTabWidget()
        self.diagnostics_tab = DiagnosticsTab()
        self.fonts_tab = FontsDisplayTab()
        self.maintenance_tab = MaintenanceTab()
        self.history_tab = HistoryTab()

        self.tabs.addTab(self.diagnostics_tab, "1. Diagnóstico y Recomendaciones")
        self.tabs.addTab(self.fonts_tab, "2. Nitidez de Fuentes y Pantalla")
        self.tabs.addTab(self.maintenance_tab, "3. Mantención y Salud")
        self.tabs.addTab(self.history_tab, "4. Historial y Respaldos")
        body_layout.addWidget(self.tabs, stretch=1)

        # Barra de estado y progreso inferior
        status_row = QHBoxLayout()
        self.status_label = QLabel("Listo.")
        self.status_label.setObjectName("MutedText")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedWidth(260)
        status_row.addWidget(self.status_label, stretch=1)
        status_row.addWidget(self.progress_bar)
        body_layout.addLayout(status_row)

        main_layout.addWidget(body, stretch=1)

    def _connect_signals(self) -> None:
        self.diagnostics_tab.apply_requested.connect(self._start_apply_recommendations)

        self.fonts_tab.restore_cleartype_requested.connect(self._on_quick_restore_cleartype)
        self.fonts_tab.rebuild_font_cache_requested.connect(self._on_quick_rebuild_font_cache)
        self.fonts_tab.fix_dpi_overrides_requested.connect(self._on_quick_fix_dpi)

        self.maintenance_tab.recalc_temp_requested.connect(self._on_recalc_temp)
        self.maintenance_tab.clean_temp_requested.connect(self._on_clean_temp)
        self.maintenance_tab.run_dism_requested.connect(lambda: self._start_stream_cmd("dism"))
        self.maintenance_tab.run_sfc_requested.connect(lambda: self._start_stream_cmd("sfc"))
        self.maintenance_tab.cancel_stream_requested.connect(self._cancel_stream_cmd)
        self.maintenance_tab.set_power_plan_requested.connect(self._on_set_power_plan)
        self.maintenance_tab.restart_explorer_requested.connect(self._on_restart_explorer)

        self.history_tab.revert_requested.connect(self._on_revert_backup)
        self.history_tab.manual_backup_requested.connect(self._on_manual_backup)
        self.history_tab.refresh_requested.connect(self.refresh_backups)

    def _on_log_message(self, msg: str) -> None:
        self._log_signal.emit(msg)

    def _set_global_busy(self, busy: bool, status_text: str = "") -> None:
        self.btn_scan.setEnabled(not busy)
        self.diagnostics_tab.set_busy(busy)
        self.fonts_tab.set_busy(busy)
        self.maintenance_tab.set_busy(busy)
        self.history_tab.set_busy(busy)
        if status_text:
            self.status_label.setText(status_text)

    def _on_relaunch_admin(self) -> None:
        ok, msg = relaunch_as_admin()
        if ok:
            QApplication.quit()
        else:
            QMessageBox.warning(self, "Elevación UAC", msg)

    # ------------------------------------------------------------------
    # Fase 1 y 2: Escaneo asíncrono
    # ------------------------------------------------------------------
    def start_scan(self) -> None:
        if self._scan_worker and self._scan_worker.isRunning():
            return
        self._set_global_busy(True, "Analizando hardware, pantallas, GPU y configuración del sistema...")
        self.progress_bar.setValue(5)

        self._scan_worker = ScanWorker()
        self._scan_worker.progress.connect(self._on_progress)
        self._scan_worker.finished_scan.connect(self._on_scan_finished)
        self._scan_worker.error.connect(self._on_worker_error)
        self._scan_worker.start()

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress_bar.setValue(pct)
        self.status_label.setText(msg)

    def _on_scan_finished(self, report: SystemScanReport, recommendations: List[Recommendation]) -> None:
        self._report = report
        self.diagnostics_tab.update_data(report, recommendations)
        self.fonts_tab.update_data(report)
        self.maintenance_tab.update_data(report)
        self._set_global_busy(False, f"Último análisis completado: {report.scanned_at}")
        self.progress_bar.setValue(100)

    def _on_worker_error(self, err: str) -> None:
        AppLogger.get().error(f"Error en tarea asíncrona: {err}")
        self._set_global_busy(False, "Ocurrió un error. Revisa la pestaña Historial y Respaldos.")
        QMessageBox.critical(self, "Error", f"Ocurrió un error durante la operación:\n{err}")

    # ------------------------------------------------------------------
    # Fase 3: Aplicación granular con respaldo obligatorio
    # ------------------------------------------------------------------
    def _start_apply_recommendations(self, selected: List[Recommendation]) -> None:
        if any(r.requires_admin for r in selected) and not is_admin():
            ans = QMessageBox.question(
                self,
                "Se requieren permisos de Administrador",
                "Una o más recomendaciones seleccionadas requieren privilegios de Administrador (UAC).\n"
                "¿Deseas reiniciar OptiCheck como Administrador ahora?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                self._on_relaunch_admin()
            return

        self._set_global_busy(True, "Creando respaldo obligatorio y aplicando cambios...")
        self.progress_bar.setValue(0)
        self._apply_worker = ApplyRecommendationsWorker(selected)
        self._apply_worker.progress.connect(self._on_progress)
        self._apply_worker.finished_apply.connect(self._on_apply_finished)
        self._apply_worker.error.connect(self._on_worker_error)
        self._apply_worker.start()

    def _on_apply_finished(self, backup: Optional[BackupRecord], results: List[ActionExecutionResult]) -> None:
        self.refresh_backups()
        self._set_global_busy(False, "Cambios aplicados.")

        lines: List[str] = []
        if backup:
            lines.append(f"Respaldo creado: {backup.id}.reg")
            lines.append(f"Punto de Restauración: {backup.restore_point_note}\n")

        for r in results:
            icon = "✓" if r.success else "✗"
            lines.append(f"{icon} {r.title}: {r.message}")

        QMessageBox.information(self, "Resultado de la aplicación", "\n".join(lines))
        self.start_scan()

    # ------------------------------------------------------------------
    # Acciones rápidas desde Pestañas 2, 3 y 4 (todas asíncronas)
    # ------------------------------------------------------------------
    def _run_single_task(self, status_msg: str, fn, on_done) -> None:
        if self._single_worker and self._single_worker.isRunning():
            return
        self._set_global_busy(True, status_msg)
        self.progress_bar.setRange(0, 0)  # Indeterminado
        self._single_worker = SingleTaskWorker(fn)
        self._single_worker.finished_task.connect(lambda res: self._handle_single_done(res, on_done))
        self._single_worker.error.connect(self._on_single_error)
        self._single_worker.start()

    def _handle_single_done(self, res, callback) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._set_global_busy(False, "Operación finalizada.")
        callback(res)

    def _on_single_error(self, err: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._on_worker_error(err)

    def _on_quick_restore_cleartype(self) -> None:
        def _task():
            create_full_backup("Antes de restaurar ClearType", ["Restaurar ClearType"], attempt_restore_point=True)
            return execute_restore_cleartype({"fix_visual_fx": True})

        self._run_single_task("Creando respaldo y restaurando ClearType...", _task, self._after_action_result)

    def _on_quick_rebuild_font_cache(self) -> None:
        if not is_admin():
            QMessageBox.warning(self, "Permisos requeridos", "Reconstruir la caché de fuentes requiere ejecutar OptiCheck como Administrador.")
            return

        def _task():
            create_full_backup("Antes de limpiar caché de fuentes", ["Reconstruir caché de fuentes"], attempt_restore_point=True)
            return execute_rebuild_font_cache()

        self._run_single_task("Reconstruyendo caché de fuentes...", _task, self._after_action_result)

    def _on_quick_fix_dpi(self, targets: list) -> None:
        if any(t.get("scope") == "HKLM" for t in targets) and not is_admin():
            QMessageBox.warning(self, "Permisos requeridos", "Algunos overrides están en HKLM y requieren permisos de Administrador.")
            return

        def _task():
            create_full_backup("Antes de corregir overrides DPI", ["Corregir overrides DPI"], attempt_restore_point=True)
            return execute_fix_dpi_overrides({"targets": targets})

        self._run_single_task("Respaldando y limpiando overrides DPI...", _task, self._after_action_result)

    def _on_recalc_temp(self) -> None:
        self._run_single_task(
            "Calculando tamaño de temporales y miniaturas...",
            estimate_safe_cleanup_sizes,
            lambda sizes: self.maintenance_tab.update_temp_sizes(sizes[0], sizes[1]),
        )

    def _on_clean_temp(self) -> None:
        self._run_single_task(
            "Limpiando archivos temporales y miniaturas...",
            execute_clean_temp_and_thumbnails,
            self._after_action_result,
        )

    def _on_set_power_plan(self, guid: str, name: str) -> None:
        def _task():
            create_full_backup(f"Antes de cambiar Plan de Energía a {name}", [f"Plan de Energía: {name}"], attempt_restore_point=False)
            return execute_set_power_plan({"guid": guid, "name": name})

        self._run_single_task(f"Activando plan de energía '{name}'...", _task, self._after_action_result)

    def _on_restart_explorer(self) -> None:
        self._run_single_task("Reiniciando explorer.exe...", execute_restart_explorer, self._after_action_result)

    def _after_action_result(self, res: ActionExecutionResult) -> None:
        self.refresh_backups()
        detail_txt = "\n".join(f"• {d}" for d in res.details)
        full_msg = f"{res.message}\n\n{detail_txt}".strip()
        if res.success:
            QMessageBox.information(self, res.title, full_msg)
        else:
            QMessageBox.warning(self, res.title, full_msg)
        self.start_scan()

    # ------------------------------------------------------------------
    # DISM / SFC con streaming en tiempo real
    # ------------------------------------------------------------------
    def _start_stream_cmd(self, kind: str) -> None:
        if self._stream_worker and self._stream_worker.isRunning():
            return
        if not is_admin():
            QMessageBox.warning(
                self,
                "Se requieren permisos de Administrador",
                "DISM y SFC requieren permisos de Administrador. Pulsa 'Reiniciar como Administrador' en la barra superior.",
            )
            return

        runner = run_dism_restore_health if kind == "dism" else run_sfc_scannow
        self.maintenance_tab.set_stream_running(True)
        self.status_label.setText(f"Ejecutando {kind.upper()} en segundo plano...")
        self.progress_bar.setRange(0, 0)

        self._stream_worker = StreamCommandWorker(runner)
        self._stream_worker.line_received.connect(self.maintenance_tab.append_console)
        self._stream_worker.finished_command.connect(self._on_stream_finished)
        self._stream_worker.error.connect(self._on_stream_error)
        self._stream_worker.start()

    def _cancel_stream_cmd(self) -> None:
        if self._stream_worker and self._stream_worker.isRunning():
            self._stream_worker.cancel()

    def _on_stream_finished(self, res: ActionExecutionResult) -> None:
        self.maintenance_tab.set_stream_running(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.status_label.setText(res.message)
        self.maintenance_tab.append_console(f"\n--- {res.message} ---\n")

    def _on_stream_error(self, err: str) -> None:
        self.maintenance_tab.set_stream_running(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._on_worker_error(err)

    # ------------------------------------------------------------------
    # Pestaña 4: Respaldos y Reversión
    # ------------------------------------------------------------------
    def refresh_backups(self) -> None:
        self.history_tab.update_backups(list_backups())

    def _on_manual_backup(self) -> None:
        self._run_single_task(
            "Creando respaldo manual (.reg y Punto de Restauración)...",
            lambda: create_full_backup("Respaldo manual solicitado por el usuario", ["Respaldo manual"], attempt_restore_point=True),
            lambda rec: (
                self.refresh_backups(),
                QMessageBox.information(
                    self,
                    "Respaldo creado",
                    f"Respaldo guardado en:\n{rec.reg_path}\n\nPunto de Restauración: {rec.restore_point_note}",
                ),
            ),
        )

    def _on_revert_backup(self, record: BackupRecord) -> None:
        def _after_revert(outcome):
            ok, msg, details = outcome
            body = msg + ("\n\n" + "\n".join(f"• {d}" for d in details) if details else "")
            if ok:
                QMessageBox.information(self, "Reversión completada", body)
                self.start_scan()
            else:
                QMessageBox.warning(self, "Error al revertir", body)

        self._run_single_task(f"Revirtiendo respaldo {record.id}...", lambda: restore_backup(record), _after_revert)

