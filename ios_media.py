import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
import tkinter as tk
from tkinter import ttk
from ios_core import IOSCore
import ios_ui


def _ir():
    import iphone_remote as _m
    return _m


class _SubprocProxy:
    def __getattr__(self, name):
        return getattr(_ir().subprocess, name)


class _ThreadProxy:
    def __getattr__(self, name):
        return getattr(_ir().threading, name)


class _FiledialogProxy:
    def __getattr__(self, name):
        return getattr(_ir().filedialog, name)


class _MessageboxProxy:
    def __getattr__(self, name):
        return getattr(_ir().messagebox, name)


def _pym_base_cmd():
    return _ir()._pym_base_cmd()


subprocess = _SubprocProxy()
threading = _ThreadProxy()
filedialog = _FiledialogProxy()
messagebox = _MessageboxProxy()


class MediaBrowserMixin:
    """Universal iOS Media & File Browser (AFC / HouseArrest / Backup Extractor / Gallery)."""

    def media_browser_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS Universal Media & File Browser (AFC)")
        win.geometry("980x620")
        path_var = tk.StringVar(value="/")
        container_var = tk.StringVar(value="Media (/var/mobile/Media)")
        win._thumb_img = None

        top = ttk.Frame(win)
        top.pack(fill="x", padx=10, pady=(10, 4))
        ttk.Label(top, text="Scope:").pack(side="left", padx=(0, 4))
        loaded_bids = [b for b in getattr(self, "all_apps", []) if not b.startswith("com.apple.")]
        scope_cb = ttk.Combobox(top, textvariable=container_var, width=26, values=["Media (/var/mobile/Media)"] + sorted(loaded_bids))
        def _populate_scope_apps():
            pym_base, _ = _afc_base()
            py_exe = os.path.join(os.path.dirname(pym_base[0]), "python")
            if not os.path.exists(py_exe):
                py_exe = sys.executable
            udid = self.selected_udid.get()
            is_wifi = IOSCore.is_wifi_ip_target(udid)
            tgt = udid.split()[0] if is_wifi else (udid if udid and udid != "No iOS devices found" else "")
            code = "\n".join([
                "import asyncio, json, sys",
                "from pymobiledevice3.lockdown import create_using_usbmux, create_using_mobdev2",
                "from pymobiledevice3.services.installation_proxy import InstallationProxyService",
                "async def main():",
                "    ld = await create_using_mobdev2(sys.argv[2]) if sys.argv[1] == 'wifi' else await create_using_usbmux(serial=sys.argv[2] or None)",
                "    apps = await InstallationProxyService(ld).get_apps(application_type='User')",
                "    sharing = [b for b, info in apps.items() if info.get('UIFileSharingEnabled')]",
                "    others = [b for b in apps.keys() if b not in sharing]",
                "    print(json.dumps(sorted(sharing) + sorted(others)))",
                "asyncio.run(main())",
            ])
            res = subprocess.run([py_exe, "-c", code, "wifi" if is_wifi else "usb", tgt], capture_output=True, text=True, timeout=15)
            for ln in reversed((res.stdout or "").splitlines()):
                if ln.strip().startswith("["):
                    try:
                        bids = json.loads(ln.strip())
                        if bids and win.winfo_exists():
                            self.all_apps = bids
                            self.root.after(0, lambda b=bids: scope_cb.configure(values=["Media (/var/mobile/Media)"] + b))
                        break
                    except Exception:
                        pass
        scope_cb.pack(side="left", padx=(0, 6))
        ttk.Label(top, text="Path:").pack(side="left", padx=(0, 4))
        path_ent = ttk.Entry(top, textvariable=path_var)
        path_ent.pack(side="left", fill="x", expand=True, padx=4)
        path_ent.bind("<Return>", lambda e: list_dir())

        qbar = ttk.Frame(win)
        qbar.pack(fill="x", padx=10, pady=(0, 4))
        for qpath in ("/", "/DCIM", "/Downloads", "/Books", "/Photos", "/Documents"):
            ttk.Button(qbar, text=qpath, width=9, command=lambda qp=qpath: list_dir(qp)).pack(side="left", padx=2)
        ttk.Button(qbar, text="Backup PDFs", width=11, command=lambda: open_backup_extractor()).pack(side="right", padx=2)
        ttk.Button(qbar, text="Files App", width=9, command=lambda: (container_var.set("com.apple.DocumentsApp"), list_dir("/"))).pack(side="right", padx=2)
        ttk.Button(qbar, text="Media Root", width=10, command=lambda: (container_var.set("Media (/var/mobile/Media)"), list_dir("/"))).pack(side="right", padx=2)

        sbar = ttk.Frame(win)
        sbar.pack(fill="x", padx=10, pady=(0, 6))
        search_var = tk.StringVar()
        type_var = tk.StringVar(value="All Types")
        ttk.Label(sbar, text="Search All:").pack(side="left", padx=(0, 4))
        s_ent = ttk.Entry(sbar, textvariable=search_var)
        s_ent.pack(side="left", fill="x", expand=True, padx=4)
        sort_var = tk.StringVar(value="Folders First")
        ttk.Combobox(sbar, textvariable=type_var, width=11, state="readonly", values=[
            "All Types", "Images", "Videos", "Audio", "Documents", "Databases", "Archives"
        ]).pack(side="left", padx=3)
        sort_cb = ttk.Combobox(sbar, textvariable=sort_var, width=13, state="readonly", values=[
            "Folders First", "Name A-Z", "Name Z-A", "File Type"
        ])
        sort_cb.pack(side="left", padx=3)
        win._cancel_search_ev = threading.Event()
        win._active_search_proc = None
        def _cancel_active_search():
            win._cancel_search_ev.set()
            if getattr(win, "_active_search_proc", None) is not None:
                try:
                    win._active_search_proc.terminate()
                except Exception:
                    pass
            win._list_req_id += 1
            cancel_search_btn.configure(state="disabled")
            self.update_status("Search cancelled by user.")
        ttk.Button(sbar, text="Find Here", width=9, command=lambda: search_all_folders()).pack(side="left", padx=2)
        ttk.Button(sbar, text="All Apps", width=8, command=lambda: search_all_app_containers()).pack(side="left", padx=2)
        cancel_search_btn = ttk.Button(sbar, text="Stop", width=6, state="disabled", command=_cancel_active_search)
        cancel_search_btn.pack(side="left", padx=2)
        ttk.Button(sbar, text="Gallery", width=8, command=lambda: open_gallery_view()).pack(side="right", padx=2)
        win.protocol("WM_DELETE_WINDOW", lambda: (win._cancel_search_ev.set(), win.destroy()))
        s_ent.bind("<Return>", lambda e: search_all_folders())
        sort_cb.bind("<<ComboboxSelected>>", lambda e: list_dir(path_var.get()))

        pane = ttk.PanedWindow(win, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=10, pady=4)

        left_f = ttk.Frame(pane)
        right_f = ttk.LabelFrame(pane, text="Live Thumbnail & File Preview")
        pane.add(left_f, weight=3)
        pane.add(right_f, weight=2)

        ysb = ttk.Scrollbar(left_f, orient="vertical")
        xsb = ttk.Scrollbar(left_f, orient="horizontal")
        lst = tk.Listbox(left_f, selectmode="extended", font=("DejaVu Sans Mono", 10), bg="#141414", fg="#f5f5f5", yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        ysb.config(command=lst.yview)
        xsb.config(command=lst.xview)
        ysb.pack(side="right", fill="y")
        xsb.pack(side="bottom", fill="x")
        lst.pack(side="left", fill="both", expand=True)

        thumb_lbl = ttk.Label(right_f, text="Select any photo or file to preview", anchor="center", justify="center")
        thumb_lbl.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        prev_txt_frame = ttk.Frame(thumb_lbl)
        prev_txt_sb = ttk.Scrollbar(prev_txt_frame, orient="vertical")
        prev_txt_box = tk.Text(prev_txt_frame, wrap="word", font=("DejaVu Sans Mono", 9), bg="#141414", fg="#f5f5f5", relief="flat", padx=8, pady=6, yscrollcommand=prev_txt_sb.set)
        prev_txt_sb.config(command=prev_txt_box.yview)
        prev_txt_sb.pack(side="right", fill="y")
        prev_txt_box.pack(side="left", fill="both", expand=True)

        def _show_thumb_mode():
            prev_txt_frame.pack_forget()

        def _show_text_preview(content):
            if not prev_txt_frame.winfo_ismapped():
                prev_txt_frame.pack(fill="both", expand=True)
            prev_txt_box.configure(state="normal")
            prev_txt_box.delete("1.0", "end")
            prev_txt_box.insert("1.0", content)
            prev_txt_box.configure(state="disabled")
            thumb_lbl.configure(image="", text=content)

        info_box = tk.Text(right_f, height=7, wrap="word", font=("DejaVu Sans Mono", 8), bg="#1e1e1e", fg="#a5d8ff", relief="flat", padx=8, pady=6)
        info_box.pack(fill="x", side="bottom", padx=8, pady=(0, 8))
        info_box.insert("1.0", "File Info: Select any item to inspect size & timestamps.")

        raw_names = []
        raw_paths = []

        def _afc_base():
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            if not os.path.exists(pym):
                pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
            udid = self.selected_udid.get()
            tail = ["--mobdev2-host", udid.split()[0]] if IOSCore.is_wifi_ip_target(udid) else (["--udid", udid] if (udid and udid != "No iOS devices found") else [])
            scope = (container_var.get() or "").strip()
            if scope and not scope.startswith("Media"):
                return _pym_base_cmd() + ["apps", "afc", scope], tail
            return _pym_base_cmd() + ["afc"], tail

        def _tag_entry(name):
            low = name.lower()
            if "." not in name:
                return f"[DIR]  {name}"
            if low.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif", ".dng")):
                return f"[IMG]  {name}"
            if low.endswith((".mov", ".mp4", ".m4v", ".avi")):
                return f"[VID]  {name}"
            if low.endswith((".mp3", ".m4a", ".wav", ".aac")):
                return f"[AUD]  {name}"
            if low.endswith((".sqlite", ".sqlite3", ".sqlitedb", ".db")):
                return f"[DB]   {name}"
            if low.endswith((".txt", ".json", ".plist", ".xml", ".log", ".csv", ".md", ".pdf")):
                return f"[DOC]  {name}"
            return f"[FILE] {name}"

        win._list_req_id = 0
        def _run_house_arrest_op(bid, op, remote_fp="/", local_fp=""):
            udid = self.selected_udid.get()
            is_wifi = IOSCore.is_wifi_ip_target(udid)
            tgt = udid.split()[0] if is_wifi else (udid if udid and udid != "No iOS devices found" else "")
            try:
                import asyncio, inspect
                from pymobiledevice3.lockdown import create_using_usbmux, create_using_tcp
                from pymobiledevice3.services.house_arrest import HouseArrestService
                async def _ha_main():
                    if is_wifi:
                        from pymobiledevice3.lockdown import create_using_mobdev2
                        ld = create_using_mobdev2(tgt)
                    else:
                        ld = create_using_usbmux(serial=tgt or None)
                    if inspect.isawaitable(ld):
                        ld = await ld
                    ha = await HouseArrestService.create(lockdown=ld, bundle_id=bid, documents_only=False)
                    try:
                        if op == "ls":
                            items = await ha.listdir(remote_fp)
                            return "\n".join(str(x) for x in items if str(x) not in (".", ".."))
                        if op == "walk":
                            out = []
                            stack = [remote_fp]
                            while stack:
                                d = stack.pop()
                                for it in await ha.listdir(d):
                                    if it in (".", ".."):
                                        continue
                                    fp = f"{d.rstrip('/')}/{it}" if d != "/" else f"/{it}"
                                    st = await ha.stat(fp)
                                    if str(st.get("st_ifmt", "")) == "S_IFDIR":
                                        stack.append(fp)
                                    else:
                                        out.append(fp)
                            return "\n".join(out)
                        if op == "pull":
                            await ha.pull(remote_fp, local_fp)
                            return "OK"
                        return ""
                    finally:
                        await ha.close()
                out_s = asyncio.run(_ha_main())
                return subprocess.CompletedProcess(["house_arrest", bid, op], 0, stdout=out_s, stderr="")
            except Exception as exc:
                return subprocess.CompletedProcess(["house_arrest", bid, op], 1, stdout="", stderr=str(exc))

        def list_dir(target=None):
            cur = (target or path_var.get() or "/").strip()
            if cur == "/Documents" and container_var.get().startswith("Media"):
                self.update_status("Select an app bundle ID in Scope first to browse its /Documents folder.")
                return
            if not cur.startswith("/"):
                cur = "/" + cur
            if len(cur) > 1:
                cur = cur.rstrip("/")
            path_var.set(cur)
            win._list_req_id += 1
            req_id = win._list_req_id
            def worker():
                import re
                pym, tail = _afc_base()
                scope_now = (container_var.get() or "").strip()
                res = _run_house_arrest_op(scope_now, "ls", cur) if (scope_now and not scope_now.startswith("Media")) else subprocess.run(pym + ["ls", cur] + tail, capture_output=True, text=True, timeout=12)
                ansi_re = re.compile(chr(27) + r"\[[0-9;]*m")
                entries = []
                raw_ls_out = (res.stdout or "").strip()
                if raw_ls_out.startswith("["):
                    try:
                        entries = [str(x) for x in json.loads(raw_ls_out) if str(x) not in (".", "..")]
                    except Exception:
                        pass
                else:
                    for ln in raw_ls_out.splitlines():
                        p_item = ansi_re.sub("", ln).strip()
                        if not p_item or p_item in (".", "..") or p_item.rstrip("/") == cur:
                            continue
                        base = os.path.basename(p_item.rstrip("/"))
                        if base:
                            entries.append(base)
                def _fill():
                    if not win.winfo_exists() or req_id != win._list_req_id:
                        return
                    raw_names.clear()
                    raw_paths.clear()
                    lst.delete(0, "end")
                    if cur != "/":
                        raw_names.append("..")
                        raw_paths.append(os.path.dirname(cur) or "/")
                        lst.insert("end", "..")
                    mode = sort_var.get()
                    if mode == "Name A-Z":
                        ordered = sorted(entries, key=lambda x: x.lower())
                    elif mode == "Name Z-A":
                        ordered = sorted(entries, key=lambda x: x.lower(), reverse=True)
                    elif mode == "File Type":
                        ordered = sorted(entries, key=lambda x: (os.path.splitext(x)[1].lower(), x.lower()))
                    else:
                        ordered = sorted(entries, key=lambda x: ("." in x, x.lower()))
                    for e in ordered:
                        raw_names.append(e)
                        raw_paths.append(f"{cur}/{e}" if cur != "/" else f"/{e}")
                        lst.insert("end", _tag_entry(e))
                    if res.returncode != 0 and not entries:
                        lines_err = [l for l in (res.stderr or res.stdout or "").splitlines() if "Run again with -v" not in l and l.strip()]
                        err = lines_err[-1].strip() if lines_err else "Folder not found in current Scope"
                        self.update_status(f"AFC ({cur}): {err}")
                    else:
                        if cur in ("/Downloads", "/Documents") and not entries and container_var.get().startswith("Media"):
                            self.update_status(f"AFC {cur} has no files in Media root — select an app bundle ID in Scope to browse its /Documents sandbox.")
                        else:
                            self.update_status(f"AFC listed {len(entries)} item(s) in {cur}")
                self.root.after(0, _fill)
            threading.Thread(target=worker, daemon=True).start()

        def _matches_type(fname, tfilter):
            low = fname.lower()
            if tfilter == "Images":
                return low.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif", ".dng"))
            if tfilter == "Videos":
                return low.endswith((".mov", ".mp4", ".m4v", ".avi"))
            if tfilter == "Audio":
                return low.endswith((".mp3", ".m4a", ".wav", ".aac"))
            if tfilter == "Documents":
                return low.endswith((".txt", ".json", ".plist", ".xml", ".log", ".csv", ".md", ".pdf", ".doc", ".docx", ".xls", ".xlsx"))
            if tfilter == "Databases":
                return low.endswith((".sqlite", ".sqlite3", ".sqlitedb", ".db"))
            if tfilter == "Archives":
                return low.endswith((".zip", ".ipa", ".tar", ".gz"))
            return True

        def search_all_folders():
            raw_q = search_var.get().strip().lower()
            q = raw_q.replace("*", "").strip()
            tfilter = type_var.get()
            base_root = (path_var.get() or "/").strip() or "/"
            if not base_root.startswith("/"):
                base_root = "/" + base_root
            if len(base_root) > 1:
                base_root = base_root.rstrip("/")
            win._cancel_search_ev.clear()
            win._list_req_id += 1
            req_id = win._list_req_id
            cancel_search_btn.configure(state="normal")
            self.update_status(f"Searching inside {base_root} and subfolders for '{q or '*'}' ({tfilter})... (Click Stop to cancel)")
            def worker():
                import fnmatch, re
                pym, tail = _afc_base()
                scope_now = (container_var.get() or "").strip()
                res = _run_house_arrest_op(scope_now, "walk", base_root) if (scope_now and not scope_now.startswith("Media")) else subprocess.run(pym + ["ls", "-r", base_root] + tail, capture_output=True, text=True, timeout=30)
                if win._cancel_search_ev.is_set() or req_id != win._list_req_id or not win.winfo_exists():
                    return
                ansi_re = re.compile(chr(27) + r"\[[0-9;]*m")
                matches = []
                cancelled = False
                for ln in (res.stdout or "").splitlines():
                    if win._cancel_search_ev.is_set() or req_id != win._list_req_id or not win.winfo_exists():
                        cancelled = True
                        break
                    p_item = ansi_re.sub("", ln).strip()
                    if not p_item or p_item in (".", ".."):
                        continue
                    bname = os.path.basename(p_item.rstrip("/"))
                    if not bname:
                        continue
                    if q and q not in bname.lower() and q not in p_item.lower():
                        continue
                    if raw_q and "*" in raw_q and not fnmatch.fnmatch(bname.lower(), raw_q):
                        continue
                    if tfilter != "All Types" and not _matches_type(bname, tfilter):
                        continue
                    matches.append((bname, p_item))
                def _fill_search():
                    if not win.winfo_exists():
                        return
                    cancel_search_btn.configure(state="disabled")
                    if cancelled or req_id != win._list_req_id:
                        return
                    raw_names.clear()
                    raw_paths.clear()
                    lst.delete(0, "end")
                    for bname, full_p in matches:
                        raw_names.append(bname)
                        raw_paths.append(full_p)
                        lst.insert("end", f"{_tag_entry(bname)}  ({os.path.dirname(full_p)})")
                    self.update_status(f"Found {len(matches)} matching item(s) inside {base_root}.")
                self.root.after(0, _fill_search)
            threading.Thread(target=worker, daemon=True).start()

        def open_backup_extractor():
            bdir = filedialog.askdirectory(title="Select Local iPhone Backup Folder (containing Manifest.db)")
            if not bdir:
                return
            sub_dirs = [os.path.join(bdir, d) for d in os.listdir(bdir) if os.path.exists(os.path.join(bdir, d, "Manifest.db"))]
            target_b = sub_dirs[0] if sub_dirs else bdir
            manifest_fp = os.path.join(target_b, "Manifest.db")
            if not os.path.exists(manifest_fp):
                self.update_status("No Manifest.db found in selected backup folder.")
                return
            bwin = tk.Toplevel(win)
            bwin.title("iOS Backup Domain & All-Files Explorer (Manifest.db)")
            bwin.geometry("840x480")
            q_var = tk.StringVar(value="")
            dom_var = tk.StringVar(value="All Domains")
            top_b = ttk.Frame(bwin)
            top_b.pack(fill="x", padx=10, pady=(10, 4))
            ttk.Label(top_b, text="Domain:").pack(side="left", padx=(0, 4))
            dom_cb = ttk.Combobox(top_b, textvariable=dom_var, width=28, state="readonly", values=["All Domains"])
            dom_cb.pack(side="left", padx=(0, 6))
            ttk.Label(top_b, text="Filter:").pack(side="left", padx=(0, 4))
            q_ent = ttk.Entry(top_b, textvariable=q_var)
            q_ent.pack(side="left", fill="x", expand=True, padx=4)

            mid_b = ttk.Frame(bwin)
            mid_b.pack(fill="both", expand=True, padx=10, pady=4)
            ysb_b = ttk.Scrollbar(mid_b, orient="vertical")
            blst = tk.Listbox(mid_b, selectmode="extended", font=("DejaVu Sans Mono", 9), bg="#141414", fg="#f5f5f5", yscrollcommand=ysb_b.set)
            ysb_b.config(command=blst.yview)
            ysb_b.pack(side="right", fill="y")
            blst.pack(side="left", fill="both", expand=True)
            rows_cache = []

            def load_domains():
                import sqlite3
                try:
                    conn = sqlite3.connect(manifest_fp)
                    doms = sorted([r[0] for r in conn.execute("SELECT DISTINCT domain FROM Files WHERE flags=1 AND domain IS NOT NULL").fetchall() if r[0]])
                    conn.close()
                    dom_cb["values"] = ["All Domains"] + doms
                except Exception:
                    pass

            def query_manifest(evt=None):
                import sqlite3
                flt = q_var.get().strip().lower()
                sel_dom = dom_var.get()
                rows_cache.clear()
                blst.delete(0, "end")
                try:
                    conn = sqlite3.connect(manifest_fp)
                    if sel_dom and sel_dom != "All Domains":
                        cur_m = conn.execute("SELECT fileID, domain, relativePath FROM Files WHERE flags=1 AND domain=?", (sel_dom,))
                    else:
                        cur_m = conn.execute("SELECT fileID, domain, relativePath FROM Files WHERE flags=1")
                    for fid, dom, rpath in cur_m.fetchall():
                        if not rpath:
                            continue
                        if flt and flt not in rpath.lower() and flt not in (dom or "").lower():
                            continue
                        rows_cache.append((fid, dom or "", rpath))
                        blst.insert("end", f"[{dom}]  {rpath}")
                    conn.close()
                    self.update_status(f"Backup Manifest ({sel_dom}): {len(rows_cache)} matching file(s).")
                except Exception as e:
                    self.update_status(f"Backup Manifest error (encrypted backups require decryption first): {e}")

            def extract_selected():
                import shutil
                sel = blst.curselection()
                if not sel:
                    self.update_status("Select one or more backup files to extract.")
                    return
                out_d = filedialog.askdirectory(title="Select Destination Folder for Extracted Backup Files")
                if not out_d:
                    return
                ok_c = 0
                for idx_s in sel:
                    fid, _, rpath = rows_cache[idx_s]
                    src = os.path.join(target_b, fid[:2], fid)
                    if os.path.exists(src):
                        shutil.copy2(src, os.path.join(out_d, os.path.basename(rpath)))
                        ok_c += 1
                self.update_status(f"Extracted {ok_c}/{len(sel)} file(s) from backup to {os.path.basename(out_d)}")

            q_ent.bind("<Return>", query_manifest)
            dom_cb.bind("<<ComboboxSelected>>", query_manifest)
            ttk.Button(top_b, text="Search", width=7, command=query_manifest).pack(side="left", padx=2)
            ttk.Button(top_b, text="All Files", width=8, command=lambda: (q_var.set(""), dom_var.set("All Domains"), query_manifest())).pack(side="left", padx=2)
            ttk.Button(top_b, text="Extract", width=8, command=extract_selected).pack(side="left", padx=2)
            load_domains()
            query_manifest()

        def open_gallery_view():
            img_items = [
                (i, raw_names[i], raw_paths[i])
                for i in range(len(raw_names))
                if raw_names[i].lower().endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif", ".dng"))
            ]
            if not img_items:
                self.update_status("No image files in current view to display in Gallery.")
                return
            gwin = tk.Toplevel(win)
            gwin.title(f"Photo Gallery ({len(img_items[:24])} thumbnails)")
            gwin.geometry("680x500")
            gwin._thumbs = []
            canvas = tk.Canvas(gwin, bg="#141414", highlightthickness=0)
            vsb = ttk.Scrollbar(gwin, orient="vertical", command=canvas.yview)
            inner = ttk.Frame(canvas)
            inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
            canvas.create_window((0, 0), window=inner, anchor="nw")
            canvas.configure(yscrollcommand=vsb.set)
            vsb.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)

            def _select_from_gal(idx_item):
                lst.selection_clear(0, "end")
                lst.selection_set(idx_item)
                lst.see(idx_item)
                preview_selected()

            def worker():
                import io, re
                from PIL import Image, ImageTk
                try:
                    import pillow_heif
                    pillow_heif.register_heif_opener()
                except Exception:
                    pass
                pym, tail = _afc_base()
                tmp_d = tempfile.mkdtemp(prefix="ios_gal_")
                for slot, (orig_idx, nm, rfp) in enumerate(img_items[:24]):
                    if not gwin.winfo_exists():
                        break
                    subprocess.run(pym + ["pull", rfp, tmp_d] + tail, capture_output=True, text=True, timeout=15)
                    lfp = os.path.join(tmp_d, os.path.basename(nm))
                    if not os.path.exists(lfp):
                        continue
                    try:
                        if nm.lower().endswith(".dng"):
                            jpegs = re.findall(rb"\xff\xd8\xff[\s\S]*?\xff\xd9", open(lfp, "rb").read())
                            im = Image.open(io.BytesIO(max(jpegs, key=len))) if jpegs else Image.open(lfp)
                        else:
                            im = Image.open(lfp)
                        im.thumbnail((140, 140))
                        def _add_card(s=slot, oi=orig_idx, label_nm=nm, pil_im=im):
                            if not gwin.winfo_exists():
                                return
                            tk_im = ImageTk.PhotoImage(pil_im, master=gwin)
                            gwin._thumbs.append(tk_im)
                            r, c = divmod(s, 4)
                            btn = ttk.Button(inner, text=label_nm[:16], image=tk_im, compound="top", command=lambda i=oi: _select_from_gal(i))
                            btn.grid(row=r, column=c, padx=6, pady=6, sticky="nsew")
                        self.root.after(0, _add_card)
                    except Exception:
                        pass
            threading.Thread(target=worker, daemon=True).start()

        def search_all_app_containers():
            raw_q = search_var.get().strip().lower()
            q = raw_q.replace("*", "").strip()
            tfilter = type_var.get()
            win._list_req_id += 1
            req_id = win._list_req_id
            self.update_status("Querying installed user apps and scanning HouseArrest containers...")
            def worker():
                import fnmatch, re
                pym_base, tail = _afc_base()
                pym_bin = pym_base[0]
                udid = self.selected_udid.get()
                apps_res = subprocess.run([pym_bin, "apps", "list"] + tail, capture_output=True, text=True, timeout=15)
                bids = []
                raw_apps = (apps_res.stdout or "").strip()
                if raw_apps.startswith("{"):
                    try:
                        adict = json.loads(raw_apps)
                        bids = [b for b in adict.keys() if not b.startswith("com.apple.")]
                    except Exception:
                        pass
                if not bids:
                    bids = [b for b in getattr(self, "all_apps", []) if not b.startswith("com.apple.")]
                ansi_re = re.compile(chr(27) + r"\[[0-9;]*m")
                matches = []
                cancelled_apps = False
                for idx_b, bid in enumerate(bids, 1):
                    if win._cancel_search_ev.is_set() or req_id != win._list_req_id or not win.winfo_exists():
                        cancelled_apps = True
                        break
                    self.update_status(f"Scanning app {idx_b}/{len(bids)}: {bid}...")
                    res = subprocess.run([pym_bin, "apps", "afc", bid, "ls", "-r", "/"] + tail, capture_output=True, text=True, timeout=10)
                    if res.returncode != 0:
                        continue
                    for ln in (res.stdout or "").splitlines():
                        p_item = ansi_re.sub("", ln).strip()
                        if not p_item or p_item in (".", ".."):
                            continue
                        bname = os.path.basename(p_item.rstrip("/"))
                        if not bname:
                            continue
                        if q and q not in bname.lower() and q not in p_item.lower() and q not in bid.lower():
                            continue
                        if raw_q and "*" in raw_q and not fnmatch.fnmatch(bname.lower(), raw_q):
                            continue
                        if tfilter != "All Types" and not _matches_type(bname, tfilter):
                            continue
                        matches.append((bid, bname, p_item))
                def _fill_apps():
                    if not win.winfo_exists() or req_id != win._list_req_id:
                        return
                    raw_names.clear()
                    raw_paths.clear()
                    lst.delete(0, "end")
                    for bid, bname, full_p in matches:
                        raw_names.append(bname)
                        raw_paths.append(full_p)
                        lst.insert("end", f"[{bid}] {_tag_entry(bname)}  ({os.path.dirname(full_p)})")
                    cancel_search_btn.configure(state="disabled")
                    self.update_status(f"{'App scan stopped' if cancelled_apps else 'App scan complete'}: found {len(matches)} matching file(s).")
                self.root.after(0, _fill_apps)
            threading.Thread(target=worker, daemon=True).start()

        def _format_afc_stat(name, remote_fp, stat_dict, extra_lines=None):
            lines = [f"Name: {name}", f"Path: {remote_fp}"]
            if isinstance(stat_dict, dict):
                sz_raw = stat_dict.get("st_size")
                if sz_raw is not None and str(sz_raw).isdigit():
                    sz = int(sz_raw)
                    human = f"{sz / (1024*1024):.2f} MB" if sz >= 1024*1024 else (f"{sz / 1024:.1f} KB" if sz >= 1024 else f"{sz} B")
                    lines.append(f"Size: {human} ({sz:,} bytes)")
                for k, label in (("st_ifmt", "Kind"), ("st_birthtime", "Created"), ("st_mtime", "Modified"), ("st_blocks", "Blocks"), ("st_nlink", "Links")):
                    if k in stat_dict and stat_dict[k] is not None:
                        lines.append(f"{label}: {stat_dict[k]}")
            for ex in (extra_lines or []):
                lines.append(ex)
            return "\n".join(lines)

        def _query_afc_stat(remote_fp):
            if getattr(sys, "frozen", False):
                try:
                    import asyncio, inspect
                    from pymobiledevice3.lockdown import create_using_usbmux, create_using_tcp
                    from pymobiledevice3.services.afc import AfcService
                    udid = self.selected_udid.get()
                    is_wifi = IOSCore.is_wifi_ip_target(udid)
                    target = udid.split()[0] if is_wifi else (udid if udid and udid != "No iOS devices found" else "")
                    async def _st_inproc():
                        if is_wifi:
                            ld0 = await create_using_tcp(target, autopair=False)
                            uid = getattr(ld0, "udid", None) or getattr(ld0, "identifier", None)
                            ld = await create_using_tcp(target, identifier=uid, autopair=False) if uid else ld0
                        else:
                            ld = create_using_usbmux(serial=target or None)
                        if inspect.isawaitable(ld):
                            ld = await ld
                        afc = AfcService(ld)
                        if hasattr(afc, "__aenter__"):
                            async with afc as s:
                                st = s.stat(remote_fp)
                                if inspect.isawaitable(st):
                                    st = await st
                                return {k: str(v) for k, v in st.items()}
                        st = afc.stat(remote_fp)
                        if inspect.isawaitable(st):
                            st = await st
                        return {k: str(v) for k, v in st.items()}
                    return asyncio.run(_st_inproc())
                except Exception:
                    return {}
            pym, _ = _afc_base()
            py_exe = os.path.join(os.path.dirname(pym[0]), "python")
            if not os.path.exists(py_exe):
                py_exe = sys.executable
            udid = self.selected_udid.get()
            is_wifi = IOSCore.is_wifi_ip_target(udid)
            target = udid.split()[0] if is_wifi else (udid if udid and udid != "No iOS devices found" else "")
            code = "\n".join([
                "import asyncio, inspect, json, sys",
                "from pymobiledevice3.lockdown import create_using_usbmux, create_using_tcp",
                "from pymobiledevice3.services.afc import AfcService",
                "async def main():",
                "    if sys.argv[1] == 'wifi':",
                    "        ld0 = await create_using_tcp(sys.argv[2], autopair=False)",
                    "        uid = getattr(ld0, 'udid', None) or getattr(ld0, 'identifier', None)",
                    "        ld = await create_using_tcp(sys.argv[2], identifier=uid, autopair=False) if uid else ld0",
                    "    else:",
                    "        ld = create_using_usbmux(serial=sys.argv[2] or None)",
                "    if inspect.isawaitable(ld): ld = await ld",
                "    afc = AfcService(ld)",
                "    if hasattr(afc, '__aenter__'):",
                "        async with afc as s:",
                "            st = s.stat(sys.argv[3])",
                "            if inspect.isawaitable(st): st = await st",
                "            print(json.dumps({k: str(v) for k, v in st.items()}))",
                "    else:",
                "        st = afc.stat(sys.argv[3])",
                "        if inspect.isawaitable(st): st = await st",
                "        print(json.dumps({k: str(v) for k, v in st.items()}))",
                "asyncio.run(main())",
            ])
            res = subprocess.run([py_exe, "-c", code, "wifi" if is_wifi else "usb", target, remote_fp], capture_output=True, text=True, timeout=8)
            raw_s = (res.stdout or "").strip()
            if raw_s.startswith("{"):
                try:
                    return json.loads(raw_s)
                except Exception:
                    pass
            return {}

        def preview_selected(evt=None):
            sel = lst.curselection()
            if not sel:
                return
            name = raw_names[sel[0]]
            if name == "..":
                return
            disp_line = lst.get(sel[0])
            if disp_line.startswith("[") and "] [" in disp_line:
                hit_bid = disp_line[1:disp_line.index("] [")]
                if hit_bid and container_var.get() != hit_bid:
                    container_var.set(hit_bid)
            cur = path_var.get().rstrip("/") or "/"
            remote_fp = raw_paths[sel[0]] if sel[0] < len(raw_paths) else (f"{cur}/{name}" if cur != "/" else f"/{name}")
            low = name.lower()
            is_img = low.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif", ".dng"))
            is_dir_guess = "." not in name
            stat_holder = {}

            def stat_worker():
                st_dict = _query_afc_stat(remote_fp)
                stat_holder.update(st_dict)
                formatted = _format_afc_stat(name, remote_fp, st_dict)
                def _set_info():
                    if win.winfo_exists():
                        info_box.delete("1.0", "end")
                        info_box.insert("1.0", formatted)
                self.root.after(0, _set_info)
            threading.Thread(target=stat_worker, daemon=True).start()

            if is_dir_guess:
                win._thumb_img = None
                _show_thumb_mode()
                thumb_lbl.configure(image="", text=f"Folder: {name}\n\n(Double-click to open folder)")
                return
            _show_thumb_mode()
            thumb_lbl.configure(image="", text=f"Loading preview for {name}...")
            def worker():
                pym, tail = _afc_base()
                tmp_dir = tempfile.mkdtemp(prefix="ios_afc_prev_")
                scope_p = (container_var.get() or "").strip()
                res = _run_house_arrest_op(scope_p, "pull", remote_fp, os.path.join(tmp_dir, os.path.basename(name))) if (scope_p and not scope_p.startswith("Media")) else subprocess.run(pym + ["pull", remote_fp, tmp_dir] + tail, capture_output=True, text=True, timeout=20)
                local_fp = os.path.join(tmp_dir, os.path.basename(name))
                def _render():
                    if not win.winfo_exists():
                        return
                    if res.returncode != 0 or not os.path.exists(local_fp):
                        win._thumb_img = None
                        thumb_lbl.configure(image="", text=f"Preview unavailable for {name}\n(Double-click if folder, or click Download)")
                        return
                    win._last_pulled_fp = local_fp
                    if is_img:
                        try:
                            from PIL import Image, ImageTk
                            try:
                                import pillow_heif
                                pillow_heif.register_heif_opener()
                            except Exception:
                                pass
                            if low.endswith(".dng"):
                                import io, re
                                raw_bytes = open(local_fp, "rb").read()
                                jpegs = re.findall(rb"\xff\xd8\xff[\s\S]*?\xff\xd9", raw_bytes)
                                if jpegs:
                                    best_jpg = max(jpegs, key=len)
                                    im = Image.open(io.BytesIO(best_jpg))
                                else:
                                    try:
                                        import rawpy
                                        with rawpy.imread(local_fp) as rp:
                                            im = Image.fromarray(rp.postprocess())
                                    except Exception:
                                        im = Image.open(local_fp)
                            else:
                                im = Image.open(local_fp)
                            im.thumbnail((280, 320))
                            tk_im = ImageTk.PhotoImage(im, master=win)
                            win._thumb_img = tk_im
                            _show_thumb_mode()
                            thumb_lbl.configure(image=tk_im, text="")
                            try:
                                im_full = Image.open(local_fp)
                                ex_lines = [f"Resolution: {im_full.width}x{im_full.height} px ({im_full.format}, {im_full.mode})"]
                                exif = im_full.getexif()
                                if exif:
                                    from PIL.ExifTags import TAGS
                                    for tag_id, val in exif.items():
                                        tname = TAGS.get(tag_id, str(tag_id))
                                        if tname in ("Make", "Model", "DateTimeOriginal", "DateTime", "Software", "LensModel"):
                                            ex_lines.append(f"{tname}: {val}")
                                st_fallback = stat_holder or {"st_size": os.path.getsize(local_fp), "st_ifmt": "S_IFREG"}
                                info_box.delete("1.0", "end")
                                info_box.insert("1.0", _format_afc_stat(name, remote_fp, st_fallback, ex_lines))
                            except Exception:
                                pass
                            return
                        except Exception as e:
                            win._thumb_img = None
                            thumb_lbl.configure(image="", text=f"Image preview error: {e}\n(Click Open File to view externally)")
                            return
                    if low.endswith((".mov", ".mp4", ".m4v", ".avi")):
                        try:
                            from PIL import Image, ImageTk
                            frame_png = os.path.join(tmp_dir, "vid_thumb.png")
                            vid_meta = []
                            ffm = shutil.which("ffmpeg")
                            if ffm:
                                subprocess.run([ffm, "-y", "-ss", "00:00:01", "-i", local_fp, "-frames:v", "1", frame_png], capture_output=True, timeout=8)
                                if not os.path.exists(frame_png):
                                    subprocess.run([ffm, "-y", "-i", local_fp, "-frames:v", "1", frame_png], capture_output=True, timeout=8)
                            ffp = shutil.which("ffprobe")
                            if ffp:
                                pr = subprocess.run([ffp, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate,duration", "-of", "json", local_fp], capture_output=True, text=True, timeout=6)
                                if (pr.stdout or "").strip().startswith("{"):
                                    pinfo = json.loads(pr.stdout).get("streams", [{}])[0]
                                    if pinfo.get("width") and pinfo.get("height"):
                                        vid_meta.append(f"Video: {pinfo['width']}x{pinfo['height']} px")
                                    if pinfo.get("duration"):
                                        try:
                                            vid_meta.append(f"Duration: {float(pinfo['duration']):.1f} s")
                                        except Exception:
                                            pass
                            if not os.path.exists(frame_png):
                                try:
                                    import cv2
                                    cap = cv2.VideoCapture(local_fp)
                                    ok_f, bgr = cap.read()
                                    if ok_f and bgr is not None:
                                        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                                        Image.fromarray(rgb).save(frame_png)
                                        w_v = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                                        h_v = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                                        fps_v = cap.get(cv2.CAP_PROP_FPS) or 0
                                        cnt_v = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
                                        if w_v and h_v and not vid_meta:
                                            vid_meta.append(f"Video: {w_v}x{h_v} px")
                                        if fps_v > 0 and cnt_v > 0:
                                            vid_meta.append(f"Duration: {cnt_v / fps_v:.1f} s ({fps_v:.0f} fps)")
                                    cap.release()
                                except Exception:
                                    pass
                            if os.path.exists(frame_png):
                                im = Image.open(frame_png)
                                im.thumbnail((280, 320))
                                tk_im = ImageTk.PhotoImage(im, master=win)
                                win._thumb_img = tk_im
                                _show_thumb_mode()
                                thumb_lbl.configure(image=tk_im, text="")
                                st_fallback = stat_holder or {"st_size": os.path.getsize(local_fp), "st_ifmt": "S_IFREG"}
                                info_box.delete("1.0", "end")
                                info_box.insert("1.0", _format_afc_stat(name, remote_fp, st_fallback, vid_meta))
                                return
                        except Exception:
                            pass

                    win._thumb_img = None
                    try:
                        if low.endswith(".aae"):
                            preview_txt = IOSCore.decode_aae_preview(local_fp)
                        elif low.endswith(".plist"):
                            import plistlib
                            with open(local_fp, "rb") as pf:
                                pdata = plistlib.load(pf)
                            preview_txt = json.dumps(pdata, indent=2, default=str)[:1400]
                        elif low.endswith((".sqlite", ".sqlite3", ".sqlitedb", ".db")):
                            import sqlite3
                            conn = sqlite3.connect(local_fp)
                            tbls = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
                            rows_info = [f"* {t} ({conn.execute(f'SELECT COUNT(*) FROM [{t}]').fetchone()[0]} rows)" for t in tbls[:15]]
                            conn.close()
                            preview_txt = f"SQLite Database ({len(tbls)} tables):\n" + ("\n".join(rows_info) or "(No tables)")
                        elif low.endswith((".zip", ".ipa")):
                            with zipfile.ZipFile(local_fp, "r") as zf:
                                znames = zf.namelist()
                            preview_txt = f"Archive ({len(znames)} entries):\n" + "\n".join(f"* {n}" for n in znames[:25])
                        elif low.endswith(".pdf"):
                            pdf_res = subprocess.run(["pdftotext", "-f", "1", "-l", "1", local_fp, "-"], capture_output=True, text=True, timeout=5)
                            preview_txt = (pdf_res.stdout or "").strip()[:1400] or "(PDF document - click Open File to view)"
                        elif low.endswith((".txt", ".json", ".xml", ".log", ".csv", ".md", ".ini", ".cfg", ".yaml", ".yml", ".py", ".sh", ".html", ".js", ".css", ".aae")):
                            preview_txt = open(local_fp, encoding="utf-8", errors="replace").read(1400) or "(Empty text file)"
                        else:
                            raw_b = open(local_fp, "rb").read(256)
                            hex_lines = []
                            for off in range(0, len(raw_b), 16):
                                chunk = raw_b[off:off+16]
                                hx = " ".join(f"{b:02x}" for b in chunk)
                                asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
                                hex_lines.append(f"{off:04x}: {hx:<47}  {asc}")
                            preview_txt = f"Binary / Media Preview ({os.path.getsize(local_fp):,} bytes):\n\n" + "\n".join(hex_lines)
                        _show_text_preview(preview_txt)
                    except Exception as e:
                        thumb_lbl.configure(image="", text=f"File ready ({os.path.getsize(local_fp):,} bytes)\nPreview note: {e}")
                self.root.after(0, _render)
            threading.Thread(target=worker, daemon=True).start()

        def on_open(evt=None):
            sel = lst.curselection()
            if not sel:
                return
            name = raw_names[sel[0]]
            cur = path_var.get().rstrip("/") or "/"
            if name == "..":
                list_dir(os.path.dirname(cur) or "/")
                return
            remote_fp = f"{cur}/{name}" if cur != "/" else f"/{name}"
            # Check AFC stat kind first so folders with dots (or any DCIM subfolder) always open as folders
            st = _query_afc_stat(remote_fp)
            kind = str(st.get("st_ifmt", ""))
            if kind == "S_IFDIR" or ("." not in name) or name.startswith("."):
                list_dir(remote_fp)
            else:
                pull_selected()

        def pull_selected():
            sel = [i for i in lst.curselection() if i < len(raw_names) and raw_names[i] != ".."]
            if not sel:
                self.update_status("Select one or more files/folders to download first.")
                return
            cur = path_var.get().rstrip("/") or "/"
            targets = [(raw_names[i], raw_paths[i] if i < len(raw_paths) else (f"{cur}/{raw_names[i]}" if cur != "/" else f"/{raw_names[i]}")) for i in sel]
            label = targets[0][0] if len(targets) == 1 else f"{len(targets)} items"
            out_dir = filedialog.askdirectory(title=f"Select Destination Folder for {label}")
            if not out_dir:
                return
            def worker():
                pym, tail = _afc_base()
                ok_cnt = 0
                for idx_t, (nm, rfp) in enumerate(targets, 1):
                    if len(targets) > 1:
                        self.update_status(f"Downloading {idx_t}/{len(targets)}: {nm}...")
                    scope_d = (container_var.get() or "").strip()
                    res = _run_house_arrest_op(scope_d, "pull", rfp, os.path.join(out_dir, os.path.basename(nm))) if (scope_d and not scope_d.startswith("Media")) else subprocess.run(pym + ["pull", rfp, out_dir] + tail, capture_output=True, text=True, timeout=120)
                    if res.returncode == 0:
                        ok_cnt += 1
                self.update_status(f"Downloaded {ok_cnt}/{len(targets)} item(s) to {os.path.basename(out_dir)}")
            threading.Thread(target=worker, daemon=True).start()

        def upload_files():
            local_files = filedialog.askopenfilenames(title="Select File(s) to Upload to iPhone")
            if not local_files:
                return
            cur = path_var.get().rstrip("/") or "/"
            def worker():
                pym, tail = _afc_base()
                ok_cnt = 0
                for idx_u, lfp in enumerate(local_files, 1):
                    bname = os.path.basename(lfp)
                    dest_fp = f"{cur}/{bname}" if cur != "/" else f"/{bname}"
                    self.update_status(f"Uploading {idx_u}/{len(local_files)}: {bname}...")
                    res = subprocess.run(pym + ["push", lfp, dest_fp] + tail, capture_output=True, text=True, timeout=120)
                    if res.returncode == 0:
                        ok_cnt += 1
                self.update_status(f"Uploaded {ok_cnt}/{len(local_files)} file(s) to {cur}")
                self.root.after(0, lambda: list_dir(cur))
            threading.Thread(target=worker, daemon=True).start()

        def delete_selected():
            sel = [i for i in lst.curselection() if i < len(raw_names) and raw_names[i] != ".."]
            if not sel:
                self.update_status("Select one or more items to delete first.")
                return
            cur = path_var.get().rstrip("/") or "/"
            targets = [(raw_names[i], raw_paths[i] if i < len(raw_paths) else (f"{cur}/{raw_names[i]}" if cur != "/" else f"/{raw_names[i]}")) for i in sel]
            summary = targets[0][0] if len(targets) == 1 else f"{len(targets)} selected items"
            if not messagebox.askyesno("Confirm iPhone Delete", f"Permanently delete {summary} from iPhone?", parent=win):
                return
            def worker():
                pym, tail = _afc_base()
                ok_cnt = 0
                for nm, rfp in targets:
                    res = subprocess.run(pym + ["rm", rfp] + tail, capture_output=True, text=True, timeout=30)
                    if res.returncode == 0:
                        ok_cnt += 1
                self.update_status(f"Deleted {ok_cnt}/{len(targets)} item(s) on iPhone.")
                self.root.after(0, lambda: list_dir(cur))
            threading.Thread(target=worker, daemon=True).start()

        lst.bind("<<ListboxSelect>>", preview_selected)
        lst.bind("<Double-Button-1>", on_open)
        lst.bind("<Return>", on_open)
        mb_status_var = tk.StringVar(value="Ready — double-click a folder to open or select any file to preview.")
        mb_status_bar = ttk.Label(win, textvariable=mb_status_var, anchor="w", padding=(10, 4))
        mb_status_bar.pack(fill="x", side="bottom")
        _orig_upd = self.update_status
        def _mb_status_hook(msg, *a, **kw):
            try:
                if win.winfo_exists():
                    mb_status_var.set(str(msg))
            except Exception:
                pass
            return _orig_upd(msg, *a, **kw)
        self.update_status = _mb_status_hook
        win.protocol("WM_DELETE_WINDOW", lambda: (win._cancel_search_ev.set(), setattr(self, "update_status", _orig_upd), win.destroy()))

        def open_external():
            fp = getattr(win, "_last_pulled_fp", None)
            if fp and os.path.exists(fp):
                if os.name == "nt" and "unittest" not in sys.modules:
                    os.startfile(fp)
                else:
                    subprocess.Popen(["xdg-open", fp])
                self.update_status(f"Opened {os.path.basename(fp)} with system viewer.")
            else:
                self.update_status("Select a file first so it downloads to preview cache, then click Open.")

        ttk.Button(top, text="List", width=5, command=list_dir).pack(side="left", padx=2)
        ttk.Button(top, text="Open", width=6, command=open_external).pack(side="left", padx=2)
        ttk.Button(top, text="Download", width=8, command=pull_selected).pack(side="left", padx=2)
        ttk.Button(top, text="Upload", width=7, command=upload_files).pack(side="left", padx=2)
        ttk.Button(top, text="Delete", width=7, command=delete_selected).pack(side="left", padx=2)
        def _attach_mb_tips():
            tips = {
                "List": "Refresh and list the contents of the current iPhone directory.",
                "Open": "Open the last previewed file using your Linux system viewer (xdg-open).",
                "Download": "Download all selected files or folders from the iPhone (supports Shift/Ctrl multi-select).",
                "Upload": "Upload one or more files from your PC into the current iPhone folder (afc push).",
                "Delete": "Permanently delete selected files or folders from the iPhone (afc rm).",
                "/": "Jump to the root directory (/) of the current Scope.",
                "/DCIM": "Jump to /DCIM camera roll folders (100APPLE, etc.) containing photos and videos.",
                "/Downloads": "Jump to /var/mobile/Media/Downloads (iTunes/media downloads).",
                "/Books": "Jump to /Books (Apple Books synced PDFs and EPUBs).",
                "/Photos": "Jump to /Photos synced photo albums.",
                "/Documents": "Jump to /Documents inside a selected app bundle ID Scope.",
                "Files App": "Switch Scope to Apple Files app (com.apple.DocumentsApp).",
                "Media Root": "Switch Scope back to standard iOS Media storage (/var/mobile/Media).",
                "Backup PDFs": "Open a local iPhone backup (Manifest.db) to browse domains and extract Safari/Files PDFs.",
                "Find All": "Recursively search all folders in the current Scope by filename, wildcard (*.pdf), or file type.",
                "All Apps": "Recursively search across every installed user app's HouseArrest sandbox at once.",
                "Gallery": "Open a 4-column visual photo thumbnail contact sheet of images in the current view.",
            }
            for bar in (top, qbar, sbar):
                for child in bar.winfo_children():
                    label_txt = ""
                    try:
                        label_txt = str(child.cget("text"))
                    except Exception:
                        pass
                    tip_msg = tips.get(label_txt)
                    if not tip_msg and isinstance(child, ttk.Combobox):
                        w_val = str(child.cget("width"))
                        if w_val == "26":
                            tip_msg = "Select Media (/var/mobile/Media) or an installed app bundle ID container."
                        elif w_val == "11":
                            tip_msg = "Filter search results by file category (Images, Videos, Audio, Documents, Databases, Archives)."
                        elif w_val == "13":
                            tip_msg = "Sort directory items by Folders First, Name A-Z, Name Z-A, or File Type."
                    elif not tip_msg and isinstance(child, ttk.Entry):
                        tip_msg = "Enter a path or search query/wildcard (e.g., *.heic, *.mov, *.pdf) and press Enter."
                    if tip_msg:
                        def _bind_tip(w=child, msg=tip_msg):
                            def _hide(e=None):
                                tw = getattr(win, "_active_tip", None)
                                if tw and tw.winfo_exists():
                                    tw.destroy()
                                win._active_tip = None
                                win._active_tip_owner = None
                            def _enter(e):
                                _hide()
                                for rw in self.root.winfo_children():
                                    if isinstance(rw, tk.Toplevel) and rw is not win and rw.wm_overrideredirect():
                                        try:
                                            rw.destroy()
                                        except Exception:
                                            pass
                                tw = tk.Toplevel(win)
                                tw.wm_overrideredirect(True)
                                try:
                                    tw.wm_attributes("-topmost", True)
                                except Exception:
                                    pass
                                tw.wm_geometry(f"+{e.x_root + 14}+{e.y_root + 18}")
                                lbl = tk.Label(tw, text=ios_ui.translate_tooltip(msg, getattr(self, "ui_lang", "en")), bg="#1e293b", fg="#f8fafc", relief="solid", borderwidth=1, padx=8, pady=4, font=("DejaVu Sans", 9))
                                lbl.pack()
                                lbl.bind("<Enter>", _hide)
                                tw.lift()
                                win._active_tip = tw
                                win._active_tip_owner = w
                                win.after(4000, _hide)
                            w.unbind("<Enter>")
                            w.unbind("<Leave>")
                            w.unbind("<ButtonPress>")
                            w.bind("<Enter>", _enter, add="+")
                            w.bind("<Leave>", _hide, add="+")
                            w.bind("<ButtonPress>", _hide, add="+")
                        _bind_tip()
            def _check_tip_bounds(e):
                owner = getattr(win, "_active_tip_owner", None)
                tw = getattr(win, "_active_tip", None)
                if owner and tw and tw.winfo_exists():
                    try:
                        wx, wy = owner.winfo_rootx(), owner.winfo_rooty()
                        ww, wh = owner.winfo_width(), owner.winfo_height()
                        if not (wx <= e.x_root <= wx + ww and wy <= e.y_root <= wy + wh):
                            tw.destroy()
                            win._active_tip = None
                            win._active_tip_owner = None
                    except Exception:
                        pass
            win.bind("<Motion>", _check_tip_bounds, add="+")
            win.bind("<FocusOut>", lambda e: getattr(win, "_active_tip", None) and win._active_tip.winfo_exists() and win._active_tip.destroy(), add="+")
        _attach_mb_tips()
        threading.Thread(target=_populate_scope_apps, daemon=True).start()
        list_dir("/")

