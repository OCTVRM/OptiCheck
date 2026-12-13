"""Pestaña 1: Diagnóstico del hardware/pantallas/GPU y Plan de Recomendaciones."""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from opticheck.models import Recommendation, SystemScanReport
from opticheck.ui.styles import priority_badge_style
from opticheck.ui.widgets import ClickableLabel, ModernCheckBox, PreviewChangesDialog, SummaryCard


class DiagnosticsTab(QWidget):
    apply_requested = Signal(list)  # List[Recommendation]

    def __init__(self) -> None:
        super().__init__()
        self._recommendations: List[Recommendation] = []
        self._checkboxes: Dict[str, QCheckBox] = {}
        self._automated_count: int = 0
        self._busy: bool = False
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        # Sección 1: Resumen del sistema y hardware
        hw_title = QLabel("Resumen del Hardware, Pantallas y Estado del Sistema")
        hw_title.setObjectName("SectionTitle")
        root.addWidget(hw_title)

        grid = QGridLayout()
        grid.setSpacing(10)

        self.card_cpu = SummaryCard("CPU y Plan de Energía")
        self.card_gpu = SummaryCard("GPU y Controlador")
        self.card_displays = SummaryCard("Pantallas y Señal de Video")
        self.card_ram = SummaryCard("Memoria RAM")
        self.card_storage = SummaryCard("Almacenamiento")
        self.card_system = SummaryCard("Windows y Fuentes ClearType")

        grid.addWidget(self.card_cpu, 0, 0)
        grid.addWidget(self.card_gpu, 0, 1)
        grid.addWidget(self.card_displays, 0, 2)
        grid.addWidget(self.card_ram, 1, 0)
        grid.addWidget(self.card_storage, 1, 1)
        grid.addWidget(self.card_system, 1, 2)
        root.addLayout(grid)

        # Sección 2: Plan de Acción Recomendado
        rec_header = QHBoxLayout()
        rec_title = QLabel("Plan de Acción Recomendado (personalizado según lo detectado)")
        rec_title.setObjectName("SectionTitle")
        self.rec_counter = QLabel("0 recomendaciones")
        self.rec_counter.setObjectName("MutedText")
        rec_header.addWidget(rec_title)
        rec_header.addStretch()
        rec_header.addWidget(self.rec_counter)
        root.addLayout(rec_header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.rec_container = QWidget()
        self.rec_layout = QVBoxLayout(self.rec_container)
        self.rec_layout.setContentsMargins(0, 0, 4, 0)
        self.rec_layout.setSpacing(10)
        self.rec_layout.addStretch()
        self.scroll.setWidget(self.rec_container)
        root.addWidget(self.scroll, stretch=1)

        # Aviso contextual cuando solo quedan recomendaciones informativas / manuales
        self.action_hint_banner = QLabel("")
        self.action_hint_banner.setWordWrap(True)
        self.action_hint_banner.setStyleSheet(
            "background-color: rgba(16, 185, 129, 0.14); color: #a7f3d0; "
            "border: 1px solid #059669; border-radius: 8px; padding: 8px 12px; font-size: 9.2pt;"
        )
        self.action_hint_banner.setVisible(False)
        root.addWidget(self.action_hint_banner)

        # Barra inferior de acciones
        footer = QHBoxLayout()
        self.btn_select_recommended = QPushButton("Marcar recomendadas")
        self.btn_select_recommended.clicked.connect(self._select_defaults)

        self.btn_clear_selection = QPushButton("Desmarcar todo")
        self.btn_clear_selection.clicked.connect(self._clear_all)

        self.btn_preview = QPushButton("Vista previa de cambios")
        self.btn_preview.clicked.connect(self._open_preview_only)

        self.btn_apply = QPushButton("Aplicar recomendaciones seleccionadas")
        self.btn_apply.setObjectName("PrimaryButton")
        self.btn_apply.clicked.connect(self._on_apply_clicked)

        footer.addWidget(self.btn_select_recommended)
        footer.addWidget(self.btn_clear_selection)
        footer.addStretch()
        footer.addWidget(self.btn_preview)
        footer.addWidget(self.btn_apply)
        root.addLayout(footer)

    def _sync_footer_buttons(self) -> None:
        has_auto = self._automated_count > 0
        selected_count = len(self._get_selected_recommendations())
        enabled = (not self._busy) and has_auto

        self.btn_select_recommended.setEnabled(enabled)
        self.btn_clear_selection.setEnabled(enabled)
        self.btn_preview.setEnabled(enabled and selected_count > 0)
        self.btn_apply.setEnabled(enabled and selected_count > 0)

        if not has_auto:
            self.btn_apply.setText("Sin cambios automáticos pendientes")
        else:
            self.btn_apply.setText(f"Aplicar recomendaciones seleccionadas ({selected_count})")

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._sync_footer_buttons()

    def update_data(self, report: SystemScanReport, recommendations: List[Recommendation]) -> None:
        self._recommendations = recommendations

        # Tarjeta CPU
        self.card_cpu.set_content(
            report.cpu.name,
            f"{report.cpu.physical_cores} núcleos / {report.cpu.logical_threads} hilos  •  "
            f"Plan activo: {report.cpu.power_plan_name}",
        )

        # Tarjeta GPU
        if report.gpus:
            primary_gpu = next((g for g in report.gpus if g.is_dedicated), report.gpus[0])
            extra = f" (+{len(report.gpus) - 1} adicional)" if len(report.gpus) > 1 else ""
            vram_txt = f"{primary_gpu.vram_mb / 1024:.1f} GB VRAM" if primary_gpu.vram_mb >= 1024 else f"{primary_gpu.vram_mb} MB VRAM"
            self.card_gpu.set_content(
                f"{primary_gpu.name}{extra}",
                f"Driver: {primary_gpu.driver_version}  •  {vram_txt}",
            )
        else:
            self.card_gpu.set_content("No detectada", "Sin información de controlador")

        # Tarjeta Monitores
        if report.displays:
            lines = []
            for d in report.displays[:2]:
                lines.append(
                    f"{d.friendly_name}: {d.active_width}x{d.active_height} @ {d.refresh_rate_hz:.0f}Hz • "
                    f"{d.color_encoding} {d.bits_per_color_channel}bpc • DPI {d.dpi_percent}%"
                )
            if len(report.displays) > 2:
                lines.append(f"+ {len(report.displays) - 2} pantalla(s) más (ver pestaña Nitidez)")
            self.card_displays.set_content(f"{len(report.displays)} monitor(es) activo(s)", "\n".join(lines))
        else:
            self.card_displays.set_content("0 monitores detectados", "")

        # Tarjeta RAM
        speed_txt = (
            f"{report.ram.configured_speed_mhz} MHz ({report.ram.memory_type})"
            if report.ram.configured_speed_mhz > 0
            else report.ram.memory_type
        )
        mods_txt = f"{report.ram.module_count} módulo(s)" if report.ram.module_count else "Módulos vía WMI"
        xmp_flag = " • Revisar XMP/EXPO" if report.ram.below_expected_xmp else ""
        self.card_ram.set_content(
            f"{report.ram.total_gb:.1f} GB RAM",
            f"{mods_txt}  •  {speed_txt}{xmp_flag}",
        )

        # Tarjeta Almacenamiento
        drive_types = sorted({d.media_type for d in report.storage.physical_drives if d.media_type != "Desconocido"})
        parts_txt = "  |  ".join(
            f"{p.mountpoint} {p.free_gb:.0f}/{p.total_gb:.0f} GB libres" for p in report.storage.partitions[:2]
        )
        self.card_storage.set_content(
            ", ".join(drive_types) if drive_types else f"{len(report.storage.partitions)} unidad(es)",
            parts_txt or "Sin particiones detectadas",
        )

        # Tarjeta Windows / ClearType
        ct_ok = not report.cleartype.issues
        ct_status = "ClearType saludable" if ct_ok else f"{len(report.cleartype.issues)} problema(s) de nitidez"
        self.card_system.set_content(
            f"{report.windows.edition} {report.windows.display_version}".strip(),
            f"Build {report.windows.build_number}.{report.windows.ubr}  •  {ct_status}",
        )

        self._render_recommendations()

    def _render_recommendations(self) -> None:
        self._checkboxes.clear()
        while self.rec_layout.count():
            item = self.rec_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        alta = sum(1 for r in self._recommendations if r.priority.value == "Alta")
        media = sum(1 for r in self._recommendations if r.priority.value == "Media")
        info = sum(1 for r in self._recommendations if r.priority.value == "Informativa")
        self._automated_count = sum(1 for r in self._recommendations if r.is_automated)
        self.rec_counter.setText(
            f"{len(self._recommendations)} elementos ({self._automated_count} automáticas · {alta} Alta · {media} Media · {info} Informativa)"
        )

        for rec in self._recommendations:
            card = QFrame()
            card.setObjectName("RecCard")
            c_layout = QVBoxLayout(card)
            c_layout.setContentsMargins(14, 12, 14, 12)
            c_layout.setSpacing(6)

            top_row = QHBoxLayout()
            if rec.is_automated:
                cb = ModernCheckBox("")
                cb.setFixedSize(22, 24)
                cb.setChecked(rec.default_selected)
                cb.setCursor(Qt.CursorShape.PointingHandCursor)
                cb.toggled.connect(lambda _checked: self._sync_footer_buttons())
                self._checkboxes[rec.id] = cb

                title_lbl = ClickableLabel(rec.title, cb)
                title_lbl.setStyleSheet("font-weight: 700; font-size: 10.2pt; color: #f8fafc;")

                top_row.addWidget(cb)
                top_row.addWidget(title_lbl, stretch=1)

                kind_pill = QLabel("Seleccionable")
                kind_pill.setStyleSheet(
                    "background-color: rgba(37, 99, 235, 0.22); color: #93c5fd; "
                    "border: 1px solid #3b82f6; border-radius: 10px; padding: 2px 8px; font-weight: 600; font-size: 8.2pt;"
                )
                top_row.addWidget(kind_pill)
            else:
                lbl = QLabel(rec.title)
                lbl.setWordWrap(True)
                lbl.setStyleSheet("font-weight: 700; font-size: 10.2pt; color: #f8fafc;")
                top_row.addWidget(lbl, stretch=1)

                kind_pill = QLabel("Guía manual / Solo lectura")
                kind_pill.setStyleSheet(
                    "background-color: rgba(100, 116, 139, 0.22); color: #cbd5e1; "
                    "border: 1px solid #475569; border-radius: 10px; padding: 2px 8px; font-weight: 600; font-size: 8.2pt;"
                )
                top_row.addWidget(kind_pill)

            badge = QLabel(rec.priority.value)
            badge.setStyleSheet(priority_badge_style(rec.priority.value))
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            top_row.addWidget(badge)
            c_layout.addLayout(top_row)

            meta = QLabel(
                f"Categoría: {rec.category}  •  Riesgo: {rec.risk_level.value}"
                + ("  •  Requiere Administrador" if rec.requires_admin else "")
                + ("  •  Acción automática reversible" if rec.is_automated else "  •  Guía manual / informativa")
            )
            meta.setObjectName("MutedText")
            c_layout.addWidget(meta)

            reason_lbl = QLabel(rec.reason)
            reason_lbl.setWordWrap(True)
            reason_lbl.setStyleSheet("color: #cbd5e1;")
            c_layout.addWidget(reason_lbl)

            if rec.preview_changes:
                prev_txt = "Qué se modificará:\n" + "\n".join(f"  • {ch}" for ch in rec.preview_changes)
                prev_lbl = QLabel(prev_txt)
                prev_lbl.setWordWrap(True)
                prev_lbl.setStyleSheet(
                    "background-color: #0f172a; border: 1px solid #1e293b; border-radius: 6px; "
                    "padding: 7px; color: #93c5fd; font-size: 9pt;"
                )
                c_layout.addWidget(prev_lbl)

            if rec.manual_steps:
                steps_txt = "Pasos recomendados:\n" + "\n".join(f"  {i}. {st}" for i, st in enumerate(rec.manual_steps, 1))
                steps_lbl = QLabel(steps_txt)
                steps_lbl.setWordWrap(True)
                steps_lbl.setStyleSheet(
                    "background-color: #0f172a; border: 1px solid #1e293b; border-radius: 6px; "
                    "padding: 7px; color: #cbd5e1; font-size: 9pt;"
                )
                c_layout.addWidget(steps_lbl)

            self.rec_layout.addWidget(card)

        self.rec_layout.addStretch()

        if self._automated_count == 0:
            self.action_hint_banner.setText(
                "✓ No hay cambios automáticos pendientes: las tarjetas mostradas arriba son guías informativas o "
                "ajustes manuales (como AMD Adrenalin). Puedes ejecutar tareas puntuales en las pestañas "
                "'2. Nitidez de Fuentes y Pantalla' o '3. Mantención y Salud'."
            )
            self.action_hint_banner.setVisible(True)
        else:
            self.action_hint_banner.setVisible(False)

        self._sync_footer_buttons()

    def _get_selected_recommendations(self) -> List[Recommendation]:
        selected: List[Recommendation] = []
        for rec in self._recommendations:
            cb = self._checkboxes.get(rec.id)
            if cb is not None and cb.isChecked():
                selected.append(rec)
        return selected

    def _select_defaults(self) -> None:
        for rec in self._recommendations:
            cb = self._checkboxes.get(rec.id)
            if cb is not None:
                cb.setChecked(rec.default_selected)
        self._sync_footer_buttons()

    def _clear_all(self) -> None:
        for cb in self._checkboxes.values():
            cb.setChecked(False)
        self._sync_footer_buttons()

    def _open_preview_only(self) -> None:
        selected = self._get_selected_recommendations()
        if not selected:
            QMessageBox.information(self, "Sin selección", "Marca al menos una recomendación automática para ver su vista previa.")
            return
        dlg = PreviewChangesDialog(selected, self)
        if dlg.exec() == PreviewChangesDialog.DialogCode.Accepted:
            self.apply_requested.emit(selected)

    def _on_apply_clicked(self) -> None:
        selected = self._get_selected_recommendations()
        if not selected:
            QMessageBox.information(
                self,
                "Nada seleccionado",
                "No hay recomendaciones automáticas marcadas. Selecciona al menos una casilla antes de aplicar.",
            )
            return
        dlg = PreviewChangesDialog(selected, self)
        if dlg.exec() == PreviewChangesDialog.DialogCode.Accepted:
            self.apply_requested.emit(selected)

