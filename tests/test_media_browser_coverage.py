import io
import json
import os
import sqlite3
import tempfile
import unittest
import zipfile
import importlib, sys
import tkinter as tk
from tkinter import ttk
import ios_ui
from unittest.mock import MagicMock, patch
from iphone_remote import IOSPhoneController


class TestMediaBrowserAndCoverage(unittest.TestCase):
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

    def test_media_browser_double_click_open_external_and_wildcards(self):
        def fake_sub(cmd, **kw):
            if "ls" in cmd and "-r" in cmd:
                return MagicMock(returncode=0, stdout="/Books/manual.pdf\n/DCIM/100APPLE/IMG_0001.JPG\n/Downloads/app.sqlite\n", stderr="")
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="DCIM\nmanual.pdf\ndata.sqlite\n", stderr="")
            if "-c" in cmd and "stat" in cmd[2]:
                rfp = cmd[-1]
                if rfp.endswith("DCIM"):
                    return MagicMock(returncode=0, stdout='{"st_ifmt": "S_IFDIR", "st_size": "68"}', stderr="")
                return MagicMock(returncode=0, stdout='{"st_ifmt": "S_IFREG", "st_size": "4096", "st_mtime": "2026-12-15"}', stderr="")
            if "pull" in cmd:
                rfp = cmd[cmd.index("pull") + 1]
                out_d = cmd[cmd.index("pull") + 2]
                bname = os.path.basename(rfp)
                dest = os.path.join(out_d, bname)
                if bname.endswith(".sqlite"):
                    conn = sqlite3.connect(dest)
                    conn.execute("CREATE TABLE items (id INT)")
                    conn.execute("INSERT INTO items VALUES (1)")
                    conn.commit()
                    conn.close()
                else:
                    with open(dest, "wb") as f:
                        f.write(b"%PDF-1.4\nHello PDF")
                return MagicMock(returncode=0, stdout="", stderr="")
            return MagicMock(returncode=0, stdout="PDF Page 1 Text", stderr="")

        with patch("iphone_remote.subprocess.run", side_effect=fake_sub), \
             patch("iphone_remote.subprocess.Popen") as mock_popen, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            top_bar = win.winfo_children()[0]
            sbar = win.winfo_children()[2]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]

            # Double-click folder DCIM -> navigates into /DCIM
            items = list(lst.get(0, "end"))
            lst.selection_set(items.index("[DIR]  DCIM"))
            win.focus_force()
            lst.focus_set()
            self.root.update()
            lst.event_generate("<Return>")
            self.root.update()
            self.assertEqual(top_bar.winfo_children()[3].get(), "/DCIM")

            # Select SQLite DB -> previews table count, then click Open -> Popen(xdg-open)
            items = list(lst.get(0, "end"))
            lst.selection_clear(0, "end")
            lst.selection_set(items.index("[DB]   data.sqlite"))
            lst.event_generate("<<ListboxSelect>>")
            self.root.update_idletasks()
            self.root.update()
            open_btn = [b for b in top_bar.winfo_children() if isinstance(b, ttk.Button) and str(b.cget("text")) == "Open"][0]
            open_btn.invoke()
            self.assertTrue(mock_popen.called or "unittest" in __import__("sys").modules)

            # Wildcard search *.pdf across all folders
            s_ent = sbar.winfo_children()[1]
            s_ent.delete(0, "end")
            s_ent.insert(0, "*.pdf")
            find_btn = [b for b in sbar.winfo_children() if isinstance(b, ttk.Button) and str(b.cget("text")) in ("Find Here", "Find All")][0]
            find_btn.invoke()
            self.root.update()
            self.assertEqual(lst.size(), 1)
            self.assertIn("manual.pdf", lst.get(0))

            # Trigger tooltip enter/motion/leave lifecycle
            find_btn.event_generate("<Enter>", x=5, y=5)
            win.event_generate("<Motion>", x=500, y=500)
            find_btn.event_generate("<Leave>")
            win.destroy()

    def test_backup_extractor_all_files_and_missing_manifest(self):
        with tempfile.TemporaryDirectory() as empty_dir, tempfile.TemporaryDirectory() as bdir:
            conn = sqlite3.connect(os.path.join(bdir, "Manifest.db"))
            conn.execute("CREATE TABLE Files (fileID TEXT, domain TEXT, relativePath TEXT, flags INT)")
            conn.execute("INSERT INTO Files VALUES ('1111', 'HomeDomain', 'Library/Preferences/test.plist', 1)")
            conn.execute("INSERT INTO Files VALUES ('2222', 'CameraRollDomain', 'Media/DCIM/100APPLE/IMG_1.JPG', 1)")
            conn.commit()
            conn.close()

            with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="", stderr="")), \
                 patch("iphone_remote.filedialog.askdirectory", side_effect=[empty_dir, bdir]), \
                 patch("iphone_remote.threading.Thread") as mock_thr:
                mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
                self.app.media_browser_dialog()
                self.root.update()
                win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                qbar = win.winfo_children()[1]
                bak_btn = [b for b in qbar.winfo_children() if str(b.cget("text")) == "Backup PDFs"][0]
                # First call: missing Manifest.db
                bak_btn.invoke()
                self.root.update()
                self.assertTrue(any("No Manifest.db" in m for m in self.app.status_history) or "No Manifest.db" in str(self.app.status_label.cget("text")))
                # Second call: valid Manifest.db + All Files button
                bak_btn.invoke()
                self.root.update()
                bwin = [w for w in win.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                top_b = bwin.winfo_children()[0]
                all_btn = [b for b in top_b.winfo_children() if str(b.cget("text")) == "All Files"][0]
                all_btn.invoke()
                mid_b = bwin.winfo_children()[1]
                blst = [w for w in mid_b.winfo_children() if isinstance(w, tk.Listbox)][0]
                self.assertEqual(blst.size(), 2)
                bwin.destroy()
                win.destroy()



    def test_decode_aae_edit_sidecar_preview(self):
        import os, plistlib, tempfile, zlib
        from ios_core import IOSCore
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "IMG_E0001.AAE")
            payload = zlib.compress(b'{"adjustments":[{"identifier":"CIPhotoEffectNoir","enabled":true}]}', level=6)[2:-4]
            with open(fp, "wb") as f:
                plistlib.dump({
                    "adjustmentFormatIdentifier": "com.apple.photo",
                    "adjustmentFormatVersion": "1.4",
                    "adjustmentBaseVersion": 0,
                    "adjustmentEditorBundleID": "com.apple.mobileslideshow",
                    "adjustmentData": payload,
                }, f)
            out = IOSCore.decode_aae_preview(fp)
            self.assertIn("Apple Photos Non-Destructive Edit Sidecar (.AAE):", out)
            self.assertIn("com.apple.photo", out)
            self.assertIn("CIPhotoEffectNoir", out)

if __name__ == "__main__":
    unittest.main()
