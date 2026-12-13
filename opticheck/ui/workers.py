"""Hilos asíncronos (QThread) para escaneo, acciones y comandos DISM/SFC sin congelar la UI."""

from __future__ import annotations

from typing import Any, Callable, List

from PySide6.QtCore import QThread, Signal

from opticheck.actions.engine import apply_recommendations
from opticheck.core.recommender import generate_recommendations
from opticheck.core.scanner import run_full_scan
from opticheck.models import Recommendation


class ScanWorker(QThread):
    progress = Signal(int, str)
    finished_scan = Signal(object, object)  # (SystemScanReport, List[Recommendation])
    error = Signal(str)

    def run(self) -> None:
        try:
            report = run_full_scan(progress=lambda p, m: self.progress.emit(p, m))
            recs = generate_recommendations(report)
            self.finished_scan.emit(report, recs)
        except Exception as exc:
            self.error.emit(str(exc))


class ApplyRecommendationsWorker(QThread):
    progress = Signal(int, str)
    finished_apply = Signal(object, object)  # (BackupRecord | None, List[ActionExecutionResult])
    error = Signal(str)

    def __init__(self, recommendations: List[Recommendation]) -> None:
        super().__init__()
        self._recommendations = recommendations

    def run(self) -> None:
        try:
            backup, results = apply_recommendations(
                self._recommendations,
                progress=lambda p, m: self.progress.emit(p, m),
            )
            self.finished_apply.emit(backup, results)
        except Exception as exc:
            self.error.emit(str(exc))


class SingleTaskWorker(QThread):
    finished_task = Signal(object)
    error = Signal(str)

    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self._fn = fn

    def run(self) -> None:
        try:
            result = self._fn()
            self.finished_task.emit(result)
        except Exception as exc:
            self.error.emit(str(exc))


class StreamCommandWorker(QThread):
    line_received = Signal(str)
    finished_command = Signal(object)  # ActionExecutionResult
    error = Signal(str)

    def __init__(self, runner_fn: Callable[[Callable[[str], None], Callable[[], bool]], Any]) -> None:
        super().__init__()
        self._runner_fn = runner_fn
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            res = self._runner_fn(
                lambda line: self.line_received.emit(line),
                lambda: self._cancelled,
            )
            self.finished_command.emit(res)
        except Exception as exc:
            self.error.emit(str(exc))

