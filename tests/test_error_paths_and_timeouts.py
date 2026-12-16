import importlib
import os
import subprocess
import tempfile
import unittest
import tkinter as tk
from unittest.mock import MagicMock, patch
import ios_ui
from iphone_remote import IOSPhoneController

class TestErrorPathsAndTimeouts(unittest.TestCase):
    def setUp(self):
        importlib.reload(ios_ui)
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = IOSPhoneController(self.root)
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_missing_binaries_and_timeout_handling(self):
        with patch("iphone_remote.IOSCore.is_tunneld_running", return_value=False), \
             patch("iphone_remote.subprocess.Popen", side_effect=FileNotFoundError("missing binary")), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))
            self.app.start_tunneld()
            self.app.start_syslog()
            self.root.update()
            self.assertIn("Error", str(self.app.status_label.cget("text")))

        with patch("iphone_remote.subprocess.run", side_effect=subprocess.TimeoutExpired(cmd=["pymobiledevice3"], timeout=5)), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))
            self.app.run_ios_tool("ideviceinfo", [], timeout=5)
            self.root.update()
            self.assertIn("timed out", str(self.app.status_label.cget("text")))

    def test_corrupted_files_and_afc_error_recovery(self):
        def fake_afc(cmd, **kw):
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="broken.plist\nbroken.sqlite\nbroken.dng\n", stderr="")
            if "-c" in cmd:
                return MagicMock(returncode=1, stdout="", stderr="AFC_E_OBJECT_NOT_FOUND")
            if "pull" in cmd:
                out_d = cmd[cmd.index("pull") + 2]
                for fn in ("broken.plist", "broken.sqlite", "broken.dng"):
                    with open(os.path.join(out_d, fn), "wb") as f:
                        f.write(b"NOT_VALID_FILE_BYTES_12345")
                return MagicMock(returncode=0, stdout="", stderr="")
            return MagicMock(returncode=1, stdout="", stderr="Error")

        with patch("iphone_remote.subprocess.run", side_effect=fake_afc), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]
            for idx in range(lst.size()):
                lst.selection_clear(0, "end")
                lst.selection_set(idx)
                lst.event_generate("<<ListboxSelect>>")
                self.root.update_idletasks()
                self.root.update()
            win.destroy()


    def test_windows_pymobiledevice3_fallback_mapping(self):
        from ios_core import IOSCore
        udid = "00008101-001D71123C2A001E"
        self.assertIn("lockdown", IOSCore.map_tool_to_pymobiledevice3("idevicepair", ["pair"], udid=udid))
        self.assertIn("wifi-connections", IOSCore.map_tool_to_pymobiledevice3("idevicepair", ["wifi", "on"], udid=udid))
        self.assertIn("info", IOSCore.map_tool_to_pymobiledevice3("ideviceinfo", [], udid=udid))
        self.assertIn("apps", IOSCore.map_tool_to_pymobiledevice3("ideviceinstaller", ["list"], udid=udid))
        self.assertIn("battery", IOSCore.map_tool_to_pymobiledevice3("idevicediagnostics", ["diagnostics"], udid=udid))
        self.assertIn("backup2", IOSCore.map_tool_to_pymobiledevice3("idevicebackup2", ["backup", "out"], udid=udid))
        with patch("ios_core.shutil.which", return_value=None),              patch("ios_core.subprocess.run", return_value=MagicMock(returncode=0, stdout="SUCCESS", stderr="")) as mock_r:
            rc, out = IOSCore.run_sync("idevicepair", ["pair"], udid=udid)
            self.assertEqual(rc, 0)
            self.assertEqual(out, "SUCCESS")
            self.assertIn("pymobiledevice3", " ".join(mock_r.call_args[0][0]))


    def test_windows_pair_and_refresh_devices_without_libimobiledevice(self):
        self.app.selected_udid.set("00008101-001D71123C2A001E")
        with patch("iphone_remote.shutil.which", return_value=None),              patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout='[{"UniqueDeviceID": "00008101-001D71123C2A001E"}]', stderr="")) as mock_run,              patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))
            self.app.pair_device()
            self.app.refresh_devices()
            self.root.update()
            ran_cmds = [" ".join(str(x) for x in c[0][0]) for c in mock_run.call_args_list]
            self.assertTrue(any("lockdown" in c and "pair" in c for c in ran_cmds))

if __name__ == "__main__":
    unittest.main()
