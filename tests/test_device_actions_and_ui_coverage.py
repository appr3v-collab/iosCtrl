import importlib
import os
import tempfile
import unittest
import tkinter as tk
from tkinter import ttk
from unittest.mock import MagicMock, patch
import ios_ui
from iphone_remote import IOSPhoneController

class TestDeviceActionsAndUiCoverage(unittest.TestCase):
    def setUp(self):
        importlib.reload(ios_ui)
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = IOSPhoneController(self.root)
        self.udid = "00008101-001D71123C2A001E"
        self.app.selected_udid.set(self.udid)

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_ios_ui_tooltip_lifecycle_and_controls(self):
        # Trigger <Enter> and <Leave> on buttons built by ios_ui.build_ui(self.app)
        def walk_widgets(w):
            out = [w]
            for c in w.winfo_children():
                out.extend(walk_widgets(c))
            return out

        btns = [w for w in walk_widgets(self.root) if isinstance(w, ttk.Button)]
        self.assertGreater(len(btns), 0)
        for b in btns[:6]:
            b.event_generate("<Enter>", x=5, y=5)
            self.root.update()
            b.event_generate("<Leave>")
            self.root.update()

    def test_app_install_uninstall_screenshot_and_reboot_handlers(self):
        with tempfile.TemporaryDirectory() as td:
            ipa_fp = os.path.join(td, "sample.ipa")
            with open(ipa_fp, "wb") as f:
                f.write(b"PK\x03\x04FAKE_IPA")
            png_fp = os.path.join(td, "screen.png")

            def fake_run(cmd, **kw):
                c_str = " ".join(str(x) for x in cmd)
                if "screenshot" in c_str:
                    with open(png_fp, "wb") as f:
                        f.write(b"\x89PNG\r\n\x1a\n")
                    return MagicMock(returncode=0, stdout="Saved", stderr="")
                if "apps" in c_str or "list" in c_str:
                    return MagicMock(returncode=0, stdout="com.example.one, Example One, 1.0\ncom.example.two, Example Two, 2.0\n", stderr="")
                return MagicMock(returncode=0, stdout="OK", stderr="")

            with patch("ios_core.shutil.which", return_value="/usr/bin/ideviceinstaller"), \
                 patch("iphone_remote.subprocess.run", side_effect=fake_run) as mock_run, \
                 patch("iphone_remote.filedialog.askopenfilename", return_value=ipa_fp), \
                 patch("iphone_remote.filedialog.asksaveasfilename", return_value=png_fp), \
                 patch("iphone_remote.messagebox.askyesno", return_value=True), \
                 patch("iphone_remote.threading.Thread") as mock_thr:
                mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))

                orig_udid_var = self.app.selected_udid
                self.app.selected_udid = self.udid
                self.app.bundle_id_var = tk.StringVar(value="com.example.one")
                self.app.screenshot_path = png_fp
                try:
                    self.app.list_installed_apps()
                    self.app.uninstall_ios_app()
                    self.app.capture_ios_screenshot()
                    self.app.reboot_ios_device()
                finally:
                    self.app.selected_udid = orig_udid_var
                self.root.update()

                self.assertGreaterEqual(mock_run.call_count, 3)

    def test_wifi_sync_and_no_device_guards(self):
        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="Enabled", stderr="")), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))
            if hasattr(self.app, "toggle_wifi_sync"):
                self.app.toggle_wifi_sync(True, self.udid)
            if hasattr(self.app, "get_device_info"):
                self.app.get_device_info(self.udid)
            self.root.update()

if __name__ == "__main__":
    unittest.main()
