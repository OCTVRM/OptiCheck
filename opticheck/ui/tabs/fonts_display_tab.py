"""Pestaña 2: Nitidez de Fuentes, Escalado DPI, Overrides (Discord) y Chequeo AMD Adrenalin."""

from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from opticheck.actions.executors import open_windows_tool
from opticheck.models import DpiOverrideInfo, SystemScanReport


class FontsDisplayTab(QWidget):
    restore_cleartype_requested = Signal()
    rebuild_font_cache_requested = Signal()
    fix_dpi_overrides_requested = Signal(list)  # List[dict]

    def __init__(self) -> None:
        super().__init__()
        self._overrides: List[DpiOverrideInfo] = []
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(14)

        # 1. Tarjeta ClearType y Caché de Fuentes
        ct_card = QFrame()
        ct_card.setObjectName("Card")
        ct_layout = QVBoxLayout(ct_card)
        ct_layout.setContentsMargins(14, 12, 14, 12)
        ct_layout.setSpacing(8)

        ct_title = QLabel("Estado de ClearType, Suavizado de Fuentes y Efectos Visuales")
        ct_title.setObjectName("SectionTitle")
        ct_layout.addWidget(ct_title)

        self.ct_details = QLabel("Ejecuta un escaneo para inspeccionar ClearType...")
        self.ct_details.setWordWrap(True)
        self.ct_details.setStyleSheet("color: #cbd5e1;")
        ct_layout.addWidget(self.ct_details)

        ct_btns = QHBoxLayout()
        self.btn_restore_ct = QPushButton("Restaurar ClearType y suavizado (con respaldo)")
        self.btn_restore_ct.setObjectName("PrimaryButton")
        self.btn_restore_ct.clicked.connect(self.restore_cleartype_requested.emit)

        self.btn_rebuild_cache = QPushButton("Limpiar y reconstruir caché de fuentes")
        self.btn_rebuild_cache.clicked.connect(self.rebuild_font_cache_requested.emit)

        self.btn_cttune = QPushButton("Abrir calibrador ClearType (cttune.exe)")
        self.btn_cttune.clicked.connect(lambda: self._open_tool("cttune.exe"))

        self.btn_display_settings = QPushButton("Configuración de pantalla de Windows")
        self.btn_display_settings.clicked.connect(lambda: self._open_tool("ms-settings:display"))

        ct_btns.addWidget(self.btn_restore_ct)
        ct_btns.addWidget(self.btn_rebuild_cache)
        ct_btns.addWidget(self.btn_cttune)
        ct_btns.addWidget(self.btn_display_settings)
        ct_btns.addStretch()
        ct_layout.addLayout(ct_btns)
        layout.addWidget(ct_card)

        # 2. Tabla de Monitores y Señal de Video
        mon_title = QLabel("Monitores Conectados, Escalado DPI y Señal de Video")
        mon_title.setObjectName("SectionTitle")
        layout.addWidget(mon_title)

        self.monitors_table = QTableWidget(0, 8)
        self.monitors_table.setHorizontalHeaderLabels(
            ["Monitor", "Conector", "Res. Activa", "Res. Nativa", "Hz (Actual/Máx)", "Color / Formato", "HDR", "DPI %"]
        )
        self.monitors_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.monitors_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.monitors_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.monitors_table.setAlternatingRowColors(True)
        self.monitors_table.setMinimumHeight(130)
        self.monitors_table.setMaximumHeight(210)
        layout.addWidget(self.monitors_table)

        # 3. Overrides DPI por aplicación (incluyendo Discord)
        dpi_header = QHBoxLayout()
        dpi_title = QLabel("Overrides de Compatibilidad DPI (Discord y aplicaciones de escritorio)")
        dpi_title.setObjectName("SectionTitle")
        self.discord_status_lbl = QLabel("")
        self.discord_status_lbl.setObjectName("MutedText")
        dpi_header.addWidget(dpi_title)
        dpi_header.addStretch()
        dpi_header.addWidget(self.discord_status_lbl)
        layout.addLayout(dpi_header)

        self.dpi_table = QTableWidget(0, 5)
        self.dpi_table.setHorizontalHeaderLabels(["Aplicación", "Ámbito", "Flags DPI", "Estado", "Ruta / Diagnóstico"])
        self.dpi_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.dpi_table.horizontalHeader().setStretchLastSection(True)
        self.dpi_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.dpi_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.dpi_table.setAlternatingRowColors(True)
        self.dpi_table.setMinimumHeight(130)
        self.dpi_table.setMaximumHeight(210)
        layout.addWidget(self.dpi_table)

        dpi_btn_row = QHBoxLayout()
        self.btn_fix_dpi = QPushButton("Limpiar overrides DPI problemáticos (con respaldo)")
        self.btn_fix_dpi.setObjectName("WarningButton")
        self.btn_fix_dpi.clicked.connect(self._on_fix_dpi)
        dpi_btn_row.addWidget(self.btn_fix_dpi)
        dpi_btn_row.addStretch()
        layout.addLayout(dpi_btn_row)

        # 4. Chequeo y Guía AMD Adrenalin / Formato de Píxeles RGB vs YCbCr
        amd_card = QFrame()
        amd_card.setObjectName("Card")
        amd_layout = QVBoxLayout(amd_card)
        amd_layout.setContentsMargins(14, 12, 14, 12)
        amd_layout.setSpacing(8)

        amd_title = QLabel("Chequeo de GPU / AMD Adrenalin, Escalado y Formato de Píxeles (RGB vs YCbCr)")
        amd_title.setObjectName("SectionTitle")
        amd_layout.addWidget(amd_title)

        self.amd_box = QPlainTextEdit()
        self.amd_box.setReadOnly(True)
        self.amd_box.setMinimumHeight(180)
        amd_layout.addWidget(self.amd_box)
        layout.addWidget(amd_card)

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def _open_tool(self, target: str) -> None:
        ok, msg = open_windows_tool(target)
        if not ok:
            QMessageBox.warning(self, "No se pudo abrir la herramienta", msg)

    def set_busy(self, busy: bool) -> None:
        self.btn_restore_ct.setEnabled(not busy)
        self.btn_rebuild_cache.setEnabled(not busy)
        self.btn_fix_dpi.setEnabled(not busy)

    def update_data(self, report: SystemScanReport) -> None:
        # 1. ClearType
        ct = report.cleartype
        vfx_map = {0: "0 (Windows decide)", 1: "1 (Mejor apariencia)", 2: "2 (Mejor rendimiento - afecta fuentes)", 3: "3 (Personalizado)"}
        orient_map = {1: "1 (RGB estándar)", 0: "0 (BGR)"}
        lines = [
            f"• Suavizado en vivo (SPI_GETFONTSMOOTHING): {'Activo' if ct.font_smoothing_live else 'DESACTIVADO'}",
            f"• FontSmoothing (registro): '{ct.font_smoothing_reg}'  |  FontSmoothingType: {ct.font_smoothing_type} (esperado: 2 = ClearType)",
            f"• FontSmoothingGamma: {ct.font_smoothing_gamma} (óptimo: 1200–1400)  |  Orientación: {orient_map.get(ct.font_smoothing_orientation, str(ct.font_smoothing_orientation))}",
            f"• VisualFXSetting: {vfx_map.get(ct.visual_fx_setting, str(ct.visual_fx_setting))}",
            f"• Caché de fuentes (FontCache): {report.font_cache.note}",
        ]
        if ct.issues:
            lines.append("⚠ Problemas detectados: " + " | ".join(ct.issues))
        else:
            lines.append("✓ Todos los parámetros de ClearType están dentro de valores óptimos.")
        self.ct_details.setText("\n".join(lines))

        # 2. Tabla monitores
        self.monitors_table.setRowCount(len(report.displays))
        for row, d in enumerate(report.displays):
            primary_tag = " ★" if d.is_primary else ""
            vals = [
                f"{d.friendly_name}{primary_tag}",
                d.connection_type,
                f"{d.active_width} x {d.active_height}",
                f"{d.native_width} x {d.native_height}",
                f"{d.refresh_rate_hz:.0f} / {d.max_supported_hz:.0f} Hz",
                f"{d.color_encoding} ({d.bits_per_color_channel} bpc)",
                "Activo" if d.hdr_enabled else ("Soportado (Off)" if d.hdr_supported else "No"),
                f"{d.dpi_percent}%",
            ]
            for col, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter if col >= 2 else Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
                self.monitors_table.setItem(row, col, item)

        # 3. Overrides DPI
        self._overrides = report.dpi_overrides
        if report.discord_paths:
            self.discord_status_lbl.setText(f"Discord detectado ({len(report.discord_paths)} ruta)")
        else:
            self.discord_status_lbl.setText("Discord no detectado en %LOCALAPPDATA%")

        self.dpi_table.setRowCount(len(self._overrides))
        for row, ov in enumerate(self._overrides):
            status_txt = "Problemático" if ov.is_problematic else "Informativo"
            row_vals = [ov.app_name, ov.scope, ov.flags, status_txt, f"{ov.app_path} — {ov.note}"]
            for col, val in enumerate(row_vals):
                self.dpi_table.setItem(row, col, QTableWidgetItem(val))

        problematic_count = sum(1 for o in self._overrides if o.is_problematic)
        self.btn_fix_dpi.setEnabled(problematic_count > 0)
        self.btn_fix_dpi.setText(
            f"Limpiar {problematic_count} override(s) DPI problemático(s) (con respaldo)"
            if problematic_count > 0
            else "Sin overrides DPI problemáticos"
        )

        # 4. Panel AMD Adrenalin y señal de video
        amd = report.amd_info
        amd_lines: List[str] = []
        if amd.amd_gpu_detected:
            amd_gpus = ", ".join(f"{g.name} (Driver {g.driver_version})" for g in report.gpus if g.vendor == "AMD")
            amd_lines.append(f"GPU AMD detectada: {amd_gpus}")
            amd_lines.append(
                f"AMD Adrenalin Software: {'En ejecución' if amd.adrenalin_running else ('Instalado' if amd.adrenalin_installed else 'No confirmado')}"
            )
            if amd.services_detected:
                amd_lines.append("Servicios AMD detectados: " + "; ".join(amd.services_detected))
            if amd.registry_findings:
                amd_lines.append("\nHallazgos de solo lectura en Registro AMD:")
                for k, v in amd.registry_findings.items():
                    amd_lines.append(f"  • {k} = {v}")
        else:
            gpu_names = ", ".join(g.name for g in report.gpus) or "Ninguna"
            amd_lines.append(f"No se detectó GPU AMD (GPU actual: {gpu_names}).")
            amd_lines.append(
                "Igualmente revisa que todos tus monitores operen en formato RGB 4:4:4 Completo y resolución nativa."
            )

        if amd.warnings:
            amd_lines.append("\n⚠ ALERTAS DE SEÑAL DE VIDEO DETECTADAS:")
            for w in amd.warnings:
                amd_lines.append(f"  • {w}")

        if amd.manual_checks:
            amd_lines.append("\nGuía exacta para verificar en AMD Software: Adrenalin Edition:")
            for idx, step in enumerate(amd.manual_checks, 1):
                amd_lines.append(f"  {idx}. {step}")

        self.amd_box.setPlainText("\n".join(amd_lines))

    def _on_fix_dpi(self) -> None:
        targets = [
            {"scope": o.scope, "app_path": o.app_path, "flags": o.flags}
            for o in self._overrides
            if o.is_problematic
        ]
        if targets:
            self.fix_dpi_overrides_requested.emit(targets)

