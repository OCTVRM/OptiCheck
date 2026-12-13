"""Pestaña 3: Mantención segura, DISM/SFC con salida en vivo, Plan de Energía y explorer.exe."""

from __future__ import annotations

from typing import Dict, List

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from opticheck.models import SystemScanReport


class MaintenanceTab(QWidget):
    recalc_temp_requested = Signal()
    clean_temp_requested = Signal()
    run_dism_requested = Signal()
    run_sfc_requested = Signal()
    cancel_stream_requested = Signal()
    set_power_plan_requested = Signal(str, str)  # guid, name
    restart_explorer_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._plans: List[Dict[str, str]] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        # Fila superior: Temporales + Plan de energía / Explorer
        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        # Tarjeta 1: Limpieza segura
        clean_card = QFrame()
        clean_card.setObjectName("Card")
        clean_layout = QVBoxLayout(clean_card)
        clean_layout.setContentsMargins(14, 12, 14, 12)
        clean_layout.setSpacing(8)

        lbl_clean = QLabel("Limpieza Segura de Temporales y Caché de Miniaturas")
        lbl_clean.setObjectName("SectionTitle")
        clean_layout.addWidget(lbl_clean)

        self.temp_summary_lbl = QLabel("Calculando espacio recuperable...")
        self.temp_summary_lbl.setWordWrap(True)
        self.temp_summary_lbl.setStyleSheet("color: #cbd5e1;")
        clean_layout.addWidget(self.temp_summary_lbl)

        clean_note = QLabel(
            "Solo elimina archivos temporales no bloqueados (%TEMP%, C:\\Windows\\Temp) y thumbcache_*.db. "
            "Nunca toca documentos personales, descargas ni contraseñas."
        )
        clean_note.setWordWrap(True)
        clean_note.setObjectName("MutedText")
        clean_layout.addWidget(clean_note)

        clean_btns = QHBoxLayout()
        self.btn_recalc = QPushButton("Recalcular espacio")
        self.btn_recalc.clicked.connect(self.recalc_temp_requested.emit)
        self.btn_clean = QPushButton("Limpiar ahora")
        self.btn_clean.setObjectName("SuccessButton")
        self.btn_clean.clicked.connect(self.clean_temp_requested.emit)
        clean_btns.addWidget(self.btn_recalc)
        clean_btns.addWidget(self.btn_clean)
        clean_btns.addStretch()
        clean_layout.addLayout(clean_btns)
        top_row.addWidget(clean_card, stretch=1)

        # Tarjeta 2: Plan de Energía y Reinicio de explorer.exe
        pwr_card = QFrame()
        pwr_card.setObjectName("Card")
        pwr_layout = QVBoxLayout(pwr_card)
        pwr_layout.setContentsMargins(14, 12, 14, 12)
        pwr_layout.setSpacing(8)

        lbl_pwr = QLabel("Plan de Energía y Reinicio Seguro de explorer.exe")
        lbl_pwr.setObjectName("SectionTitle")
        pwr_layout.addWidget(lbl_pwr)

        self.active_plan_lbl = QLabel("Plan activo: Detectando...")
        self.active_plan_lbl.setStyleSheet("color: #cbd5e1;")
        pwr_layout.addWidget(self.active_plan_lbl)

        pwr_row = QHBoxLayout()
        self.plan_combo = QComboBox()
        self.btn_apply_plan = QPushButton("Activar Plan (con respaldo)")
        self.btn_apply_plan.setObjectName("PrimaryButton")
        self.btn_apply_plan.clicked.connect(self._on_apply_plan)
        pwr_row.addWidget(self.plan_combo, stretch=1)
        pwr_row.addWidget(self.btn_apply_plan)
        pwr_layout.addLayout(pwr_row)

        exp_row = QHBoxLayout()
        self.btn_restart_explorer = QPushButton("Reiniciar explorer.exe de forma segura")
        self.btn_restart_explorer.clicked.connect(self.restart_explorer_requested.emit)
        exp_hint = QLabel("Refresca fuentes, DPI y barra de tareas sin reiniciar el PC.")
        exp_hint.setObjectName("MutedText")
        exp_hint.setWordWrap(True)
        exp_row.addWidget(self.btn_restart_explorer)
        exp_row.addWidget(exp_hint, stretch=1)
        pwr_layout.addLayout(exp_row)
        top_row.addWidget(pwr_card, stretch=1)

        layout.addLayout(top_row)

        # Tarjeta 3: Integridad del sistema (DISM y SFC con salida en vivo)
        health_card = QFrame()
        health_card.setObjectName("Card")
        health_layout = QVBoxLayout(health_card)
        health_layout.setContentsMargins(14, 12, 14, 12)
        health_layout.setSpacing(8)

        lbl_health = QLabel("Integridad y Reparación del Sistema Windows (DISM / SFC)")
        lbl_health.setObjectName("SectionTitle")
        health_layout.addWidget(lbl_health)

        health_desc = QLabel(
            "Herramientas oficiales de Microsoft para reparar la imagen del sistema y archivos corruptos sin formatear. "
            "Requieren permisos de Administrador y pueden tardar varios minutos."
        )
        health_desc.setWordWrap(True)
        health_desc.setObjectName("MutedText")
        health_layout.addWidget(health_desc)

        cmd_btns = QHBoxLayout()
        self.btn_dism = QPushButton("Ejecutar DISM /RestoreHealth")
        self.btn_dism.setObjectName("PrimaryButton")
        self.btn_dism.clicked.connect(self.run_dism_requested.emit)

        self.btn_sfc = QPushButton("Ejecutar sfc /scannow")
        self.btn_sfc.setObjectName("PrimaryButton")
        self.btn_sfc.clicked.connect(self.run_sfc_requested.emit)

        self.btn_cancel_cmd = QPushButton("Cancelar comando")
        self.btn_cancel_cmd.setObjectName("DangerButton")
        self.btn_cancel_cmd.setEnabled(False)
        self.btn_cancel_cmd.clicked.connect(self.cancel_stream_requested.emit)

        self.btn_clear_console = QPushButton("Limpiar consola")
        self.btn_clear_console.clicked.connect(lambda: self.console.clear())

        cmd_btns.addWidget(self.btn_dism)
        cmd_btns.addWidget(self.btn_sfc)
        cmd_btns.addWidget(self.btn_cancel_cmd)
        cmd_btns.addStretch()
        cmd_btns.addWidget(self.btn_clear_console)
        health_layout.addLayout(cmd_btns)

        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setPlaceholderText("La salida en vivo de DISM y SFC aparecerá aquí...")
        health_layout.addWidget(self.console, stretch=1)

        layout.addWidget(health_card, stretch=1)

    def update_data(self, report: SystemScanReport) -> None:
        self.update_temp_sizes(report.windows.temp_reclaimable_mb, report.windows.thumbcache_reclaimable_mb)
        self.active_plan_lbl.setText(f"Plan activo: {report.cpu.power_plan_name}")

        self._plans = report.cpu.available_power_plans
        self.plan_combo.clear()
        active_idx = 0
        for idx, p in enumerate(self._plans):
            label = f"{p['name']} ({p['guid'][:8]}...)"
            self.plan_combo.addItem(label, p["guid"])
            if p.get("active") == "true":
                active_idx = idx
        if self._plans:
            self.plan_combo.setCurrentIndex(active_idx)

    def update_temp_sizes(self, temp_mb: float, thumb_mb: float) -> None:
        total = round(temp_mb + thumb_mb, 1)
        self.temp_summary_lbl.setText(
            f"Espacio recuperable estimado: {total:.1f} MB\n"
            f"• Archivos temporales: {temp_mb:.1f} MB   • Caché de miniaturas: {thumb_mb:.1f} MB"
        )

    def append_console(self, text: str) -> None:
        self.console.appendPlainText(text)
        sb = self.console.verticalScrollBar()
        sb.setValue(sb.maximum())

    def set_stream_running(self, running: bool) -> None:
        self.btn_dism.setEnabled(not running)
        self.btn_sfc.setEnabled(not running)
        self.btn_cancel_cmd.setEnabled(running)

    def set_busy(self, busy: bool) -> None:
        self.btn_clean.setEnabled(not busy)
        self.btn_recalc.setEnabled(not busy)
        self.btn_apply_plan.setEnabled(not busy)
        self.btn_restart_explorer.setEnabled(not busy)

    def _on_apply_plan(self) -> None:
        idx = self.plan_combo.currentIndex()
        if idx < 0 or idx >= len(self._plans):
            return
        plan = self._plans[idx]
        self.set_power_plan_requested.emit(plan["guid"], plan["name"])

