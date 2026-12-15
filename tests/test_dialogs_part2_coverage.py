import importlib
import os
import tempfile
import unittest
import tkinter as tk
from tkinter import ttk
from unittest.mock import MagicMock, patch
import ios_ui
from iphone_remote import IOSPhoneController

class TestDialogsPart2Coverage(unittest.TestCase):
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

    def test_accessibility_and_network_conditioner_dialogs(self):
        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="", stderr="")), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))

            # 1. Accessibility & Appearance Overrides dialog
            self.app.accessibility_dialog()
            self.root.update()
            w_acc = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            grid = w_acc.winfo_children()[0]
            for b in grid.winfo_children()[:3]:
                if isinstance(b, ttk.Button):
                    b.invoke()
            w_acc.destroy()

            # 2. Network Link Conditioner dialog
            self.app.network_conditioner_dialog()
            self.root.update()
            w_nc = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            btns = w_nc.winfo_children()[1]
            for b in btns.winfo_children():
                if isinstance(b, ttk.Button):
                    b.invoke()
            w_nc.destroy()
            self.root.update()

    def test_apps_management_mdm_and_icon_extraction(self):
        with tempfile.TemporaryDirectory() as td:
            ipa_fp = os.path.join(td, "demo.ipa")
            with open(ipa_fp, "wb") as f:
                f.write(b"PK\x03\x04")

            def fake_run(cmd, **kw):
                c_str = " ".join(str(x) for x in cmd)
                if "apps" in c_str and "list" in c_str:
                    return MagicMock(returncode=0, stdout='{"com.example.demo": {"CFBundleDisplayName": "Demo", "ApplicationType": "User"}}', stderr="")
                if "springboard" in c_str and "icon" in c_str:
                    with open(cmd[-1], "wb") as f:
                        f.write(b"\x89PNG\r\n\x1a\n")
                    return MagicMock(returncode=0, stdout="", stderr="")
                if "ideviceinfo" in c_str:
                    return MagicMock(returncode=0, stdout="ActivationState: Activated\n", stderr="")
                return MagicMock(returncode=0, stdout="Launched", stderr="")

            with patch("iphone_remote.subprocess.run", side_effect=fake_run), \
                 patch("iphone_remote.filedialog.askopenfilename", return_value=ipa_fp), \
                 patch("iphone_remote.messagebox.askyesno", return_value=True), \
                 patch("iphone_remote.threading.Thread") as mock_thr:
                mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))

                self.app.check_activation_mdm()
                self.app.load_apps()
                self.root.update()
                self.app.selected_app.set("com.example.demo (Demo)")
                self.app.filter_apps()
                self.app.install_ipa_dialog()
                self.app.extract_app_icon()
                icon_out = os.path.join(os.getcwd(), "com.example.demo_icon.png")
                if os.path.exists(icon_out):
                    os.remove(icon_out)
                self.app.launch_or_kill_app("launch")
                self.app.launch_or_kill_app("kill")
                self.app.uninstall_app()
                self.root.update()

    def test_iproxy_and_crash_logs_viewer_dialogs(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "sample.ips"), "w", encoding="utf-8") as f:
                f.write('{"bug_type":"210","os_version":"iPhone OS 18.2"}')
            fake_proc = MagicMock(pid=4321)
            with patch("iphone_remote.subprocess.Popen", return_value=fake_proc):
                # 1. iproxy dialog
                self.app.iproxy_dialog()
                self.root.update()
                w_ip = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                row = w_ip.winfo_children()[0]
                fwd_btn = [b for b in row.winfo_children() if isinstance(b, ttk.Button)][0]
                fwd_btn.invoke()
                w_ip.destroy()

                # 2. crash logs viewer dialog
                self.app.crash_logs_viewer_dialog(td)
                self.root.update()
                w_cr = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                pane = w_cr.winfo_children()[0]
                lst = pane.winfo_children()[0]
                self.assertEqual(lst.size(), 1)
                lst.selection_set(0)
                lst.event_generate("<<ListboxSelect>>")
                self.root.update()
                w_cr.destroy()

if __name__ == "__main__":
    unittest.main()
