import json
import os
import subprocess
import tempfile
import threading
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

from ios_core import IOSCore
from iphone_remote import IOSPhoneController


class TestReliabilityAndSecurity(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        with patch("iphone_remote.IOSPhoneController.refresh_devices"), \
             patch("iphone_remote.IOSPhoneController.poll_telemetry"):
            self.app = IOSPhoneController(self.root)

    def tearDown(self):
        self.app.is_closing = True
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_wifi_ip_validation_edge_cases(self):
        self.assertTrue(IOSCore.is_wifi_ip_target("192.168.1.42"))
        self.assertTrue(IOSCore.is_wifi_ip_target("192.168.1.42 (Abbass-iPhone.local)"))
        self.assertTrue(IOSCore.is_wifi_ip_target("fe80::1"))
        self.assertFalse(IOSCore.is_wifi_ip_target(""))
        self.assertFalse(IOSCore.is_wifi_ip_target(None))
        self.assertFalse(IOSCore.is_wifi_ip_target("999.168.1.1"))
        self.assertFalse(IOSCore.is_wifi_ip_target("00008101-001D71123C2A001E"))
        self.assertFalse(IOSCore.is_wifi_ip_target("not-an-ip"))

    def test_push_payload_json_escaping(self):
        raw = IOSCore.build_push_payload_json('Alert "Test"', 'Line1\nLine2\\end', badge=3)
        parsed = json.loads(raw)
        self.assertEqual(parsed["aps"]["alert"]["title"], 'Alert "Test"')
        self.assertEqual(parsed["aps"]["alert"]["body"], "Line1\nLine2\\end")
        self.assertEqual(parsed["aps"]["badge"], 3)

    def test_validate_remote_afc_path_blocks_traversal(self):
        self.assertEqual(IOSCore.validate_remote_afc_path("DCIM/100APPLE/IMG_0001.JPG"), "/DCIM/100APPLE/IMG_0001.JPG")
        with self.assertRaises(ValueError):
            IOSCore.validate_remote_afc_path("")
        with self.assertRaises(ValueError):
            IOSCore.validate_remote_afc_path("/DCIM/../../etc/passwd")
        with self.assertRaises(ValueError):
            IOSCore.validate_remote_afc_path("/DCIM/bad\x00file")

    def test_atomic_config_save_and_error_reporting(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_file = os.path.join(td, "sub", "config.json")
            core = IOSCore(cfg_file=cfg_file)
            core.save_config({"theme": "light", "ui_lang": "ar"})
            self.assertTrue(os.path.isfile(cfg_file))
            self.assertEqual(core.load_config()["theme"], "light")
            self.assertEqual(core.load_config()["macros"], [])

            # A failed replacement must leave the last valid file intact.
            previous = open(cfg_file, encoding="utf-8").read()
            with patch("ios_core.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    core.save_config({"theme": "dark"})
            self.assertEqual(open(cfg_file, encoding="utf-8").read(), previous)
            self.assertEqual(core.load_config()["theme"], "light")

            with patch.object(self.app.core, "save_config", side_effect=OSError("disk full")):
                self.app.save_config()
                self.assertIn("Config save error: disk full", str(self.app.status_label.cget("text")))

    def test_run_command_timeout_and_missing_binary(self):
        with patch("ios_core.subprocess.run", side_effect=subprocess.TimeoutExpired(["cmd"], 5)):
            rc, out = IOSCore.run_command(["cmd"], timeout=5)
            self.assertEqual(rc, 124)
            self.assertIn("timed out", out)

        with patch("ios_core.subprocess.run", side_effect=FileNotFoundError()):
            rc, out = IOSCore.run_command(["nonexistent_tool"])
            self.assertEqual(rc, 127)
            self.assertIn("not found", out)

    def test_background_thread_ui_call_and_shutdown_cleanup(self):
        done = threading.Event()
        def _bg():
            self.app.update_status("Background safe update")
            done.set()
        t = threading.Thread(target=_bg)
        t.start()
        t.join(timeout=2)
        self.assertTrue(done.is_set())
        self.app.flush_ui_queue()
        self.assertEqual(str(self.app.status_label.cget("text")), "Background safe update")

        tmp_prev = tempfile.mkdtemp(prefix="ios_afc_prev_test_")
        self.app._temp_preview_dirs = [tmp_prev]
        fake_proc = MagicMock()
        self.app.syslog_proc = fake_proc
        self.app.on_close()
        self.assertTrue(self.app.is_closing)
        fake_proc.terminate.assert_called_once()
        self.assertFalse(os.path.exists(tmp_prev))


if __name__ == "__main__":
    unittest.main()
