"""Background idevicesyslog streaming, filtering, and persistence helpers."""

from __future__ import annotations

import subprocess
import threading
from collections import deque
from pathlib import Path
from typing import Callable, Iterable


class SyslogStreamController:
    """Manages an idevicesyslog subprocess, buffered lines, and filtering."""

    def __init__(
        self,
        popen_fn: Callable[..., subprocess.Popen] = subprocess.Popen,
        max_lines: int = 2000,
    ) -> None:
        self._popen = popen_fn
        self._max_lines = max_lines
        self._lines: deque[str] = deque(maxlen=max_lines)
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._paused = False
        self._proc: subprocess.Popen | None = None
        self._reader_thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = bool(paused)

    def clear(self) -> None:
        with self._lock:
            self._lines.clear()

    def build_command(self, udid: str | None = None) -> list[str]:
        cmd = ["idevicesyslog"]
        if udid:
            cmd.extend(["-u", udid])
        return cmd

    def start(self, udid: str | None = None) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        cmd = self.build_command(udid=udid)
        self._proc = self._popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        self._reader_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._reader_thread.start()

    def _read_loop(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        try:
            for raw_line in proc.stdout:
                if self._stop_event.is_set():
                    break
                line = raw_line.rstrip("\r\n")
                with self._lock:
                    if not self._paused:
                        self._lines.append(line)
        finally:
            try:
                proc.stdout.close()
            except OSError:
                pass

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_event.set()
        proc = self._proc
        self._proc = None
        if proc is not None:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=timeout)
        thread = self._reader_thread
        self._reader_thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def get_lines(self, filter_text: str = "", case_sensitive: bool = False) -> list[str]:
        needle = filter_text if case_sensitive else filter_text.lower()
        with self._lock:
            snapshot = list(self._lines)
        if not needle:
            return snapshot
        if case_sensitive:
            return [ln for ln in snapshot if needle in ln]
        return [ln for ln in snapshot if needle in ln.lower()]

    def save_to_file(
        self,
        target_path: str | Path,
        filter_text: str = "",
        case_sensitive: bool = False,
    ) -> Path:
        lines: Iterable[str] = self.get_lines(
            filter_text=filter_text,
            case_sensitive=case_sensitive,
        )
        path = Path(target_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = "\n".join(lines)
        if payload:
            payload += "\n"
        path.write_text(payload, encoding="utf-8")
        return path
