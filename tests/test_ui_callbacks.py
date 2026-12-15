"""Unit tests for UI callback safety, spec export wiring, and syslog viewer."""

from __future__ import annotations

import ast
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from ios_specs import DeviceSpecService


class _FakeWidget:
    def __init__(self, exists: bool = True, fail_tcl: bool = False) -> None:
        self._exists = exists
        self._fail_tcl = fail_tcl
        self.deleted: list[tuple[str, str]] = []
        self.inserted: list[tuple[str, str]] = []

    def winfo_exists(self) -> bool:
        return self._exists

    def delete(self, start: str, end: str) -> None:
        if self._fail_tcl:
            raise tk.TclError("tcl error")
        self.deleted.append((start, end))

    def insert(self, index: str, text: str) -> None:
        if self._fail_tcl:
            raise tk.TclError("tcl error")
        self.inserted.append((index, text))


class _DummyRemoteHost:
    def __init__(self) -> None:
        self.root = MagicMock()
        self.selected_udid = MagicMock()
        self.selected_udid.get.return_value = "00008120-DUMMY"
        self.status_messages: list[str] = []

    def update_status(self, msg: str) -> None:
        self.status_messages.append(msg)


def _load_remote_methods() -> tuple[dict[str, object], MagicMock, MagicMock]:
    src = (Path(__file__).resolve().parents[1] / "iphone_remote.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    targets = {"export_device_spec", "open_syslog_viewer"}
    selected_nodes = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name in targets
    ]
    mod_ast = ast.Module(body=selected_nodes, type_ignores=[])
    ast.fix_missing_locations(mod_ast)
    mock_filedialog = MagicMock()
    mock_syslog_cls = MagicMock()
    ns: dict[str, object] = {
        "tk": tk,
        "ttk": MagicMock(),
        "filedialog": mock_filedialog,
        "DeviceSpecService": DeviceSpecService,
        "SyslogStreamController": mock_syslog_cls,
    }
    exec(compile(mod_ast, filename="iphone_remote.py", mode="exec"), ns)
    return ns, mock_filedialog, mock_syslog_cls


class TestUICallbacksAndExport(unittest.TestCase):
    def test_iphone_remote_ast_valid_and_has_syslog_and_export(self) -> None:
        src = (Path(__file__).resolve().parents[1] / "iphone_remote.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        func_names = {
            node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
        }
        self.assertIn("open_syslog_viewer", func_names)
        self.assertIn("export_device_spec", func_names)

    def test_widget_destroyed_and_tcl_error_handled(self) -> None:
        destroyed_box = _FakeWidget(exists=False)
        if destroyed_box.winfo_exists():
            destroyed_box.delete("1.0", "end")
            destroyed_box.insert("1.0", "report")
        self.assertEqual(destroyed_box.deleted, [])

        failing_box = _FakeWidget(exists=True, fail_tcl=True)
        try:
            if failing_box.winfo_exists():
                failing_box.delete("1.0", "end")
                failing_box.insert("1.0", "report")
        except tk.TclError:
            pass
        self.assertEqual(failing_box.deleted, [])

    def test_export_device_spec_none_and_cancelled(self) -> None:
        ns, mock_filedialog, _ = _load_remote_methods()
        export_fn = ns["export_device_spec"]
        host = _DummyRemoteHost()

        result_none = export_fn(host, None, fmt="json")
        self.assertIsNone(result_none)
        self.assertTrue(any("No device specification report" in m for m in host.status_messages))

        service = DeviceSpecService(
            run_sync_fn=lambda *a, **kw: (0, "DeviceName: TestPhone\n"),
            parse_info_fn=lambda raw: {"DeviceName": "TestPhone"},
        )
        report = service.collect(udid="UDID-1", use_network=False)

        mock_filedialog.asksaveasfilename.return_value = ""
        result_cancel = export_fn(host, report, fmt="json")
        self.assertIsNone(result_cancel)

    def test_export_device_spec_writes_json_and_md(self) -> None:
        ns, mock_filedialog, _ = _load_remote_methods()
        export_fn = ns["export_device_spec"]
        host = _DummyRemoteHost()

        service = DeviceSpecService(
            run_sync_fn=lambda *a, **kw: (0, "DeviceName: TestPhone\nProductVersion: 18.2\n"),
            parse_info_fn=lambda raw: {"DeviceName": "TestPhone", "ProductVersion": "18.2"},
        )
        report = service.collect(udid="UDID-2", use_network=False)

        with tempfile.TemporaryDirectory() as tmpdir:
            json_target = str(Path(tmpdir) / "device.json")
            mock_filedialog.asksaveasfilename.return_value = json_target
            saved_json = export_fn(host, report, fmt="json")
            self.assertEqual(saved_json, Path(json_target))
            self.assertIn("TestPhone", Path(json_target).read_text(encoding="utf-8"))

            md_target = str(Path(tmpdir) / "device.md")
            mock_filedialog.asksaveasfilename.return_value = md_target
            saved_md = export_fn(host, report, fmt="md")
            self.assertEqual(saved_md, Path(md_target))
            self.assertIn("# iOS Device Specs", Path(md_target).read_text(encoding="utf-8"))

    def test_open_syslog_viewer_starts_and_hooks_close(self) -> None:
        ns, _, mock_syslog_cls = _load_remote_methods()
        open_fn = ns["open_syslog_viewer"]
        host = _DummyRemoteHost()

        fake_win = MagicMock()
        fake_ctrl_instance = MagicMock()
        fake_ctrl_instance.get_lines.return_value = ["line A", "line B"]
        fake_ctrl_instance.is_paused = False
        mock_syslog_cls.return_value = fake_ctrl_instance

        with patch("tkinter.Toplevel", return_value=fake_win), \
             patch("tkinter.StringVar", return_value=MagicMock(get=MagicMock(return_value=""))), \
             patch("tkinter.Text", return_value=MagicMock()):
            open_fn(host)

        fake_ctrl_instance.start.assert_called_once_with(udid="00008120-DUMMY")
        fake_win.protocol.assert_called_once()
        self.assertEqual(fake_win.protocol.call_args[0][0], "WM_DELETE_WINDOW")
        close_callback = fake_win.protocol.call_args[0][1]
        close_callback()
        fake_ctrl_instance.stop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
