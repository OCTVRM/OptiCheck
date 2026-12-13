"""Componentes visuales reutilizables: tarjetas de resumen y diálogo de vista previa."""

from __future__ import annotations

from typing import List

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStyle,
    QStyleOptionButton,
    QVBoxLayout,
)

from opticheck.models import Recommendation


class ModernCheckBox(QCheckBox):
    """QCheckBox con casilla vectorizada de alto contraste y marca ✓ nítida en HiDPI."""

    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self.setMinimumHeight(24)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        opt = QStyleOptionButton()
        self.initStyleOption(opt)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        box_size = 18
        box_y = (self.height() - box_size) / 2.0
        box_rect = QRectF(1.0, box_y, box_size, box_size)

        if not self.isEnabled():
            bg = QColor("#141c2c")
            border = QColor("#334155")
            text_color = QColor("#64748b")
        elif self.isChecked():
            bg = QColor("#2563eb")
            border = QColor("#60a5fa")
            text_color = QColor("#f8fafc")
        else:
            bg = QColor("#0b1220")
            border = QColor("#64748b") if (opt.state & QStyle.StateFlag.State_MouseOver) else QColor("#475569")
            text_color = QColor("#e2e8f0")

        painter.setPen(QPen(border, 1.5))
        painter.setBrush(bg)
        painter.drawRoundedRect(box_rect, 4.5, 4.5)

        if self.isChecked():
            pen = QPen(QColor("#ffffff"), 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            p1 = QPointF(box_rect.left() + 4.3, box_rect.top() + 9.2)
            p2 = QPointF(box_rect.left() + 7.7, box_rect.top() + 12.6)
            p3 = QPointF(box_rect.left() + 13.7, box_rect.top() + 5.6)
            painter.drawLine(p1, p2)
            painter.drawLine(p2, p3)

        if self.text():
            text_rect = QRectF(box_size + 10.0, 0.0, max(0.0, self.width() - box_size - 10.0), float(self.height()))
            painter.setPen(text_color)
            painter.drawText(
                text_rect,
                int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap),
                self.text(),
            )
        painter.end()


class ClickableLabel(QLabel):
    """QLabel con ajuste de línea que permite alternar una casilla al hacer clic en el título."""

    def __init__(self, text: str, checkbox: QCheckBox, parent=None) -> None:
        super().__init__(text, parent)
        self._checkbox = checkbox
        self.setWordWrap(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if self._checkbox.isEnabled():
            self._checkbox.toggle()
        super().mousePressEvent(event)


class SummaryCard(QFrame):
    """Tarjeta limpia de resumen de hardware/estado."""

    def __init__(self, title: str, value: str = "Analizando...", subtitle: str = "") -> None:
        super().__init__()
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        self.title_label = QLabel(title.upper())
        self.title_label.setStyleSheet("color: #60a5fa; font-size: 8.2pt; font-weight: 700; letter-spacing: 0.6px;")

        self.value_label = QLabel(value)
        self.value_label.setWordWrap(True)
        self.value_label.setStyleSheet("color: #f8fafc; font-size: 10.8pt; font-weight: 700;")

        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setObjectName("MutedText")

        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.subtitle_label)
        layout.addStretch()

    def set_content(self, value: str, subtitle: str = "") -> None:
        self.value_label.setText(value)
        self.subtitle_label.setText(subtitle)


class PreviewChangesDialog(QDialog):
    """Muestra exactamente qué claves/archivos/comandos se modificarán antes de aplicar."""

    def __init__(self, recommendations: List[Recommendation], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Vista previa de cambios — OptiCheck")
        self.resize(700, 460)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        intro = QLabel(
            f"Se aplicarán {len(recommendations)} recomendación(es) seleccionada(s).\n"
            "Antes de realizar cualquier modificación, OptiCheck creará automáticamente un respaldo .reg "
            "en la carpeta backups/ e intentará crear un Punto de Restauración de Windows."
        )
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #cbd5e1; font-size: 9.8pt;")
        layout.addWidget(intro)

        preview_box = QPlainTextEdit()
        preview_box.setReadOnly(True)
        lines: List[str] = []
        for idx, rec in enumerate(recommendations, start=1):
            lines.append(f"{idx}. [{rec.priority.value}] {rec.title}")
            lines.append(f"   Nivel de riesgo: {rec.risk_level.value}")
            if rec.requires_admin:
                lines.append("   Requiere permisos de Administrador (UAC): Sí")
            if rec.preview_changes:
                lines.append("   Modificaciones previstas:")
                for ch in rec.preview_changes:
                    lines.append(f"     • {ch}")
            else:
                lines.append("   (Acción segura sin cambios de registro directos)")
            lines.append("")

        preview_box.setPlainText("\n".join(lines))
        layout.addWidget(preview_box)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.clicked.connect(self.reject)
        confirm_btn = QPushButton("Crear respaldo y aplicar cambios")
        confirm_btn.setObjectName("PrimaryButton")
        confirm_btn.clicked.connect(self.accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(confirm_btn)
        layout.addLayout(btn_row)

