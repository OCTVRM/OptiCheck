"""Hoja de estilos QSS moderna inspirada en Windows 11 (tema oscuro de alta legibilidad)."""

APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0f172a;
    color: #e2e8f0;
    font-family: "Segoe UI", "Segoe UI Variable", sans-serif;
    font-size: 10pt;
}

QFrame#HeaderBar {
    background-color: #111c34;
    border-bottom: 1px solid #1e293b;
}

QLabel#AppTitle {
    font-size: 16pt;
    font-weight: 700;
    color: #f8fafc;
}

QLabel#AppSubtitle {
    font-size: 9pt;
    color: #94a3b8;
}

QLabel#SectionTitle {
    font-size: 11.5pt;
    font-weight: 600;
    color: #f1f5f9;
    padding: 2px 0px;
}

QLabel#MutedText {
    color: #94a3b8;
    font-size: 9.2pt;
}

QFrame#Card {
    background-color: #162033;
    border: 1px solid #263449;
    border-radius: 10px;
}

QFrame#RecCard {
    background-color: #162033;
    border: 1px solid #263449;
    border-radius: 10px;
}

QFrame#RecCard:hover {
    border-color: #3b82f6;
}

QTabWidget::pane {
    border: 1px solid #1e293b;
    background-color: #0f172a;
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background-color: #162033;
    color: #94a3b8;
    padding: 9px 18px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    border: 1px solid #1e293b;
    border-bottom: none;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #1e293b;
    color: #f8fafc;
    border-color: #334155;
}

QTabBar::tab:hover:!selected {
    background-color: #1b2840;
    color: #e2e8f0;
}

QPushButton {
    background-color: #1e293b;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 7px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #28364d;
    border-color: #475569;
}

QPushButton:pressed {
    background-color: #172033;
}

QPushButton:disabled {
    background-color: #141c2c;
    color: #64748b;
    border-color: #1e293b;
}

QPushButton#PrimaryButton {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #3b82f6;
}

QPushButton#PrimaryButton:hover {
    background-color: #3b82f6;
}

QPushButton#PrimaryButton:disabled {
    background-color: #1e3a5f;
    color: #94a3b8;
    border-color: #1e3a5f;
}

QPushButton#SuccessButton {
    background-color: #059669;
    color: #ffffff;
    border: 1px solid #10b981;
}

QPushButton#SuccessButton:hover {
    background-color: #10b981;
}

QPushButton#WarningButton {
    background-color: #b45309;
    color: #ffffff;
    border: 1px solid #d97706;
}

QPushButton#WarningButton:hover {
    background-color: #d97706;
}

QPushButton#DangerButton {
    background-color: #b91c1c;
    color: #ffffff;
    border: 1px solid #dc2626;
}

QPushButton#DangerButton:hover {
    background-color: #dc2626;
}

QTableWidget {
    background-color: #131c2e;
    alternate-background-color: #182338;
    gridline-color: #243247;
    border: 1px solid #263449;
    border-radius: 8px;
    selection-background-color: #1d4ed8;
    selection-color: #ffffff;
}

QHeaderView::section {
    background-color: #1b2840;
    color: #cbd5e1;
    padding: 7px 10px;
    border: none;
    border-bottom: 1px solid #334155;
    font-weight: 600;
}

QPlainTextEdit, QTextEdit {
    background-color: #0b1220;
    color: #e2e8f0;
    border: 1px solid #263449;
    border-radius: 8px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 9.2pt;
    padding: 8px;
}

QComboBox {
    background-color: #162033;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 10px;
}

QComboBox QAbstractItemView {
    background-color: #162033;
    color: #f1f5f9;
    selection-background-color: #2563eb;
}

QProgressBar {
    background-color: #162033;
    border: 1px solid #263449;
    border-radius: 5px;
    text-align: center;
    height: 14px;
    font-size: 8.5pt;
    color: #e2e8f0;
}

QProgressBar::chunk {
    background-color: #3b82f6;
    border-radius: 4px;
}

QCheckBox {
    spacing: 8px;
    font-weight: 600;
}

QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1px solid #475569;
    background-color: #0f172a;
}

QCheckBox::indicator:checked {
    background-color: #2563eb;
    border-color: #3b82f6;
}

QScrollArea {
    border: none;
    background-color: transparent;
}
"""


def priority_badge_style(priority_value: str) -> str:
    if priority_value == "Alta":
        return (
            "background-color: rgba(239, 68, 68, 0.22); color: #fca5a5; "
            "border: 1px solid #ef4444; border-radius: 10px; padding: 2px 9px; font-weight: 700; font-size: 8.5pt;"
        )
    if priority_value == "Media":
        return (
            "background-color: rgba(245, 158, 11, 0.22); color: #fcd34d; "
            "border: 1px solid #f59e0b; border-radius: 10px; padding: 2px 9px; font-weight: 700; font-size: 8.5pt;"
        )
    return (
        "background-color: rgba(56, 189, 248, 0.20); color: #7dd3fc; "
        "border: 1px solid #38bdf8; border-radius: 10px; padding: 2px 9px; font-weight: 700; font-size: 8.5pt;"
    )


def status_pill_style(ok: bool) -> str:
    if ok:
        return (
            "background-color: rgba(16, 185, 129, 0.20); color: #6ee7b7; "
            "border: 1px solid #10b981; border-radius: 11px; padding: 3px 10px; font-weight: 600; font-size: 8.8pt;"
        )
    return (
        "background-color: rgba(245, 158, 11, 0.20); color: #fcd34d; "
        "border: 1px solid #f59e0b; border-radius: 11px; padding: 3px 10px; font-weight: 600; font-size: 8.8pt;"
    )

