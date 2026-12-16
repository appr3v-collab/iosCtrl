import sys
import os
import shutil
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from ios_core import IOSCore


def _ir():
    return sys.modules.get("iphone_remote")


class _SubprocProxy:
    def __getattr__(self, name):
        m = _ir(); return getattr(m.subprocess if m else __import__('subprocess'), name)


class _ThreadProxy:
    def __getattr__(self, name):
        m = _ir(); return getattr(m.threading if m else __import__('threading'), name)


class _FiledialogProxy:
    def __getattr__(self, name):
        m = _ir(); return getattr(m.filedialog if m else __import__('tkinter.filedialog', fromlist=['filedialog']), name)


class _MessageboxProxy:
    def __getattr__(self, name):
        m = _ir(); return getattr(m.messagebox if m else __import__('tkinter.messagebox', fromlist=['messagebox']), name)


class _SimpledialogProxy:
    def __getattr__(self, name):
        m = _ir(); return getattr(m.simpledialog if m else __import__('tkinter.simpledialog', fromlist=['simpledialog']), name)


def _pym_base_cmd():
    m = _ir(); return m._pym_base_cmd() if m else IOSCore.resolve_pymobiledevice3_cmd()


def _run_cmd_portable(*args, **kwargs):
    m = _ir(); return m._run_cmd_portable(*args, **kwargs) if m else IOSCore.run_command(args[0], timeout=kwargs.get('timeout', 12))


subprocess = _SubprocProxy()
threading = _ThreadProxy()
filedialog = _FiledialogProxy()
messagebox = _MessageboxProxy()
simpledialog = _SimpledialogProxy()


class DeveloperToolsMixin:
    """RemoteXPC / DVT Developer & Diagnostics tools for IOSPhoneController."""

    def process_monitor_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS Live CPU, RAM & Process Monitor")
        win.geometry("560x400")
        top_f = ttk.Frame(win)
        top_f.pack(fill="x", padx=10, pady=8)
        flt_var = tk.StringVar()
        ttk.Label(top_f, text="Filter:").pack(side="left")
        ttk.Entry(top_f, textvariable=flt_var, width=22).pack(side="left", padx=6)

        cols = ("PID", "Process", "CPU", "RAM")
        tree = ttk.Treeview(win, columns=cols, show="headings", height=13)
        for col, w in (("PID", 70), ("Process", 280), ("CPU", 80), ("RAM", 95)):
            tree.heading(col, text=col)
            tree.column(col, width=w, anchor="w" if col == "Process" else "center")
        tree.pack(fill="both", expand=True, padx=10, pady=4)

        cached = []
        def render():
            q = flt_var.get().strip().lower()
            tree.delete(*tree.get_children())
            for row in cached:
                if not q or q in row[1].lower() or q == row[0]:
                    tree.insert("", "end", values=row)

        flt_var.trace_add("write", lambda *_: render())

        def refresh_procs():
            udid = self.selected_udid.get()
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            if not os.path.exists(pym):
                pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
            def worker():
                cmd = [pym, "developer", "dvt", "sysmon", "process", "single"]
                if udid and udid != "No iOS devices found":
                    cmd.extend(["--udid", udid])
                res = _run_cmd_portable(cmd, timeout=10)
                if res.returncode != 0 or not res.stdout.strip():
                    fb = [pym, "developer", "dvt", "proclist"] + (["--udid", udid] if udid and udid != "No iOS devices found" else [])
                    res = subprocess.run(fb, capture_output=True, text=True, timeout=10)
                rows = IOSCore.parse_sysmon_processes(res.stdout)
                def apply_rows():
                    cached.clear()
                    cached.extend(rows)
                    render()
                    self.update_status(f"Loaded {len(rows)} running iOS process(es).")
                self.root.after(0, apply_rows)
            threading.Thread(target=worker, daemon=True).start()

        def kill_selected():
            sel = tree.selection()
            if not sel:
                return
            pid, name = tree.item(sel[0], "values")[:2]
            udid = self.selected_udid.get()
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            if not os.path.exists(pym):
                pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
            cmd = [pym, "developer", "dvt", "kill", str(pid)] + (["--udid", udid] if udid and udid != "No iOS devices found" else [])
            threading.Thread(target=lambda: (subprocess.run(cmd, capture_output=True), self.update_status(f"Sent kill to PID {pid} ({name})"), self.root.after(400, refresh_procs)), daemon=True).start()

        ttk.Button(top_f, text="Refresh", command=refresh_procs).pack(side="left", padx=4)
        ttk.Button(top_f, text="Kill PID", command=kill_selected).pack(side="right")
        refresh_procs()

    def web_inspector_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS Safari & WebView Inspector")
        win.geometry("540x320")
        box = tk.Text(win, font=("DejaVu Sans Mono", 9), bg="#1e1e1e", fg="#66d9ef", padx=10, pady=10)
        box.pack(fill="both", expand=True, padx=10, pady=(10, 6))

        def _pym_bin():
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            return pym if os.path.exists(pym) else os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")

        def refresh_tabs():
            box.delete("1.0", "end")
            box.insert("1.0", "Querying open Safari & WKWebView tabs (enable Settings -> Safari -> Advanced -> Web Inspector)...")
            def worker():
                udid = self.selected_udid.get()
                cmd = [_pym_bin(), "webinspector", "opened-tabs"]
                if udid and udid != "No iOS devices found":
                    cmd.extend(["--udid", udid])
                res = _run_cmd_portable(cmd, timeout=10)
                out = res.stdout.strip() or res.stderr.strip() or "(No open inspectable tabs found)"
                self.root.after(0, lambda: (box.delete("1.0", "end"), box.insert("1.0", out)))
            threading.Thread(target=worker, daemon=True).start()

        def start_bridge():
            if self.webinspector_proc:
                self.update_status("Web Inspector bridge is already running.")
                return
            udid = self.selected_udid.get()
            cmd = [_pym_bin(), "webinspector", "launch"]
            if udid and udid != "No iOS devices found":
                cmd.extend(["--udid", udid])
            try:
                self.webinspector_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.update_status("Started Safari Web Inspector debugging bridge.")
            except Exception as e:
                self.update_status(f"Web Inspector error: {e}")

        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(bar, text="Refresh Open Tabs", command=refresh_tabs).pack(side="left", padx=2)
        ttk.Button(bar, text="Launch Debug Bridge", command=start_bridge).pack(side="right", padx=2)
        refresh_tabs()

    def profiles_manager_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS Provisioning Profiles & Certificates")
        win.geometry("540x320")
        lst = tk.Listbox(win, font=("DejaVu Sans Mono", 9), bg="#1e1e1e", fg="#f5f5f5")
        lst.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        loaded_uuids = []

        def reload_profiles():
            def on_list(out, rc):
                lst.delete(0, "end")
                loaded_uuids.clear()
                parsed = IOSCore.parse_provisioning_profiles(out)
                for uid, label in parsed:
                    loaded_uuids.append(uid)
                    lst.insert("end", f"{uid}  |  {label}")
                if not parsed:
                    lst.insert("end", "(No provisioning profiles installed)")
            self.run_ios_tool("ideviceprovision", ["list"], callback=on_list, timeout=10)

        def install_prof():
            path = filedialog.askopenfilename(title="Select .mobileprovision File", filetypes=[("Provisioning Profile", "*.mobileprovision"), ("All Files", "*.*")])
            if path:
                self.run_ios_tool("ideviceprovision", ["install", path], callback=lambda *_: reload_profiles(), timeout=15)

        def remove_prof():
            sel = lst.curselection()
            if not sel or sel[0] >= len(loaded_uuids):
                return
            uid = loaded_uuids[sel[0]]
            if messagebox.askyesno("Remove Profile", f"Remove provisioning profile {uid}?"):
                self.run_ios_tool("ideviceprovision", ["remove", uid], callback=lambda *_: reload_profiles(), timeout=15)

        def audit_ssl_profiles():
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            if not os.path.exists(pym):
                pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
            udid = self.selected_udid.get()
            cmd = [pym, "profile", "list"]
            if udid and udid != "No iOS devices found":
                cmd.extend(["--udid", udid])
            def worker():
                res = _run_cmd_portable(cmd, timeout=10)
                out = res.stdout.strip() or res.stderr.strip() or "(No configuration or SSL root profiles installed)"
                self.root.after(0, lambda: (self.diag_out.delete("1.0", "end"), self.diag_out.insert("1.0", out), self.update_status("SSL / Configuration profiles loaded in console.")))
            threading.Thread(target=worker, daemon=True).start()

        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(bar, text="Refresh", command=reload_profiles).pack(side="left", padx=2)
        ttk.Button(bar, text="Install .mobileprovision", command=install_prof).pack(side="left", padx=4)
        ttk.Button(bar, text="Audit SSL / MDM", command=audit_ssl_profiles).pack(side="left", padx=4)
        ttk.Button(bar, text="Remove Selected", command=remove_prof).pack(side="right", padx=2)
        reload_profiles()

    def toggle_pcap_capture(self):
        if self.pcap_proc:
            try:
                self.pcap_proc.terminate()
                self.pcap_proc.wait(timeout=3)
            except Exception:
                pass
            self.pcap_proc = None
            if hasattr(self, "pcap_btn_var"):
                self.pcap_btn_var.set("Capture PCAP")
            saved = self.pcap_file
            self.update_status(f"Saved PCAP: {os.path.basename(saved)}")
            if saved and os.path.exists(saved) and messagebox.askyesno("Open in Wireshark", f"Saved {os.path.basename(saved)}.\nOpen in Wireshark now?"):
                subprocess.Popen(["wireshark", saved], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return

        _pbase = _pym_base_cmd()
        pym = _pbase[0]
        out_pcap = os.path.join(os.getcwd(), f"ios_capture_{int(time.time())}.pcap")
        udid = self.selected_udid.get()
        cmd = [pym, "pcap", out_pcap]
        if udid and udid != "No iOS devices found":
            cmd.extend(["--udid", udid])
        try:
            self.pcap_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            self.pcap_file = out_pcap
            if hasattr(self, "pcap_btn_var"):
                self.pcap_btn_var.set("Stop PCAP")
            self.update_status(f"Capturing USB packets -> {os.path.basename(out_pcap)}...")
        except Exception as e:
            self.update_status(f"PCAP error: {e}")


    def capture_preview(self, save_path=None):
        if IOSCore.is_wifi_ip_target(self.selected_udid.get()):
            self.auto_refresh.set(False)
            self.update_status("Note: Live Screen Preview requires USB on iOS 17+ (Specs, Apps, Backup & Logs work over Wi-Fi).")
            return
        if self.is_capturing and not save_path:
            return
        self.is_capturing = True

        def worker():
            udid = self.selected_udid.get()
            tmp_file = save_path or os.path.join(tempfile.gettempdir(), f"ios_prev_{os.getpid()}.png")
            if os.path.exists(tmp_file) and not save_path:
                try:
                    os.remove(tmp_file)
                except Exception:
                    pass
            try:
                cmd = IOSCore.build_cmd("idevicescreenshot", [tmp_file], udid=udid, use_network=self.use_wifi.get())
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
                if res.returncode != 0 or not os.path.exists(tmp_file):
                    pym = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3") if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")) else os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3"), "developer", "dvt", "screenshot", tmp_file]
                    if udid and udid != "No iOS devices found":
                        pym.extend(["--udid", udid])
                    res = subprocess.run(pym, capture_output=True, text=True, timeout=10)

                if os.path.exists(tmp_file):
                    if save_path:
                        self.update_status(f"Saved screenshot: {os.path.basename(save_path)}")
                    else:
                        img = Image.open(tmp_file)
                        avail_w = max(260, self.right_col.winfo_width() - 24)
                        avail_h = max(400, self.right_col.winfo_height() - 60)
                        ratio = min(avail_w / img.width, avail_h / img.height)
                        img = img.resize((int(img.width * ratio), int(img.height * ratio)), Image.Resampling.LANCZOS)
                        photo = ImageTk.PhotoImage(img)
                        self.root.after(0, lambda ph=photo: (setattr(self, "preview_photo", ph), self.screen_lbl.config(image=ph, text="")))
                else:
                    err = res.stderr.strip() or res.stdout.strip() or "Enable Developer Mode on iPhone."
                    self.update_status(f"Screenshot failed: {err}")
            except Exception as e:
                self.update_status(f"Screenshot error: {e}")
            finally:
                self.is_capturing = False
        self.is_closing = False
        self.after_ids = []
        if self.auto_refresh.get() and not save_path and not self.is_closing:
            self.after_ids.append(self.root.after(1500, self.capture_preview))

        threading.Thread(target=worker, daemon=True).start()

    def toggle_screen_record(self):
        if self.rec_proc:
            try:
                self.rec_proc.terminate()
                self.rec_proc.wait(timeout=3)
            except Exception:
                pass
            self.rec_proc = None
            if hasattr(self, "rec_btn_var"):
                self.rec_btn_var.set("Record")
            self.update_status(f"Saved screen recording: {os.path.basename(self.rec_file or 'iphone_rec.mp4')}")
            return

        _pbase = _pym_base_cmd()
        pym = _pbase[0]
        out_vid = os.path.join(os.getcwd(), f"iphone_rec_{int(time.time())}.mp4")
        udid = self.selected_udid.get()
        cmd = [pym, "developer", "dvt", "screen-recording", out_vid]
        if udid and udid != "No iOS devices found":
            cmd.extend(["--udid", udid])
        try:
            self.rec_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.rec_file = out_vid
            if hasattr(self, "rec_btn_var"):
                self.rec_btn_var.set("Stop Rec")
            self.update_status(f"Recording iPhone screen -> {os.path.basename(out_vid)}...")
        except Exception as e:
            self.update_status(f"Screen record error: {e}")

    def simulate_push_dialog(self):
        bid = self._active_bundle_id() or simpledialog.askstring("Simulate Push", "Target Bundle ID:", parent=self.root)
        if not bid:
            return
        body = simpledialog.askstring("Simulate Push", f"Notification alert text for {bid}:", initialvalue="Test Push from iosCtrl", parent=self.root)
        if not body:
            return
        _pbase = _pym_base_cmd()
        pym = _pbase[0]
        payload_file = os.path.join(tempfile.gettempdir(), f"ios_push_{os.getpid()}.json")
        with open(payload_file, "w", encoding="utf-8") as pf:
            pf.write(f'{{"aps":{{"alert":"{body}","sound":"default"}}}}')
        udid = self.selected_udid.get()
        cmd = [pym, "developer", "dvt", "simulate-push", bid, payload_file]
        if udid and udid != "No iOS devices found":
            cmd.extend(["--udid", udid])
        threading.Thread(target=lambda: (subprocess.run(cmd, capture_output=True), self.update_status(f"Sent simulated push to {bid}")), daemon=True).start()

    def battery_health_check(self):
        self.update_status("Querying iPhone battery health & cycle count...")
        def worker():
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            if not os.path.exists(pym):
                pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
            udid = self.selected_udid.get()
            cmd = [pym, "diagnostics", "battery", "single"]
            if IOSCore.is_wifi_ip_target(udid):
                cmd.extend(["--mobdev2-host", udid.split()[0]])
            elif udid and udid != "No iOS devices found":
                cmd.extend(["--udid", udid])
            res = _run_cmd_portable(cmd, timeout=10)
            raw = res.stdout.strip() or res.stderr.strip()
            if res.returncode != 0 or not raw:
                _, raw = IOSCore.run_sync("idevicediagnostics", ["diagnostics", "GasGauge"], udid=udid, use_network=self.use_wifi.get(), timeout=6)
            if not raw or ("CycleCount" not in raw and "DesignCapacity" not in raw):
                _, b_raw = IOSCore.run_sync("ideviceinfo", ["-q", "com.apple.mobile.battery"], udid=udid, use_network=self.use_wifi.get(), timeout=6)
                raw = f"{raw}\n{b_raw}" 
            report = IOSCore.parse_battery_health(raw)
            self.root.after(0, lambda: (self.diag_out.delete("1.0", "end"), self.diag_out.insert("1.0", report), self.update_status("Battery health report loaded.")))
        threading.Thread(target=worker, daemon=True).start()

    def accessibility_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS Accessibility & Appearance Overrides")
        win.geometry("420x230")
        win.resizable(False, False)

        def _set_acc(key, val):
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            if not os.path.exists(pym):
                pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
            udid = self.selected_udid.get()
            cmd = [pym, "developer", "dvt", "accessibility", "set", key, str(val)]
            if udid and udid != "No iOS devices found":
                cmd.extend(["--udid", udid])
            threading.Thread(target=lambda: (subprocess.run(cmd, capture_output=True), self.update_status(f"iOS Accessibility: {key} = {val}")), daemon=True).start()

        grid = ttk.Frame(win)
        grid.pack(fill="both", expand=True, padx=12, pady=12)
        for c in range(2):
            grid.columnconfigure(c, weight=1, uniform="ac")
        toggles = [
            ("Dark Appearance", "Appearance", "dark"),
            ("Light Appearance", "Appearance", "light"),
            ("Bold Text ON", "BoldText", "1"),
            ("Bold Text OFF", "BoldText", "0"),
            ("Reduce Motion ON", "ReduceMotion", "1"),
            ("Reduce Motion OFF", "ReduceMotion", "0"),
            ("Increase Contrast ON", "IncreaseContrast", "1"),
            ("Increase Contrast OFF", "IncreaseContrast", "0"),
        ]
        for idx, (lbl, k, v) in enumerate(toggles):
            ttk.Button(grid, text=lbl, command=lambda key=k, val=v: _set_acc(key, val)).grid(row=idx // 2, column=idx % 2, sticky="ew", padx=4, pady=4)

    def network_conditioner_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS Network Link Conditioner")
        win.geometry("380x190")
        win.resizable(False, False)
        prof_var = tk.StringVar(value="3G")
        row = ttk.Frame(win)
        row.pack(fill="x", padx=12, pady=12)
        ttk.Label(row, text="Profile:").pack(side="left")
        cb = ttk.Combobox(row, textvariable=prof_var, values=["3G", "Edge", "LTE", "DSL", "Wi-Fi", "High Latency DNS", "Very Bad Network", "100% Loss"], width=20)
        cb.pack(side="left", padx=6, fill="x", expand=True)

        def _run_nc(args, msg):
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            if not os.path.exists(pym):
                pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
            udid = self.selected_udid.get()
            cmd = [pym, "developer", "dvt", "network-conditioner"] + args
            if udid and udid != "No iOS devices found":
                cmd.extend(["--udid", udid])
            threading.Thread(target=lambda: (subprocess.run(cmd, capture_output=True), self.update_status(msg)), daemon=True).start()

        btns = ttk.Frame(win)
        btns.pack(pady=8)
        ttk.Button(btns, text="Apply Profile", command=lambda: _run_nc(["set", prof_var.get()], f"Network Conditioner: {prof_var.get()}")).pack(side="left", padx=6)
        ttk.Button(btns, text="Clear / Normal", command=lambda: _run_nc(["clear"], "Network Conditioner cleared.")).pack(side="left", padx=6)

    def check_activation_mdm(self):
        def on_info(out, rc):
            summary = IOSCore.parse_activation_mdm(out)
            self.diag_out.delete("1.0", "end")
            self.diag_out.insert("1.0", summary)
        self.run_ios_tool("ideviceinfo", [], callback=on_info, timeout=8)

    def save_screenshot_dialog(self):
        out = os.path.join(os.getcwd(), f"iphone_screen_{int(time.time())}.png")
        self.capture_preview(save_path=out)


    def launch_or_kill_app(self, action="launch"):
        bid = self._active_bundle_id()
        if not bid:
            self.update_status("Select or enter a bundle ID first.")
            return
        udid = self.selected_udid.get()
        self.update_status(f"{action.title()}ing {bid}...")
        def worker():
            sub = "pkill" if action == "kill" else "launch"
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            if not os.path.exists(pym):
                pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
            cmd = [pym, "developer", "dvt", sub, bid]
            if IOSCore.is_wifi_ip_target(udid):
                self.update_status("Note: iOS 17+ DVT Launch/Kill requires USB connection (Specs, App Load/Install, Backup & Logs work over Wi-Fi).")
                return
            if udid and udid != "No iOS devices found":
                cmd.extend(["--udid", udid])
            if IOSCore.is_tunneld_running():
                cmd.extend(["--tunnel", udid if (udid and udid != "No iOS devices found") else ""])
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            out = (res.stdout or res.stderr or "").strip()
            if res.returncode == 0:
                self.update_status(out or f"{action.title()}ed {bid}")
            else:
                err_line = out.splitlines()[-1] if out else f"Failed to {action} {bid}"
                self.update_status(f"Error ({action} {bid}): {err_line} | {out}")
        threading.Thread(target=worker, daemon=True).start()
        l_ctrl = ttk.Frame(self.tab_logs)
        l_ctrl.pack(fill="x", padx=6, pady=6)
        ttk.Button(l_ctrl, text="Start", width=7, command=self.start_syslog).pack(side="left", padx=2)
        ttk.Button(l_ctrl, text="Stop", width=7, command=self.stop_syslog).pack(side="left", padx=2)
        ttk.Button(l_ctrl, text="Clear", width=7, command=lambda: self.syslog_text.delete("1.0", "end")).pack(side="left", padx=2)
        ttk.Label(l_ctrl, text="Filter:").pack(side="left", padx=(8, 4))
        ttk.Entry(l_ctrl, textvariable=self.syslog_filter).pack(side="left", fill="x", expand=True)
        self.syslog_text = tk.Text(self.tab_logs, wrap="none", font=("DejaVu Sans Mono", 9), bg="#141414", fg="#00ff66", relief="flat", padx=6, pady=6)
        self.syslog_text.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        bot_bar = ttk.Frame(self.root)
        bot_bar.pack(side="bottom", fill="x", padx=8, pady=(2, 6))
        self.status_label = ttk.Label(bot_bar, text="Ready", relief="sunken", anchor="w", padding=(6, 2))
        self.status_label.pack(side="left", fill="x", expand=True)
        ttk.Button(bot_bar, text="Scan Devices", width=13, command=self.refresh_devices).pack(side="right", padx=(6, 0))

        hints = {
            "Refresh": "Scan for USB and Wi-Fi paired iOS devices (idevice_id).",
            "Wi-Fi (-n)": "Include network-paired iOS devices on the local Wi-Fi.",
            "Trust/Pair": "Initiate pairing handshake (tap Trust on your iPhone).",
            "Specs": "Inspect iOS version, UDID, serial, CPU, and storage capacity.",
            "Theme": "Cycle UI theme: Dark -> Light -> Default.",
            "📸 Refresh": "Capture a screenshot from the connected iPhone.",
            "Save PNG": "Save a full-resolution PNG screenshot to ./iphone_screen.png.",
            "Auto (1.5s)": "Continuously refresh the iPhone screen every 1.5 seconds.",
            "Ports (iproxy)": "Forward local PC TCP ports to iOS ports over USB.",
            "Crash Logs": "Download iOS crash logs to ./ios_crash_logs/.",
            "Reboot": "Cleanly restart the connected iPhone.",
            "Shutdown": "Power off the connected iPhone.",
            "Load": "List installed user (or +Sys) iOS apps.",
            "Launch": "Launch selected bundle ID (requires iOS Developer Mode).",
            "Kill": "Terminate running app process (requires iOS Developer Mode).",
            "Install .IPA": "Sideload a signed .ipa package onto the iPhone.",
            "Uninstall": "Remove selected bundle ID from the iPhone.",
        }
        def walk(w):
            for ch in w.winfo_children():
                try:
                    t = str(ch.cget("text")).strip()
                    if t in hints:
                        ToolTip(ch, hints[t])
                except Exception:
                    pass
                walk(ch)
        walk(self.root)


    def simulate_location_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS GPS Location Spoofer")
        win.geometry("380x210")
        win.resizable(False, False)
        lat_v, lon_v = tk.StringVar(value="26.2172"), tk.StringVar(value="50.1971")
        row = ttk.Frame(win)
        row.pack(fill="x", padx=12, pady=10)
        ttk.Label(row, text="Lat:").pack(side="left")
        ttk.Entry(row, textvariable=lat_v, width=11).pack(side="left", padx=4)
        ttk.Label(row, text="Lon:").pack(side="left")
        ttk.Entry(row, textvariable=lon_v, width=11).pack(side="left", padx=4)

        def set_loc():
            udid = self.selected_udid.get()
            cmd = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3") if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")) else os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3"), "developer", "dvt", "simulate-location", "set", "--", lat_v.get().strip(), lon_v.get().strip()]
            if udid and udid != "No iOS devices found":
                cmd.extend(["--udid", udid])
            threading.Thread(target=lambda: (subprocess.run(cmd, capture_output=True), self.update_status(f"GPS set: {lat_v.get()}, {lon_v.get()}")), daemon=True).start()

        def play_gpx():
            gpx_path = filedialog.askopenfilename(title="Select GPX Route File", filetypes=[("GPX Track", "*.gpx"), ("All Files", "*.*")])
            if not gpx_path:
                return
            if self.gpx_proc:
                try:
                    self.gpx_proc.terminate()
                except Exception:
                    pass
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            if not os.path.exists(pym):
                pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
            udid = self.selected_udid.get()
            cmd = [pym, "developer", "dvt", "simulate-location", "play", gpx_path]
            if udid and udid != "No iOS devices found":
                cmd.extend(["--udid", udid])
            self.gpx_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.update_status(f"Playing GPX route: {os.path.basename(gpx_path)}")

        def clear_loc():
            if self.gpx_proc:
                try:
                    self.gpx_proc.terminate()
                except Exception:
                    pass
                self.gpx_proc = None
            udid = self.selected_udid.get()
            cmd = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3") if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")) else os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3"), "developer", "dvt", "simulate-location", "clear"]
            if udid and udid != "No iOS devices found":
                cmd.extend(["--udid", udid])
            threading.Thread(target=lambda: (subprocess.run(cmd, capture_output=True), self.update_status("GPS location reset to real hardware.")), daemon=True).start()

        btns = ttk.Frame(win)
        btns.pack(pady=8)
        ttk.Button(btns, text="Set Location", command=set_loc).pack(side="left", padx=4)
        ttk.Button(btns, text="Play GPX", command=play_gpx).pack(side="left", padx=4)
        ttk.Button(btns, text="Reset Real GPS", command=clear_loc).pack(side="left", padx=4)

    def refresh_tunnel_badge(self):
        if not hasattr(self, "tunnel_badge_var"):
            return
        up = IOSCore.is_tunneld_running()
        self._tunnel_up = up
        self.tunnel_badge_var.set("Tunnel: ON" if up else "Tunnel: OFF")
        if hasattr(self, "tunnel_badge_lbl"):
            self.tunnel_badge_lbl.configure(foreground="#51cf66" if up else "#ff6b6b")
        self.update_usb_only_button_styles()

