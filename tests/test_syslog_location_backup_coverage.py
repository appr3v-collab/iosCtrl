import importlib
import os
import tempfile
import unittest
import tkinter as tk
from tkinter import ttk
from unittest.mock import MagicMock, patch
import ios_ui
from iphone_remote import IOSPhoneController

class TestSyslogLocationBackupCoverage(unittest.TestCase):
    def setUp(self):
        importlib.reload(ios_ui)
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = IOSPhoneController(self.root)
        self.app.selected_udid.set("00008101-001D71123C2A001E")

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_syslog_stream_usb_and_wifi_ip(self):
        fake_proc = MagicMock()
        fake_proc.stdout = iter(["SpringBoard[99]: Booted\n", "kernel: ok\n"])
        with patch("iphone_remote.subprocess.Popen", return_value=fake_proc), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))
            self.app.start_syslog()
            self.app.stop_syslog()
            self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
            fake_proc.stdout = iter(["SpringBoard[100]: WiFiLog\n"])
            self.app.start_syslog()
            self.app.stop_syslog()
            for i in range(405):
                self.app.append_syslog(f"line {i}\n")
            self.root.update()

    def test_simulate_location_and_backup_dialogs(self):
        with tempfile.TemporaryDirectory() as td:
            gpx_fp = os.path.join(td, "route.gpx")
            with open(gpx_fp, "w", encoding="utf-8") as f:
                f.write("<gpx></gpx>")

            with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="", stderr="")), \
                 patch("iphone_remote.subprocess.Popen", return_value=MagicMock()), \
                 patch("iphone_remote.filedialog.askopenfilename", return_value=gpx_fp), \
                 patch("iphone_remote.filedialog.askdirectory", return_value=td), \
                 patch("iphone_remote.messagebox.askyesno", return_value=True), \
                 patch("iphone_remote.simpledialog.askstring", return_value="secret123"), \
                 patch("iphone_remote.threading.Thread") as mock_thr:
                mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))

                # 1. GPS Location Spoofer dialog
                self.app.simulate_location_dialog()
                self.root.update()
                w_gps = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                btns_g = w_gps.winfo_children()[1]
                for b in btns_g.winfo_children():
                    if isinstance(b, ttk.Button):
                        b.invoke()
                w_gps.destroy()

                # 2. Backup, Encryption & Restore Manager dialog
                self.app.backup_device_dialog()
                self.root.update()
                w_bak = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                grid_b = w_bak.winfo_children()[0]
                for b in grid_b.winfo_children():
                    if isinstance(b, ttk.Button):
                        b.invoke()
                w_bak.destroy()

                # 3. Export Full Audit Bundle over Wi-Fi IP
                self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
                self.app.export_full_audit_bundle()
                self.root.update()

if __name__ == "__main__":
    unittest.main()
