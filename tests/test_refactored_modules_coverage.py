import os
import plistlib
import tempfile
import tkinter as tk
import unittest
import zlib
from unittest.mock import MagicMock, patch

from ios_core import IOSCore
from iphone_remote import IOSPhoneController


class TestRefactoredModulesCoverage(unittest.TestCase):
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

    def test_wifi_pymobiledevice3_mapper_all_tools(self):
        base = ["/usr/bin/pymobiledevice3"]
        ip = "192.168.3.120"
        self.assertIn("info", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "ideviceinfo", [], ip))
        self.assertIn("com.apple.mobile.battery", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "ideviceinfo", ["-q", "com.apple.mobile.battery"], ip))
        self.assertIn("apps", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "ideviceinstaller", ["list"], ip))
        self.assertIn("install", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "ideviceinstaller", ["install", "a.ipa"], ip))
        self.assertIn("uninstall", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "ideviceinstaller", ["uninstall", "com.x"], ip))
        self.assertIn("battery", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "idevicediagnostics", ["diagnostics"], ip))
        self.assertIn("restart", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "idevicediagnostics", ["restart"], ip))
        self.assertIn("screenshot", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "idevicescreenshot", ["out.png"], ip))
        self.assertIn("crash", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "idevicecrashreport", ["out_dir"], ip))
        self.assertIn("backup2", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "idevicebackup2", ["backup", "bdir"], ip))
        self.assertIn("DeviceName", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "idevicename", ["MyPhone"], ip))
        self.assertIn("provision", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "ideviceprovision", ["list"], ip))
        self.assertIsNone(IOSCore.map_tool_to_wifi_pymobiledevice3(base, "unknown_tool", [], ip))

    def test_run_pymobiledevice3_inproc_and_aae_variants(self):
        fake_main = MagicMock(side_effect=lambda: print("INPROC_OK"))
        with patch.dict("sys.modules", {"pymobiledevice3.__main__": MagicMock(main=fake_main)}):
            rc, out = IOSCore.run_pymobiledevice3_inproc(["lockdown", "info"])
            self.assertEqual(rc, 0)
            self.assertIn("INPROC_OK", out)

        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "IMG_E9999.AAE")
            with open(fp, "wb") as f:
                plistlib.dump({
                    "adjustmentFormatIdentifier": "com.apple.photo",
                    "adjustmentData": b"raw_non_zlib_bytes",
                    "extraFlag": True,
                }, f)
            txt = IOSCore.decode_aae_preview(fp)
            self.assertIn("Adjustment Data:", txt)
            self.assertIn("Additional Plist Keys:", txt)

    def test_backup_manifest_explorer_and_tooltips(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as td:
            sub = os.path.join(td, "00008101-backup")
            os.makedirs(sub)
            mdb = os.path.join(sub, "Manifest.db")
            conn = sqlite3.connect(mdb)
            conn.execute("CREATE TABLE Files (fileID TEXT, domain TEXT, relativePath TEXT, flags INT)")
            fid = "aabbccddeeff00112233445566778899"
            conn.execute("INSERT INTO Files VALUES (?, ?, ?, 1)", (fid, "AppDomain-com.apple.DocumentsApp", "Documents/report.pdf"))
            conn.commit()
            conn.close()
            os.makedirs(os.path.join(sub, fid[:2]))
            open(os.path.join(sub, fid[:2], fid), "wb").write(b"%PDF-1.4")

            out_dir = os.path.join(td, "extracted")
            os.makedirs(out_dir)
            with patch("iphone_remote.filedialog.askdirectory", side_effect=[td, out_dir]):
                self.app._open_backup_manifest_explorer(self.root)
                self.root.update()
                bwin = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                blst = [w for w in bwin.winfo_children()[1].winfo_children() if isinstance(w, tk.Listbox)][0]
                self.assertEqual(blst.size(), 1)
                blst.selection_set(0)
                extract_btn = [b for b in bwin.winfo_children()[0].winfo_children() if hasattr(b, "cget") and str(b.cget("text")) == "Extract"][0]
                extract_btn.invoke()
                self.assertTrue(os.path.exists(os.path.join(out_dir, "report.pdf")))
                bwin.destroy()


    def test_media_browser_after_load_apps_tuples(self):
        self.app.all_apps = [("com.example.demo", "Demo App", "1.0"), ("com.apple.mobilesafari", "Safari", "17.0")]
        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="DCIM\nDownloads\n", stderr="")),              patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))
            self.app.media_browser_dialog()
            self.root.update()
            mb_win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            self.assertGreater(len(mb_win.winfo_children()), 2)
            mb_win.destroy()

    def test_media_browser_after_load_apps_tuples_dicts_and_all_apps_scan(self):
        self.app.all_apps = [
            ("com.example.tupleapp", "Tuple App", "1.0"),
            {"CFBundleIdentifier": "com.example.dictapp", "CFBundleDisplayName": "Dict App"},
            "com.example.strapp",
            ("com.apple.mobilesafari", "Safari", "17.0"),
        ]
        def _fake_run(cmd, *args, **kwargs):
            cmd_s = " ".join(str(x) for x in cmd)
            if "apps" in cmd_s and "afc" in cmd_s:
                return MagicMock(returncode=0, stdout="/Documents/notes.pdf\n", stderr="")
            return MagicMock(returncode=0, stdout="DCIM\nDownloads\n", stderr="")

        with patch("iphone_remote.subprocess.run", side_effect=_fake_run),              patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))
            self.app.media_browser_dialog()
            self.root.update()
            mb_win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            # Verify Scope combobox includes tuple, dict, and str user bundle IDs (excluding com.apple.*)
            top_bar = mb_win.winfo_children()[0]
            scope_cb = [w for w in top_bar.winfo_children() if isinstance(w, tk.ttk.Combobox)][0]
            vals = list(scope_cb.cget("values"))
            self.assertIn("com.example.tupleapp", vals)
            self.assertIn("com.example.dictapp", vals)
            self.assertIn("com.example.strapp", vals)
            self.assertNotIn("com.apple.mobilesafari", vals)

            # Trigger 'All Apps' scan using the mixed self.all_apps list
            sbar = mb_win.winfo_children()[2]
            all_apps_btn = [b for b in sbar.winfo_children() if hasattr(b, "cget") and str(b.cget("text")) == "All Apps"][0]
            all_apps_btn.invoke()
            self.root.update()
            mb_win.destroy()

    def test_cli_diagnostics_presets_and_key_domain_mapping(self):
        presets = getattr(self.app, "diag_presets", {})
        self.assertGreaterEqual(len(presets), 15)
        self.assertIn("Storage & Disk Usage", presets)
        self.assertIn("Developer Mode Status", presets)
        self.assertIn("Crash Reports List", presets)
        base = ["/usr/bin/pymobiledevice3"]
        self.assertIn("com.apple.disk_usage", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "ideviceinfo", ["-q", "com.apple.disk_usage"], "192.168.1.10"))
        self.assertIn("ProductVersion", IOSCore.map_tool_to_wifi_pymobiledevice3(base, "ideviceinfo", ["-k", "ProductVersion"], "192.168.1.10"))
        self.assertIn("ProductVersion", IOSCore.map_tool_to_pymobiledevice3("ideviceinfo", ["-k", "ProductVersion"], None))

if __name__ == "__main__":
    unittest.main()
