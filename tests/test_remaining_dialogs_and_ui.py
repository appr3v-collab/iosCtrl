import importlib
import os
import tempfile
import unittest
import tkinter as tk
from tkinter import ttk
from unittest.mock import MagicMock, patch
import ios_ui
from iphone_remote import IOSPhoneController
from tests.test_helpers_and_dialogs_coverage import DummyMixinHarness

class TestRemainingDialogsAndUi(unittest.TestCase):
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

    def test_ios_ui_attach_helper_controls(self):
        parent = ttk.Frame(self.root)
        harness = DummyMixinHarness(self.root)
        self.assertIsNotNone(ios_ui.attach_wifi_sync_controls(harness, parent))
        self.assertIsNotNone(ios_ui.attach_device_info_controls(harness, parent))
        self.assertIsNotNone(ios_ui.attach_ifuse_browser_controls(harness, parent))
        self.assertIsNotNone(ios_ui.attach_backup_controls(harness, parent))
        self.assertFalse(ios_ui.attach_ipa_drop_target(harness, parent))
        fake_w = MagicMock()
        self.assertTrue(ios_ui.attach_ipa_drop_target(harness, fake_w))

    def test_toggle_theme_and_tunneld_start_stop(self):
        self.app.toggle_theme()
        fake_proc = MagicMock()
        fake_proc.poll.return_value = None
        states = iter([False, True, True, False])
        with patch("iphone_remote.IOSCore.is_tunneld_running", side_effect=lambda: next(states, False)), \
             patch("iphone_remote.subprocess.Popen", return_value=fake_proc), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))
            self.app.start_tunneld()
            self.app.start_tunneld()
            self.root.update()

    def test_web_inspector_profiles_pcap_and_ipa_drop(self):
        with tempfile.TemporaryDirectory() as td:
            prof_fp = os.path.join(td, "dev.mobileprovision")
            ipa_fp = os.path.join(td, "app.ipa")
            pcap_fp = os.path.join(td, "cap.pcap")
            for fp in (prof_fp, ipa_fp, pcap_fp):
                with open(fp, "wb") as f:
                    f.write(b"TEST")

            def fake_run(cmd, **kw):
                c_str = " ".join(str(x) for x in cmd)
                if "ideviceprovision" in c_str and "list" in c_str:
                    return MagicMock(returncode=0, stdout="11111111-2222-3333-4444-555555555555 - Dev Team Profile\n", stderr="")
                return MagicMock(returncode=0, stdout="Tab 1: https://apple.com", stderr="")

            with patch("iphone_remote.subprocess.run", side_effect=fake_run), \
                 patch("iphone_remote.subprocess.Popen", return_value=MagicMock()), \
                 patch("iphone_remote.filedialog.askopenfilename", return_value=prof_fp), \
                 patch("iphone_remote.messagebox.askyesno", return_value=True), \
                 patch("iphone_remote.threading.Thread") as mock_thr:
                mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))

                self.app.web_inspector_dialog()
                self.root.update()
                w_insp = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                bar_i = w_insp.winfo_children()[1]
                for b in bar_i.winfo_children():
                    if isinstance(b, ttk.Button):
                        b.invoke()
                self.root.update()
                w_insp.destroy()

                self.app.profiles_manager_dialog()
                self.root.update()
                w_prof = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                lst_p = w_prof.winfo_children()[0]
                if lst_p.size() > 0:
                    lst_p.selection_set(0)
                bar_p = w_prof.winfo_children()[1]
                for b in bar_p.winfo_children():
                    if isinstance(b, ttk.Button):
                        b.invoke()
                self.root.update()
                w_prof.destroy()

                self.app.toggle_pcap_capture()
                self.app.pcap_file = pcap_fp
                self.app.toggle_pcap_capture()
                self.app.on_ipa_drop(MagicMock(data="{" + ipa_fp + "}"))
                self.root.update()


    def test_toggle_english_arabic_ui_language(self):
        self.assertEqual(getattr(self.app, "ui_lang", "en"), "en")
        self.app.toggle_language()
        self.assertEqual(self.app.ui_lang, "ar")
        self.assertEqual(self.app.lang_btn_var.get(), "English")
        self.assertEqual(str(self.app.right_col.cget("text")), ios_ui._shape_ar("شاشة الآيفون المباشرة"))
        if getattr(self.app, "tooltips", []):
            self.assertEqual(self.app.tooltips[0].text, ios_ui.translate_tooltip(self.app.tooltips[0]._en_tip, "ar"))
        self.app.backup_device_dialog()
        import time; time.sleep(0.02); self.root.update()
        bwin = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
        grid_b = bwin.winfo_children()[0]
        btn0 = grid_b.winfo_children()[0]
        self.assertEqual(str(btn0.cget("text")), ios_ui._shape_ar("نسخ احتياطي كامل"))
        self.assertEqual(int(btn0.grid_info()["column"]), 1)
        bwin.destroy()
        self.app.toggle_language()
        self.assertEqual(self.app.ui_lang, "en")
        self.assertEqual(self.app.lang_btn_var.get(), ios_ui._shape_ar("العربية"))
        self.assertEqual(str(self.app.right_col.cget("text")), "Live iPhone Screen")

if __name__ == "__main__":
    unittest.main()
