"""Unit tests for SyslogStreamController."""

from __future__ import annotations

import io
import tempfile
import time
import unittest
from pathlib import Path

from ios_syslog import SyslogStreamController


class _FakeProc:
    def __init__(self, lines: list[str], hold_open: bool = False) -> None:
        self.stdout = io.StringIO("".join(lines))
        self._hold_open = hold_open
        self._terminated = False
        self.returncode: int | None = None

    def poll(self) -> int | None:
        if self._terminated:
            return 0
        if self._hold_open:
            return None
        return 0

    def terminate(self) -> None:
        self._terminated = True
        self.returncode = 0

    def kill(self) -> None:
        self._terminated = True
        self.returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        self._terminated = True
        self.returncode = 0
        return 0


class TestSyslogStreamController(unittest.TestCase):
    def test_ingest_filter_pause_and_save(self) -> None:
        sample = [
            "Dec 14 23:00:01 iPhone SpringBoard[120] <Notice>: Launch app com.apple.Maps\n",
            "Dec 14 23:00:02 iPhone mediaserverd[88] <Error>: Audio route changed\n",
            "Dec 14 23:00:03 iPhone SpringBoard[120] <Notice>: Background task complete\n",
        ]
        fake_proc = _FakeProc(sample, hold_open=False)

        ctrl = SyslogStreamController(
            popen_fn=lambda *args, **kwargs: fake_proc,
            max_lines=10,
        )
        ctrl.start(udid="UDID-001")
        time.sleep(0.05)
        ctrl.stop()

        all_lines = ctrl.get_lines()
        self.assertEqual(len(all_lines), 3)

        filtered = ctrl.get_lines("springboard")
        self.assertEqual(len(filtered), 2)

        case_filtered = ctrl.get_lines("SpringBoard", case_sensitive=True)
        self.assertEqual(len(case_filtered), 2)

        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = ctrl.save_to_file(Path(tmpdir) / "syslog.txt", filter_text="mediaserverd")
            content = out_file.read_text(encoding="utf-8")
            self.assertIn("Audio route changed", content)
            self.assertNotIn("SpringBoard", content)

    def test_pause_and_clear(self) -> None:
        fake_proc = _FakeProc(["line 1\n", "line 2\n"], hold_open=True)
        ctrl = SyslogStreamController(popen_fn=lambda *args, **kwargs: fake_proc)
        ctrl.set_paused(True)
        self.assertTrue(ctrl.is_paused)
        ctrl.start()
        time.sleep(0.05)
        self.assertEqual(ctrl.get_lines(), [])
        ctrl.set_paused(False)
        ctrl.clear()
        self.assertEqual(ctrl.get_lines(), [])
        ctrl.stop()


if __name__ == "__main__":
    unittest.main()
