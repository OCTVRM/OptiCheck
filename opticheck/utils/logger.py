"""Sistema centralizado de registro a archivo y difusión hacia la UI."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Callable, List

from opticheck.utils.paths import get_logs_dir

LogListener = Callable[[str], None]


class _CallbackHandler(logging.Handler):
    def __init__(self, listeners: List[LogListener]) -> None:
        super().__init__()
        self._listeners = listeners

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        for listener in list(self._listeners):
            try:
                listener(msg)
            except Exception:
                pass


class AppLogger:
    """Singleton liviano para emitir logs tanto a logs/*.log como a la interfaz."""

    _instance: "AppLogger | None" = None

    def __init__(self) -> None:
        self._listeners: List[LogListener] = []
        self._history: List[str] = []
        self.log_file: Path = get_logs_dir() / f"opticheck_{datetime.now().strftime('%Y%m%d')}.log"

        self._logger = logging.getLogger("opticheck")
        self._logger.setLevel(logging.INFO)
        self._logger.propagate = False
        self._logger.handlers.clear()

        formatter = logging.Formatter(
            fmt="[%(asctime)s] [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = logging.FileHandler(self.log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        self._logger.addHandler(file_handler)

        callback_handler = _CallbackHandler(self._listeners)
        callback_handler.setFormatter(formatter)
        self._logger.addHandler(callback_handler)

    @classmethod
    def get(cls) -> "AppLogger":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def subscribe(self, listener: LogListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def unsubscribe(self, listener: LogListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _record(self, level: int, message: str) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        level_name = logging.getLevelName(level)
        self._history.append(f"[{timestamp}] [{level_name}] {message}")
        if len(self._history) > 2000:
            self._history = self._history[-1500:]
        self._logger.log(level, message)

    def info(self, message: str) -> None:
        self._record(logging.INFO, message)

    def warning(self, message: str) -> None:
        self._record(logging.WARNING, message)

    def error(self, message: str) -> None:
        self._record(logging.ERROR, message)

    def get_history_text(self) -> str:
        return "\n".join(self._history)

    def read_full_log_file(self) -> str:
        try:
            if self.log_file.exists():
                return self.log_file.read_text(encoding="utf-8", errors="replace")
        except Exception:
            pass
        return self.get_history_text()

