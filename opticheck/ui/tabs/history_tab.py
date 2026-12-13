"""Pestaña 4: Historial de respaldos .reg, reversión rápida y registro completo de acciones."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import List

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from opticheck.models import BackupRecord
from opticheck.utils.logger import AppLogger
from opticheck.utils.paths import get_backups_dir


class HistoryTab(QWidget):
    revert_requested = Signal(object)  # BackupRecord
    manual_backup_requested = Signal()
    refresh_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._records: List[BackupRecord] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        # Sección de Respaldos
        hdr = QHBoxLayout()
        title = QLabel("Respaldos Automáticos y Manuales (.reg + Metadatos)")
        title.setObjectName("SectionTitle")
        hdr.addWidget(title)
        hdr.addStretch()

        self.btn_manual_backup = QPushButton("Crear respaldo ahora")
        self.btn_manual_backup.clicked.connect(self.manual_backup_requested.emit)

        self.btn_open_folder = QPushButton("Abrir carpeta backups/")
        self.btn_open_folder.clicked.connect(self._open_backups_folder)

        self.btn_refresh = QPushButton("Actualizar")
        self.btn_refresh.clicked.connect(self.refresh_requested.emit)

        hdr.addWidget(self.btn_manual_backup)
        hdr.addWidget(self.btn_open_folder)
        hdr.addWidget(self.btn_refresh)
        layout.addLayout(hdr)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Fecha y Hora", "Identificador", "Descripción / Acciones", "Punto de Restauración", "Archivo .reg"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(180)
        layout.addWidget(self.table)

        rev_row = QHBoxLayout()
        self.btn_revert = QPushButton("Revertir cambios (Restaurar respaldo seleccionado)")
        self.btn_revert.setObjectName("WarningButton")
        self.btn_revert.clicked.connect(self._on_revert_clicked)
        rev_hint = QLabel("Importa los valores originales del registro, plan de energía y servicios respaldados.")
        rev_hint.setObjectName("MutedText")
        rev_row.addWidget(self.btn_revert)
        rev_row.addWidget(rev_hint, stretch=1)
        layout.addLayout(rev_row)

        # Sección de Log en tiempo real
        log_hdr = QHBoxLayout()
        log_title = QLabel("Registro Detallado de Acciones (Log en vivo y archivo)")
        log_title.setObjectName("SectionTitle")
        self.btn_open_log = QPushButton("Abrir archivo de log")
        self.btn_open_log.clicked.connect(self._open_log_file)
        log_hdr.addWidget(log_title)
        log_hdr.addStretch()
        log_hdr.addWidget(self.btn_open_log)
        layout.addLayout(log_hdr)

        self.log_viewer = QPlainTextEdit()
        self.log_viewer.setReadOnly(True)
        self.log_viewer.setPlainText(AppLogger.get().get_history_text())
        layout.addWidget(self.log_viewer, stretch=1)

    def update_backups(self, records: List[BackupRecord]) -> None:
        self._records = records
        self.table.setRowCount(len(records))
        for row, rec in enumerate(records):
            desc = rec.description
            if rec.actions:
                desc += f" ({', '.join(rec.actions[:2])}{'...' if len(rec.actions) > 2 else ''})"
            rp = "Sí creado" if rec.restore_point_created else "Solo .reg"
            vals = [rec.timestamp, rec.id, desc, rp, Path(rec.reg_path).name]
            for col, val in enumerate(vals):
                self.table.setItem(row, col, QTableWidgetItem(val))
        if records:
            self.table.selectRow(0)
        self.btn_revert.setEnabled(len(records) > 0)

    def append_log(self, message: str) -> None:
        self.log_viewer.appendPlainText(message)
        sb = self.log_viewer.verticalScrollBar()
        sb.setValue(sb.maximum())

    def set_busy(self, busy: bool) -> None:
        self.btn_revert.setEnabled(not busy and len(self._records) > 0)
        self.btn_manual_backup.setEnabled(not busy)

    def _on_revert_clicked(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._records):
            QMessageBox.information(self, "Selecciona un respaldo", "Selecciona un respaldo de la tabla para revertir.")
            return
        record = self._records[row]
        ans = QMessageBox.question(
            self,
            "Confirmar reversión",
            f"¿Deseas restaurar el respaldo '{record.id}' ({record.timestamp})?\n\n"
            f"Descripción: {record.description}\n"
            "Se reimportarán las claves originales del archivo .reg y la configuración asociada.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.revert_requested.emit(record)

    def _open_backups_folder(self) -> None:
        if sys.platform == "win32":
            os.startfile(str(get_backups_dir()))  # type: ignore[attr-defined]

    def _open_log_file(self) -> None:
        if sys.platform == "win32":
            log_path = AppLogger.get().log_file
            if log_path.exists():
                os.startfile(str(log_path))  # type: ignore[attr-defined]

