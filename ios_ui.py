import os, sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    def _shape_ar(text):
        if not text:
            return text
        return get_display(arabic_reshaper.reshape(str(text)))
except Exception:
    def _shape_ar(text):
        return text


def build_ui(app):
    top = ttk.Frame(app.root)
    top.pack(fill="x", padx=10, pady=(8, 2))
    ttk.Label(top, text="iPhone:", font=("DejaVu Sans", 9, "bold")).pack(side="left", padx=(0, 4))
    app.device_combo = ttk.Combobox(top, textvariable=app.selected_udid, width=26)
    app.device_combo.pack(side="left", padx=(0, 4))
    ttk.Button(top, text="Refresh", width=8, command=app.refresh_devices).pack(side="left", padx=2)
    ttk.Checkbutton(top, text="Wi-Fi (-n)", variable=app.use_wifi).pack(side="left", padx=4)
    ttk.Button(top, text="Trust/Pair", width=10, command=app.pair_device).pack(side="left", padx=2)
    ttk.Button(top, text="Specs", width=6, command=app.device_specs_dialog).pack(side="left", padx=2)
    ttk.Button(top, text="Tunnel", width=7, command=app.start_tunneld).pack(side="left", padx=2)
    ttk.Button(top, text="Wi-Fi Sync", width=10, command=app.enable_wifi_sync).pack(side="left", padx=2)
    ttk.Button(top, text="Rename", width=8, command=app.rename_device_dialog).pack(side="left", padx=2)
    app.lang_btn_var = tk.StringVar(value=_shape_ar("العربية") if getattr(app, "ui_lang", "en") == "en" else "English")
    ttk.Button(top, textvariable=app.lang_btn_var, width=8, command=app.toggle_language).pack(side="right", padx=(4, 0))
    ttk.Button(top, text="Theme", width=7, command=app.toggle_theme).pack(side="right", padx=(4, 0))
    ttk.Label(top, textvariable=app.telemetry_var, font=("DejaVu Sans Mono", 9)).pack(side="right", padx=6)
    app.tunnel_badge_var = tk.StringVar(value="Tunnel: --")
    app.tunnel_badge_lbl = ttk.Label(top, textvariable=app.tunnel_badge_var, font=("DejaVu Sans Mono", 9, "bold"))
    app.tunnel_badge_lbl.pack(side="right", padx=6)

    legend = ttk.Frame(app.root)
    legend.pack(fill="x", padx=10, pady=(0, 4))
    ttk.Label(legend, text="Shortcuts: Ctrl+R Refresh  |  Ctrl+M Media Browser  |  Ctrl+P Screen  |  Ctrl+L Syslog", font=("DejaVu Sans", 8), foreground="#8e9aaf").pack(side="left")
    ttk.Label(legend, text="Color Guide: Default = USB+Wi-Fi  |  Amber = USB Only  |  Cyan = Tunneld", font=("DejaVu Sans", 8), foreground="#8e9aaf").pack(side="right")

    bot = ttk.Frame(app.root)
    bot.pack(side="bottom", fill="x", padx=10, pady=(2, 8))
    app.status_label = ttk.Label(bot, text="Ready", relief="sunken", anchor="w", padding=(8, 3), cursor="hand2")
    app.status_label.pack(side="left", fill="x", expand=True)
    def _copy_status(evt=None):
        s = str(app.status_label.cget("text"))
        if s and not s.startswith("Copied: "):
            app.root.clipboard_clear()
            app.root.clipboard_append(s)
            app.root.update_idletasks()
            app.status_label.config(text=f"Copied: {s[:90]}")
    app.status_label.bind("<Button-1>", _copy_status)
    app.status_label.bind("<Button-3>", _copy_status)
    ttk.Button(bot, text="History", width=8, command=app.status_history_dialog).pack(side="right", padx=(6, 0))

    app.main_pane = ttk.PanedWindow(app.root, orient="horizontal")
    app.main_pane.pack(fill="both", expand=True, padx=10, pady=4)
    left = ttk.Frame(app.main_pane, width=app.sash_pos)
    app.right_col = ttk.LabelFrame(app.main_pane, text="Live iPhone Screen")
    app.main_pane.add(left, weight=1)
    app.main_pane.add(app.right_col, weight=1)
    app.root.after(150, lambda: app.main_pane.sashpos(0, app.sash_pos))

    p_ctrl = ttk.Frame(app.right_col)
    p_ctrl.pack(fill="x", padx=8, pady=6)
    ttk.Button(p_ctrl, text="Refresh Screen", command=app.capture_preview).pack(side="left", padx=(0, 4))
    ttk.Button(p_ctrl, text="Save PNG", command=app.save_screenshot_dialog).pack(side="left", padx=(0, 4))
    app.rec_btn_var = tk.StringVar(value="Record")
    ttk.Button(p_ctrl, textvariable=app.rec_btn_var, command=app.toggle_screen_record).pack(side="left")
    ttk.Checkbutton(p_ctrl, text="Auto (1.5s)", variable=app.auto_refresh, command=app.capture_preview).pack(side="right")

    app.screen_lbl = ttk.Label(app.right_col, text="Unlock iPhone & click Refresh Screen (Ctrl+P)", anchor="center", justify="center")
    app.screen_lbl.pack(expand=True, fill="both", padx=8, pady=8)

    nb = ttk.Notebook(left)
    nb.pack(fill="both", expand=True)
    app.tab_ctrl, app.tab_apps, app.tab_diag, app.tab_logs, app.tab_man = ttk.Frame(nb), ttk.Frame(nb), ttk.Frame(nb), ttk.Frame(nb), ttk.Frame(nb)
    nb.add(app.tab_ctrl, text=" Device & Media ")
    nb.add(app.tab_apps, text=" Apps & Sideload ")
    nb.add(app.tab_diag, text=" CLI & Diagnostics ")
    nb.add(app.tab_logs, text=" iOS Syslog ")
    nb.add(app.tab_man, text=" Manual ")
    pad = {"padx": 8, "pady": 6}
    media_f = ttk.LabelFrame(app.tab_ctrl, text="Files, Backups & Inspection")
    media_f.pack(fill="x", **pad)
    m_grid = ttk.Frame(media_f)
    m_grid.pack(fill="x", padx=8, pady=8)
    for c in range(2):
        m_grid.columnconfigure(c, weight=1, uniform="md")
    ttk.Button(m_grid, text="Media Browser", command=app.media_browser_dialog).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
    ttk.Button(m_grid, text="Backup", command=app.backup_device_dialog).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
    ttk.Button(m_grid, text="Mount Files", command=app.mount_ios_files).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
    ttk.Button(m_grid, text="Unmount", command=app.unmount_ios_files).grid(row=1, column=1, sticky="ew", padx=3, pady=3)
    ttk.Button(m_grid, text="Crash Logs", command=app.pull_crash_logs).grid(row=2, column=0, sticky="ew", padx=3, pady=3)
    ttk.Button(m_grid, text="Export Audit ZIP", command=app.export_full_audit_bundle).grid(row=2, column=1, sticky="ew", padx=3, pady=3)

    pow_f = ttk.LabelFrame(app.tab_ctrl, text="Developer Tunnels, Sensors & Power")
    pow_f.pack(fill="x", **pad)
    p_grid = ttk.Frame(pow_f)
    p_grid.pack(fill="x", padx=8, pady=8)
    for c in range(3):
        p_grid.columnconfigure(c, weight=1, uniform="pw")
    ttk.Button(p_grid, text="Ports (iproxy)", command=app.iproxy_dialog).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
    ttk.Button(p_grid, text="GPS Spoof", command=app.simulate_location_dialog).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
    ttk.Button(p_grid, text="Processes", command=app.process_monitor_dialog).grid(row=0, column=2, sticky="ew", padx=3, pady=3)
    app.pcap_btn_var = tk.StringVar(value="Capture PCAP")
    ttk.Button(p_grid, textvariable=app.pcap_btn_var, command=app.toggle_pcap_capture).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
    ttk.Button(p_grid, text="Profiles", command=app.profiles_manager_dialog).grid(row=1, column=1, sticky="ew", padx=3, pady=3)
    ttk.Button(p_grid, text="Web Inspect", command=app.web_inspector_dialog).grid(row=1, column=2, sticky="ew", padx=3, pady=3)
    ttk.Button(p_grid, text="Battery", command=app.battery_health_check).grid(row=2, column=0, sticky="ew", padx=3, pady=3)
    ttk.Button(p_grid, text="Net Cond", command=app.network_conditioner_dialog).grid(row=2, column=1, sticky="ew", padx=3, pady=3)
    ttk.Button(p_grid, text="Access / UI", command=app.accessibility_dialog).grid(row=2, column=2, sticky="ew", padx=3, pady=3)
    ttk.Button(p_grid, text="Sleep", command=lambda: app.run_ios_tool("idevicediagnostics", ["sleep"])).grid(row=3, column=0, sticky="ew", padx=3, pady=3)
    ttk.Button(p_grid, text="Reboot", command=lambda: app.run_ios_tool("idevicediagnostics", ["restart"])).grid(row=3, column=1, sticky="ew", padx=3, pady=3)
    ttk.Button(p_grid, text="Shutdown", command=lambda: app.run_ios_tool("idevicediagnostics", ["shutdown"]) if messagebox.askyesno("Shutdown", "Power off iPhone?") else None).grid(row=3, column=2, sticky="ew", padx=3, pady=3)

    app_f = ttk.LabelFrame(app.tab_apps, text="iOS App & .IPA Manager")
    app_f.pack(fill="x", **pad)
    a1 = ttk.Frame(app_f)
    a1.pack(fill="x", padx=8, pady=6)
    app.app_combo = ttk.Combobox(a1, textvariable=app.selected_app)
    app.app_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
    app.app_combo.bind("<KeyRelease>", app.filter_apps)
    ttk.Checkbutton(a1, text="+Sys", variable=app.include_system).pack(side="left", padx=4)
    ttk.Button(a1, text="Load", width=7, command=app.load_apps).pack(side="right")

    a2 = ttk.Frame(app_f)
    a2.pack(fill="x", padx=8, pady=(0, 8))
    for c in range(2):
        a2.columnconfigure(c, weight=1, uniform="ia")
    ttk.Button(a2, text="Launch", command=lambda: app.launch_or_kill_app("launch")).grid(row=0, column=0, sticky="ew", padx=3, pady=3)
    ttk.Button(a2, text="Kill", command=lambda: app.launch_or_kill_app("kill")).grid(row=0, column=1, sticky="ew", padx=3, pady=3)
    ttk.Button(a2, text="Install .IPA", command=app.install_ipa_dialog).grid(row=1, column=0, sticky="ew", padx=3, pady=3)
    ttk.Button(a2, text="Uninstall", command=app.uninstall_app).grid(row=1, column=1, sticky="ew", padx=3, pady=3)
    ttk.Button(a2, text="Send Push", command=app.simulate_push_dialog).grid(row=2, column=0, sticky="ew", padx=3, pady=3)
    ttk.Button(a2, text="App Icon", command=app.extract_app_icon).grid(row=2, column=1, sticky="ew", padx=3, pady=3)
    ttk.Button(a2, text="MDM / Activation", command=app.check_activation_mdm).grid(row=3, column=0, columnspan=2, sticky="ew", padx=3, pady=3)
    diag_f = ttk.LabelFrame(app.tab_diag, text="Quick Diagnostics & CLI Runner")
    diag_f.pack(fill="both", expand=True, **pad)
    p_row = ttk.Frame(diag_f)
    p_row.pack(fill="x", padx=8, pady=(6, 2))
    ttk.Label(p_row, text="Preset:").pack(side="left", padx=(0, 4))
    presets = {
        "Device Summary (ideviceinfo)": "ideviceinfo",
        "iOS Version & Build": "ideviceinfo -k ProductVersion",
        "Storage & Disk Usage": "ideviceinfo -q com.apple.disk_usage",
        "Battery GasGauge": "idevicediagnostics diagnostics GasGauge",
        "Battery Charge & Status": "ideviceinfo -q com.apple.mobile.battery",
        "Wi-Fi & Network Info": "ideviceinfo -k WiFiAddress",
        "Activation & MDM State": "ideviceinfo -k ActivationState",
        "Developer Mode Status": "ideviceinfo -q com.apple.security.mac.amfi",
        "Backup & Encryption Status": "ideviceinfo -q com.apple.mobile.backup",
        "Wi-Fi Sync & iTunes Status": "ideviceinfo -q com.apple.mobile.iTunes",
        "Installed User Apps": "ideviceinstaller list",
        "System Apps List": "pymobiledevice3 apps list --system",
        "Provisioning Profiles": "ideviceprovision list",
        "Crash Reports List": "pymobiledevice3 crash ls /",
        "Device Date & Time": "idevicedate",
        "IORegistry Power & Thermal": "idevicediagnostics ioregentry IOPMPowerSource",
    }
    preset_var = tk.StringVar(value="Device Summary (ideviceinfo)")
    pcb = ttk.Combobox(p_row, textvariable=preset_var, state="readonly", values=list(presets.keys()))
    pcb.pack(side="left", fill="x", expand=True, padx=4)
    pcb.bind("<<ComboboxSelected>>", lambda e: app.custom_cmd_var.set(presets.get(preset_var.get(), "ideviceinfo")))
    app.diag_presets = presets

    c_row = ttk.Frame(diag_f)
    c_row.pack(fill="x", padx=8, pady=4)
    c_ent = ttk.Entry(c_row, textvariable=app.custom_cmd_var)
    c_ent.pack(side="left", fill="x", expand=True, padx=(0, 4))
    c_ent.bind("<Return>", lambda e: app.run_shell_diag())
    ttk.Button(c_row, text="Run", width=7, command=app.run_shell_diag).pack(side="right")
    ttk.Button(c_row, text="+ Macro", width=8, command=app.save_custom_macro_dialog).pack(side="right", padx=2)
    app.macro_bar = ttk.Frame(diag_f)
    app.macro_bar.pack(fill="x", padx=8, pady=(0, 4))
    app.render_custom_macros()
    app.diag_out = tk.Text(diag_f, height=14, font=("DejaVu Sans Mono", 9), bg="#141414", fg="#66d9ef", relief="flat", padx=8, pady=8)
    app.diag_out.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    l_ctrl = ttk.Frame(app.tab_logs)
    l_ctrl.pack(fill="x", padx=8, pady=6)
    ttk.Button(l_ctrl, text="Start", width=6, command=app.start_syslog).pack(side="left", padx=2)
    ttk.Button(l_ctrl, text="Stop", width=6, command=app.stop_syslog).pack(side="left", padx=2)
    ttk.Button(l_ctrl, text="Clear", width=6, command=lambda: app.syslog_text.delete("1.0", "end")).pack(side="left", padx=2)
    def _save_syslog():
        out_fp = filedialog.asksaveasfilename(title="Save iOS Syslog", defaultextension=".log", filetypes=[("Log File", "*.log"), ("Text File", "*.txt")])
        if out_fp:
            with open(out_fp, "w", encoding="utf-8") as sf:
                sf.write(app.syslog_text.get("1.0", "end"))
            app.update_status(f"Saved syslog to {os.path.basename(out_fp)}")
    ttk.Button(l_ctrl, text="Save", width=6, command=_save_syslog).pack(side="left", padx=2)
    sys_ent = ttk.Entry(l_ctrl, textvariable=app.syslog_filter)
    sys_ent.pack(side="left", fill="x", expand=True, padx=4)
    app.syslog_text = tk.Text(app.tab_logs, wrap="none", font=("DejaVu Sans Mono", 9), bg="#141414", fg="#00ff66", relief="flat", padx=8, pady=8)
    app.syslog_text.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def _get_manual_path():
        fn = "USER_MANUAL_AR.md" if getattr(app, "ui_lang", "en") == "ar" else "USER_MANUAL.md"
        fp = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), fn)
        return fp if os.path.exists(fp) else os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "USER_MANUAL.md")
    m_bar = ttk.Frame(app.tab_man)
    m_bar.pack(fill="x", padx=8, pady=(6, 2))
    ttk.Label(m_bar, text="Search Manual:").pack(side="left", padx=(0, 4))
    m_q = tk.StringVar(value="")
    m_ent = ttk.Entry(m_bar, textvariable=m_q)
    m_ent.pack(side="left", fill="x", expand=True, padx=4)

    m_box = ttk.Frame(app.tab_man)
    m_box.pack(fill="both", expand=True, padx=8, pady=(2, 8))
    m_sb = ttk.Scrollbar(m_box, orient="vertical")
    m_txt = tk.Text(m_box, wrap="word", font=("DejaVu Sans", 10), bg="#161821", fg="#e6edf3", padx=14, pady=12, spacing1=2, spacing3=3, yscrollcommand=m_sb.set)
    m_sb.config(command=m_txt.yview)
    m_sb.pack(side="right", fill="y")
    m_txt.pack(side="left", fill="both", expand=True)

    m_txt.tag_configure("h1", font=("DejaVu Sans", 14, "bold"), foreground="#58a6ff", spacing1=6, spacing3=6)
    m_txt.tag_configure("h2", font=("DejaVu Sans", 11, "bold"), foreground="#79c0ff", spacing1=8, spacing3=4)
    m_txt.tag_configure("h3", font=("DejaVu Sans", 10, "bold"), foreground="#d2a8ff", spacing1=6, spacing3=2)
    m_txt.tag_configure("code", font=("DejaVu Sans Mono", 9), foreground="#a5d6ff", background="#21262d")
    m_txt.tag_configure("table", font=("DejaVu Sans Mono", 9), foreground="#8ddb8c")
    m_txt.tag_configure("bullet", foreground="#ffa657")
    m_txt.tag_configure("match", background="#9e6a03", foreground="#ffffff")

    def _render_manual():
        m_txt.config(state="normal")
        m_txt.delete("1.0", "end")
        m_path = _get_manual_path()
        if os.path.exists(m_path):
            with open(m_path, encoding="utf-8") as f:
                in_code = False
                for line in f:
                    s = line.strip()
                    if s.startswith("```"):
                        in_code = not in_code
                        continue
                    if in_code:
                        m_txt.insert("end", "  " + line, "code")
                    elif line.startswith("# "):
                        m_txt.insert("end", line[2:], "h1")
                    elif line.startswith("## "):
                        m_txt.insert("end", line[3:], "h2")
                    elif line.startswith("### "):
                        m_txt.insert("end", line[4:], "h3")
                    elif s.startswith("|"):
                        m_txt.insert("end", line, "table")
                    elif s.startswith("* ") or s.startswith("- "):
                        m_txt.insert("end", "  • ", "bullet")
                        m_txt.insert("end", (_shape_ar(s[2:]) if getattr(app, "ui_lang", "en") == "ar" else s[2:]) + chr(10))
                    else:
                        m_txt.insert("end", _shape_ar(line) if getattr(app, "ui_lang", "en") == "ar" else line)
        m_txt.config(state="disabled")

    def _search_manual(evt=None):
        m_txt.tag_remove("match", "1.0", "end")
        q = m_q.get().strip()
        if not q:
            return
        idx = "1.0"
        first = None
        while True:
            idx = m_txt.search(q, idx, nocase=True, stopindex="end")
            if not idx:
                break
            if not first:
                first = idx
            end_i = f"{idx}+{len(q)}c"
            m_txt.tag_add("match", idx, end_i)
            idx = end_i
        if first:
            m_txt.see(first)

    m_ent.bind("<Return>", _search_manual)
    m_ent.bind("<KeyRelease>", _search_manual)
    ttk.Button(m_bar, text="Find", width=6, command=_search_manual).pack(side="left", padx=2)
    ttk.Button(m_bar, text="Reload", width=7, command=_render_manual).pack(side="left", padx=2)
    app._render_manual = _render_manual
    _render_manual()

    app.root.bind("<Control-r>", lambda e: app.refresh_devices())
    app.root.bind("<F5>", lambda e: app.refresh_devices())
    app.root.bind("<Control-m>", lambda e: app.media_browser_dialog())
    app.root.bind("<Control-p>", lambda e: app.capture_preview())
    app.root.bind("<Control-l>", lambda e: (nb.select(app.tab_logs), sys_ent.focus_set()))

    apply_user_guide_tooltips(app)
    app.usb_only_buttons = []
    app.tunnel_req_buttons = []
    usb_only_labels = {"Trust/Pair", "Wi-Fi Sync", "Ports (iproxy)", "Mount Files", "Unmount", "Capture PCAP", "Stop PCAP", "Web Inspect"}
    tunnel_req_labels = {"Refresh Screen", "Save PNG", "Record", "Stop Rec", "GPS Spoof", "Processes", "Net Cond", "Access / UI", "Launch", "Kill", "Send Push", "App Icon"}
    def _collect_usb_btns(node):
        for ch in node.winfo_children():
            if isinstance(ch, ttk.Button):
                try:
                    lbl = str(ch.cget("text")).strip()
                    if lbl in usb_only_labels:
                        app.usb_only_buttons.append(ch)
                    elif lbl in tunnel_req_labels:
                        app.tunnel_req_buttons.append(ch)
                except Exception:
                    pass
            _collect_usb_btns(ch)
    _collect_usb_btns(app.root)
    if hasattr(app, "device_combo"):
        app.device_combo.bind("<<ComboboxSelected>>", lambda e: app.update_usb_only_button_styles(), add="+")
    app.update_usb_only_button_styles()
    if getattr(app, "ui_lang", "en") == "ar":
        apply_ui_language(app, "ar")


AR_TRANSLATIONS = {
    "iPhone:": "الآيفون:",
    "Refresh": "تحديث",
    "Wi-Fi (-n)": "واي فاي (-n)",
    "Trust/Pair": "وثوق / إقران",
    "Specs": "المواصفات",
    "Tunnel": "النفق",
    "Wi-Fi Sync": "مزامنة واي فاي",
    "Rename": "إعادة تسمية",
    "Theme": "المظهر",
    "History": "السجل",
    "Ready": "جاهز",
    "Live iPhone Screen": "شاشة الآيفون المباشرة",
    "Refresh Screen": "تحديث الشاشة",
    "Save PNG": "حفظ PNG",
    "Record": "تسجيل",
    "Auto (1.5s)": "تلقائي (1.5ث)",
    "Unlock iPhone & click Refresh Screen (Ctrl+P)": "افتح قفل الآيفون واضغط تحديث الشاشة (Ctrl+P)",
    " Device & Media ": " الجهاز والوسائط ",
    " Apps & Sideload ": " التطبيقات والتثبيت ",
    " CLI & Diagnostics ": " الأوامر والتشخيص ",
    " iOS Syslog ": " سجل النظام ",
    " Manual ": " الدليل ",
    "Files, Backups & Inspection": "الملفات والنسخ الاحتياطي والفحص",
    "Media Browser": "متصفح الوسائط",
    "Backup": "نسخ احتياطي",
    "Mount Files": "ربط الملفات",
    "Unmount": "فصل الملفات",
    "Crash Logs": "سجلات الأعطال",
    "Export Audit ZIP": "تصدير تقرير ZIP",
    "Developer Tunnels, Sensors & Power": "أنفاق المطورين والحساسات والطاقة",
    "Ports (iproxy)": "المنافذ (iproxy)",
    "GPS Spoof": "تزييف الموقع GPS",
    "Processes": "العمليات",
    "Capture PCAP": "التقاط الشبكة PCAP",
    "Profiles": "ملفات التعريف",
    "Web Inspect": "فحص الويب",
    "Battery": "البطارية",
    "Net Cond": "محاكي الشبكة",
    "Access / UI": "تسهيلات الاستخدام",
    "Sleep": "قفل الشاشة",
    "Reboot": "إعادة تشغيل",
    "Shutdown": "إيقاف التشغيل",
    "iOS App & .IPA Manager": "إدارة التطبيقات وملفات .IPA",
    "+Sys": "+النظام",
    "Load": "جلب",
    "Launch": "تشغيل",
    "Kill": "إنهاء",
    "Install .IPA": "تثبيت .IPA",
    "Uninstall": "إلغاء التثبيت",
    "Send Push": "إرسال إشعار",
    "App Icon": "أيقونة التطبيق",
    "MDM / Activation": "التنشيط و MDM",
    "Quick Diagnostics & CLI Runner": "التشخيص السريع وتشغيل الأوامر",
    "Preset:": "أمر جاهز:",
    "Run": "تشغيل",
    "+ Macro": "+ اختصار",
    "Start": "بدء",
    "Stop": "إيقاف",
    "Clear": "مسح",
    "Save": "حفظ",
    "Search Manual:": "بحث في الدليل:",
    "Find": "بحث",
    "Reload": "إعادة تحميل",
    "Shortcuts: Ctrl+R Refresh  |  Ctrl+M Media Browser  |  Ctrl+P Screen  |  Ctrl+L Syslog": "الاختصارات: Ctrl+R تحديث  |  Ctrl+M الوسائط  |  Ctrl+P الشاشة  |  Ctrl+L السجل",
    "Color Guide: Default = USB+Wi-Fi  |  Amber = USB Only  |  Cyan = Tunneld": "دليل الألوان: افتراضي = USB+واي فاي  |  كهرماني = USB فقط  |  سماوي = يتطلب النفق",
    "Scope:": "النطاق:",
    "Path:": "المسار:",
    "List": "عرض",
    "Open": "فتح",
    "Download": "تنزيل",
    "Upload": "رفع",
    "Delete": "حذف",
    "Files App": "تطبيق الملفات",
    "Media Root": "جذر الوسائط",
    "Backup PDFs": "ملفات PDF الاحتياطية",
    "Search All:": "بحث شامل:",
    "Find Here": "بحث هنا",
    "Find All": "بحث الكل",
    "All Apps": "كل التطبيقات",
    "Gallery": "المعرض",
    "Filter:": "تصفية:",
    "Domain:": "النطاق:",
    "Search": "بحث",
    "All Files": "كل الملفات",
    "Extract": "استخراج",
    "Run Full Backup": "نسخ احتياطي كامل",
    "Restore Backup": "استعادة نسخة احتياطية",
    "Enable Encryption": "تفعيل التشفير",
    "Disable Encryption": "إلغاء التشفير",
    "Set Location": "تعيين الموقع",
    "Play GPX": "تشغيل مسار GPX",
    "Reset Real GPS": "إعادة GPS الحقيقي",
    "Apply Profile": "تطبيق الملف",
    "Clear / Normal": "إعادة للوضع الطبيعي",
    "Refresh Open Tabs": "تحديث التبويبات المفتوحة",
    "Launch Debug Bridge": "تشغيل جسر التصحيح",
    "Install .mobileprovision": "تثبيت ملف تعريف",
    "Audit SSL / MDM": "فحص SSL / MDM",
    "Remove Selected": "حذف المحدد",
    "Forward": "تحويل المنفذ",
}



AR_TOOLTIPS = {
    "Scan for USB and Wi-Fi paired iOS devices (idevice_id).": "فحص وتحديث أجهزة الآيفون المتصلة عبر USB و Wi-Fi.",
    "Include wireless-paired iOS devices on the local network (-n).": "تضمين أجهزة الآيفون المقترنة لاسلكياً عبر الشبكة المحلية (-n).",
    "Initiate USB pairing handshake (unlock iPhone and tap Trust).": "بدء عملية الوثوق والإقران عبر USB (افتح قفل الآيفون واضغط وثوق).",
    "Inspect device model, iOS version, UDID, serial, CPU, and storage.": "عرض طراز الجهاز وإصدار iOS والرقم التسلسلي والمعالج والسعة.",
    "Toggle iOS 17+ RemoteXPC tunneld ON or OFF (127.0.0.1:49151).": "تشغيل أو إيقاف نفق المطورين RemoteXPC لنظام iOS 17+.",
    "Enable wireless pairing over USB (idevicepair wifi on) for cable-free access.": "تفعيل المزامنة والاتصال اللاسلكي عبر الواي فاي.",
    "Change the iPhone display name via idevicename.": "تغيير اسم الآيفون المعروض.",
    "Cycle UI theme: Dark -> Light -> Default (saved to ~/.ios_remote_cfg.json).": "تبديل مظهر الواجهة: داكن -> فاتح -> افتراضي.",
    "Capture a live screenshot from the unlocked iPhone display.": "التقاط صورة فورية لشاشة الآيفون المفتوحة.",
    "Save a full-resolution PNG screenshot to ./iphone_screen_<timestamp>.png.": "حفظ لقطة شاشة كاملة الدقة بصيغة PNG.",
    "Record the iPhone display to ./iphone_rec_<timestamp>.mp4 (dvt screen-recording).": "تسجيل شاشة الآيفون بالفيديو بصيغة MP4.",
    "Stop active screen recording and finalize the .mp4 video file.": "إيقاف تسجيل الشاشة وحفظ ملف الفيديو.",
    "Continuously refresh the iPhone screen preview every 1.5 seconds.": "تحديث عرض شاشة الآيفون تلقائياً كل 1.5 ثانية.",
    "Forward local PC TCP ports to iOS TCP ports over USB (iproxy).": "تحويل منافذ TCP المحلية إلى منافذ الآيفون عبر USB.",
    "Set simulated GPS coordinates, play a .gpx route, or reset real hardware GPS.": "تعيين إحداثيات GPS وهمية أو تشغيل مسار GPX أو استعادة الموقع الحقيقي.",
    "Cleanly restart the connected iPhone (idevicediagnostics restart).": "إعادة تشغيل الآيفون المتصل بأمان.",
    "Run a full unencrypted device backup to a local folder (idevicebackup2).": "إنشاء نسخة احتياطية كاملة للآيفون على الكمبيوتر.",
    "Mount shared iPhone Media/DCIM or selected app Documents sandbox via ifuse.": "ربط مجلد الوسائط أو مستندات التطبيق على نظام لينكس.",
    "Safely unmount ~/ios_mount (fusermount -u).": "فصل مجلد الآيفون المربوط بأمان.",
    "Download iOS crash reports into ./ios_crash_logs/ (idevicecrashreport).": "تنزيل وعرض سجلات أعطال النظام والتطبيقات.",
    "Power off the connected iPhone (idevicediagnostics shutdown).": "إيقاف تشغيل الآيفون المتصل.",
    "Open live CPU & RAM process monitor (dvt sysmon) with 1-click kill.": "فتح مراقب العمليات واستهلاك المعالج والذاكرة.",
    "Stream raw USB network packets to ./ios_capture_<timestamp>.pcap.": "التقاط حزم الشبكة الخام عبر USB بصيغة PCAP.",
    "Stop USB packet capture and optionally open the .pcap in Wireshark.": "إيقاف التقاط الشبكة وفتح الملف في Wireshark.",
    "Manage .mobileprovision profiles and audit SSL root / MDM profiles.": "إدارة ملفات التعريف وفحص شهادات SSL و MDM.",
    "List open Safari/WKWebView tabs and launch the Web Inspector bridge.": "عرض تبويبات سفاري المفتوحة وتشغيل فاحص الويب.",
    "Immediately lock and put the iPhone screen to sleep (idevicediagnostics sleep).": "قفل شاشة الآيفون وإدخاله في وضع السكون فوراً.",
    "Check battery cycle count, design vs. nominal capacity (mAh), and health %.": "فحص دورات شحن البطارية والسعة الفعلية ونسبة الصحة.",
    "Simulate 3G, Edge, LTE, High Latency DNS, or 100% Packet Loss on the iPhone.": "محاكاة شبكات 3G و LTE أو بطء الاتصال وفقدان الحزم.",
    "Toggle iOS Dark/Light Appearance, Bold Text, Reduce Motion, and Contrast.": "تغيير المظهر الداكن والنص العريض وتقليل الحركة والتباين.",
    "Collect specs, battery health, MDM status, apps, profiles, and crash logs into a timestamped ZIP.": "تجميع تقرير شامل للمواصفات والبطارية والتطبيقات في ملف ZIP.",
    "Browse, sort, Gallery grid, Backup PDFs, All Apps container search, preview photos/HEIC/DNG/MOV/DB/PLIST, batch download, upload, and delete.": "تصفح ومعاينة الصور والفيديوهات والملفات والنسخ الاحتياطية وتنزيلها ورفعها.",
}

def translate_tooltip(text, lang="en"):
    if lang == "ar" and text in AR_TOOLTIPS:
        return _shape_ar(AR_TOOLTIPS[text])
    return text

AR_TOOLTIPS.update({
    "Include system bundle IDs (com.apple.*) when loading installed apps.": "تضمين تطبيقات النظام عند جلب قائمة التطبيقات.",
    "List installed iOS apps via ideviceinstaller.": "جلب قائمة التطبيقات المثبتة على الآيفون.",
    "Launch the selected bundle ID on the iPhone (requires Developer Mode).": "تشغيل التطبيق المحدد على الآيفون.",
    "Terminate the running app process (requires Developer Mode).": "إغلاق وإنهاء التطبيق المحدد.",
    "Select and sideload a signed .ipa package (or drag & drop onto window).": "اختيار وتثبيت حزمة تطبيق .IPA موقعة.",
    "Uninstall the selected bundle ID from the iPhone.": "إلغاء تثبيت التطبيق المحدد من الآيفون.",
    "Send a simulated APNs push notification payload to the selected bundle ID.": "إرسال إشعار تجريبي للتطبيق المحدد.",
    "Extract the high-resolution PNG icon for the selected bundle ID.": "استخراج أيقونة التطبيق بدقة عالية بصيغة PNG.",
    "Audit ActivationState, IsSupervised, HasCloudConfiguration, and BrickState.": "فحص حالة التنشيط والإدارة عن بعد MDM.",
    "Save the current CLI command as a 1-click macro button (right-click to delete).": "حفظ الأمر الحالي كزر اختصار سريع.",
    "Execute the custom libimobiledevice / CLI diagnostic command.": "تنفيذ أمر التشخيص المدخل.",
    "Start streaming real-time iOS system logs (idevicesyslog).": "بدء عرض سجل النظام المباشر للآيفون.",
    "Stop the active iOS syslog stream.": "إيقاف بث سجل النظام.",
    "Clear all text from the iOS syslog viewer.": "مسح محتوى سجل النظام.",
    "View complete untruncated timestamped history of all status and error messages.": "عرض السجل الكامل لجميع رسائل الحالة والأخطاء.",
    "Select target iOS device UDID (or No iOS devices found).": "اختر جهاز الآيفون المستهدف.",
    "Select an installed bundle ID or type to filter loaded apps.": "اختر معرف التطبيق أو اكتب للبحث.",
    "Live iPhone screen preview (drag any .ipa file onto window to install).": "معاينة شاشة الآيفون المباشرة (اسحب ملف .ipa هنا لتثبيته).",
    "Diagnostic output console for specs, MDM audit, battery health, and CLI commands.": "شاشة عرض نتائج الفحص والتشخيص والأوامر.",
    "Real-time iOS syslog output stream (filtered by keyword).": "عرض سجلات النظام الحية للآيفون.",
    "Status bar (Click to copy full message to clipboard): Green = Ready/OK, Amber = Busy, Red = Error.": "شريط الحالة (انقر لنسخ الرسالة كاملة إلى الحافظة).",
    "Live status of iOS 17+ RemoteXPC tunneld (127.0.0.1:49151).": "حالة اتصال نفق المطورين RemoteXPC.",
    "Enter custom diagnostic CLI command or live syslog filter keyword.": "أدخل أمر تشخيص أو كلمة لتصفية السجلات.",
    "Refresh and list the contents of the current iPhone directory.": "تحديث وعرض محتويات المجلد الحالي.",
    "Open the last previewed file using your Linux system viewer (xdg-open).": "فتح الملف المعاين باستخدام عارض النظام.",
    "Download all selected files or folders from the iPhone (supports Shift/Ctrl multi-select).": "تنزيل الملفات أو المجلدات المحددة من الآيفون.",
    "Upload one or more files from your PC into the current iPhone folder (afc push).": "رفع ملفات من الكمبيوتر إلى المجلد الحالي على الآيفون.",
    "Permanently delete selected files or folders from the iPhone (afc rm).": "حذف الملفات أو المجلدات المحددة نهائياً من الآيفون.",
    "Jump to the root directory (/) of the current Scope.": "الانتقال إلى المجلد الجذري (/) للنطاق الحالي.",
    "Jump to /DCIM camera roll folders (100APPLE, etc.) containing photos and videos.": "الانتقال إلى مجلد الكاميرا /DCIM للصور والفيديوهات.",
    "Jump to /var/mobile/Media/Downloads (iTunes/media downloads).": "الانتقال إلى مجلد التنزيلات /Downloads.",
    "Jump to /Books (Apple Books synced PDFs and EPUBs).": "الانتقال إلى مجلد الكتب /Books.",
    "Jump to /Photos synced photo albums.": "الانتقال إلى ألبومات الصور المتزامنة /Photos.",
    "Jump to /Documents inside a selected app bundle ID Scope.": "الانتقال إلى مجلد المستندات /Documents للتطبيق المحدد.",
    "Switch Scope to Apple Files app (com.apple.DocumentsApp).": "التبديل إلى حاوية تطبيق الملفات (Apple Files).",
    "Switch Scope back to standard iOS Media storage (/var/mobile/Media).": "العودة إلى مجلد وسائط الآيفون الأساسي.",
    "Open a local iPhone backup (Manifest.db) to browse domains and extract Safari/Files PDFs.": "فتح نسخة احتياطية محلية (Manifest.db) لاستخراج ملفات PDF والمستندات.",
    "Recursively search all folders in the current Scope by filename, wildcard (*.pdf), or file type.": "بحث شامل في جميع المجلدات بالاسم أو الصيغة (*.pdf).",
    "Recursively search across every installed user app's HouseArrest sandbox at once.": "بحث شامل في حاويات جميع التطبيقات المثبتة دفعة واحدة.",
    "Open a 4-column visual photo thumbnail contact sheet of images in the current view.": "فتح معرض الصور المصغرة في شبكة من 4 أعمدة.",
    "Select Media (/var/mobile/Media) or an installed app bundle ID container.": "اختر مجلد الوسائط أو حاوية تطبيق مثبت.",
    "Filter search results by file category (Images, Videos, Audio, Documents, Databases, Archives).": "تصفية نتائج البحث حسب نوع الملف.",
    "Sort directory items by Folders First, Name A-Z, Name Z-A, or File Type.": "ترتيب العناصر حسب المجلدات أو الاسم أو النوع.",
    "Enter a path or search query/wildcard (e.g., *.heic, *.mov, *.pdf) and press Enter.": "أدخل مساراً أو كلمة بحث (مثل *.heic أو *.pdf) واضغط Enter.",
})

def apply_ui_language(app, lang="en", root_widget=None):
    app.ui_lang = lang
    is_ar = (lang == "ar")
    if hasattr(app, "lang_btn_var"):
        app.lang_btn_var.set("English" if is_ar else _shape_ar("العربية"))

    def _mirror_children(container):
        children = container.winfo_children()
        # 1. Mirror horizontal pack side (left <-> right)
        for ch in children:
            try:
                if ch.winfo_manager() == "pack":
                    pi = ch.pack_info()
                    side = str(pi.get("side", ""))
                    if not hasattr(ch, "_orig_pack_side"):
                        ch._orig_pack_side = side
                    orig_s = ch._orig_pack_side
                    if orig_s in ("left", "right"):
                        target_s = ("right" if orig_s == "left" else "left") if is_ar else orig_s
                        if side != target_s:
                            ch.pack_configure(side=target_s)
            except Exception:
                pass

        # 2. Mirror grid columns horizontally (col -> max_col - col - (colspan - 1))
        grid_kids = []
        max_col = 0
        for ch in children:
            try:
                if ch.winfo_manager() == "grid":
                    gi = ch.grid_info()
                    c = int(gi.get("column", 0))
                    cs = int(gi.get("columnspan", 1))
                    if not hasattr(ch, "_orig_grid_col"):
                        ch._orig_grid_col = c
                    orig_c = ch._orig_grid_col
                    max_col = max(max_col, orig_c + cs - 1)
                    grid_kids.append((ch, orig_c, cs, int(gi.get("column", 0))))
            except Exception:
                pass
        if max_col > 0:
            for ch, orig_c, cs, cur_c in grid_kids:
                target_c = (max_col - orig_c - (cs - 1)) if is_ar else orig_c
                if cur_c != target_c:
                    try:
                        ch.grid_configure(column=target_c)
                    except Exception:
                        pass

    def _walk(widget):
        if isinstance(widget, ttk.Notebook):
            for tab_id in widget.tabs():
                cur_t = widget.tab(tab_id, "text")
                en_map = getattr(widget, "_en_tabs", {})
                if tab_id not in en_map:
                    en_map[tab_id] = cur_t
                    widget._en_tabs = en_map
                base_en = en_map[tab_id]
                widget.tab(tab_id, text=_shape_ar(AR_TRANSLATIONS.get(base_en, base_en)) if is_ar else base_en)
        try:
            cur_txt = str(widget.cget("text"))
            if cur_txt:
                if not hasattr(widget, "_en_text"):
                    widget._en_text = cur_txt
                base_en = widget._en_text
                widget.configure(text=_shape_ar(AR_TRANSLATIONS.get(base_en, base_en)) if is_ar else base_en)
        except Exception:
            pass
        if isinstance(widget, (ttk.Label, tk.Label, ttk.Entry, tk.Entry, ttk.Combobox)):
            try:
                if not hasattr(widget, "_orig_justify"):
                    widget._orig_justify = str(widget.cget("justify") or "left")
                widget.configure(justify="right" if is_ar else widget._orig_justify)
            except Exception:
                pass
            if isinstance(widget, (ttk.Label, tk.Label)):
                try:
                    if not hasattr(widget, "_orig_anchor"):
                        widget._orig_anchor = str(widget.cget("anchor") or "w")
                    if widget._orig_anchor != "center":
                        widget.configure(anchor="e" if is_ar else widget._orig_anchor)
                except Exception:
                    pass
        if isinstance(widget, tk.Text):
            try:
                widget.tag_configure("rtl", justify="right")
                if is_ar:
                    widget.tag_add("rtl", "1.0", "end")
                else:
                    widget.tag_remove("rtl", "1.0", "end")
            except Exception:
                pass
        _mirror_children(widget)
        for ch in widget.winfo_children():
            _walk(ch)

    _walk(root_widget or app.root)
    if root_widget is None:
        for tp_obj in getattr(app, "tooltips", []):
            if not hasattr(tp_obj, "_en_tip"):
                tp_obj._en_tip = tp_obj.text
            tp_obj.text = translate_tooltip(tp_obj._en_tip, lang)
        if hasattr(app, "_render_manual"):
            app._render_manual()

def attach_wifi_sync_controls(app, parent):
    import tkinter as tk
    from tkinter import ttk
    box = ttk.Frame(parent)
    app.wifi_sync_var = tk.BooleanVar(value=False)
    app.wifi_sync_chk = ttk.Checkbutton(box, text="Wi-Fi Sync", variable=app.wifi_sync_var, command=app.toggle_wifi_sync)
    app.wifi_sync_chk.pack(side=tk.LEFT, padx=(0, 6))
    return box

def attach_device_info_controls(app, parent):
    import tkinter as tk
    from tkinter import ttk
    box = ttk.Frame(parent)
    app.device_name_var = tk.StringVar(value="")
    app.device_status_var = tk.StringVar(value="Activation: Unknown | Supervised: false")
    ttk.Label(box, text="Name:").pack(side=tk.LEFT, padx=(0, 4))
    app.device_name_entry = ttk.Entry(box, textvariable=app.device_name_var, width=18)
    app.device_name_entry.pack(side=tk.LEFT, padx=(0, 4))
    app.rename_device_btn = ttk.Button(box, text="Rename", command=app.rename_ios_device)
    app.rename_device_btn.pack(side=tk.LEFT, padx=(0, 4))
    app.refresh_info_btn = ttk.Button(box, text="Inspect Status", command=app.refresh_device_status)
    app.refresh_info_btn.pack(side=tk.LEFT, padx=(0, 6))
    ttk.Label(box, textvariable=app.device_status_var).pack(side=tk.LEFT)
    return box

def attach_ifuse_browser_controls(app, parent):
    import tkinter as tk
    from tkinter import ttk
    box = ttk.Frame(parent)
    app.ifuse_bundle_var = tk.StringVar(value="")
    app.ifuse_mount_var = tk.StringVar(value="/tmp/iosctrl_mnt")
    ttk.Label(box, text="Bundle ID:").pack(side=tk.LEFT, padx=(0, 4))
    app.ifuse_bundle_entry = ttk.Entry(box, textvariable=app.ifuse_bundle_var, width=18)
    app.ifuse_bundle_entry.pack(side=tk.LEFT, padx=(0, 4))
    app.ifuse_mount_btn = ttk.Button(box, text="Mount & Open", command=app.mount_and_open_ifuse)
    app.ifuse_mount_btn.pack(side=tk.LEFT, padx=(0, 4))
    app.ifuse_unmount_btn = ttk.Button(box, text="Unmount", command=app.unmount_ifuse)
    app.ifuse_unmount_btn.pack(side=tk.LEFT)
    return box

def attach_ipa_drop_target(app, widget):
    """Attach tkinterdnd2 file-drop binding if available on the target widget."""
    try:
        widget.drop_target_register("DND_Files")
        widget.dnd_bind("<<Drop>>", app.on_ipa_drop)
        return True
    except Exception:
        return False

def attach_backup_controls(app, parent):
    import tkinter as tk
    from tkinter import ttk
    box = ttk.Frame(parent)
    app.backup_dir_var = tk.StringVar(value="/tmp/iosctrl_backups")
    app.full_backup_var = tk.BooleanVar(value=False)
    ttk.Label(box, text="Backup Dir:").pack(side=tk.LEFT, padx=(0, 4))
    app.backup_dir_entry = ttk.Entry(box, textvariable=app.backup_dir_var, width=22)
    app.backup_dir_entry.pack(side=tk.LEFT, padx=(0, 4))
    app.full_backup_chk = ttk.Checkbutton(box, text="Full", variable=app.full_backup_var)
    app.full_backup_chk.pack(side=tk.LEFT, padx=(0, 4))
    app.start_backup_btn = ttk.Button(box, text="Start Backup", command=app.start_ios_backup)
    app.start_backup_btn.pack(side=tk.LEFT)
    return box

def attach_syslog_controls(app, parent):
    import tkinter as tk
    from tkinter import ttk
    box = ttk.Frame(parent)
    app.syslog_filter_var = tk.StringVar(value="")
    ttk.Label(box, text="Syslog Filter:").pack(side=tk.LEFT, padx=(0, 4))
    app.syslog_filter_entry = ttk.Entry(box, textvariable=app.syslog_filter_var, width=18)
    app.syslog_filter_entry.pack(side=tk.LEFT, padx=(0, 4))
    app.start_syslog_btn = ttk.Button(box, text="Start Syslog", command=app.start_syslog_stream)
    app.start_syslog_btn.pack(side=tk.LEFT, padx=(0, 4))
    app.stop_syslog_btn = ttk.Button(box, text="Stop Syslog", command=app.stop_syslog_stream)
    app.stop_syslog_btn.pack(side=tk.LEFT)
    return box

def attach_restore_controls(app, parent):
    import tkinter as tk
    from tkinter import ttk
    box = ttk.Frame(parent)
    app.restore_dir_var = tk.StringVar(value="/tmp/iosctrl_backups")
    app.restore_reboot_var = tk.BooleanVar(value=True)
    ttk.Label(box, text="Restore Dir:").pack(side=tk.LEFT, padx=(0, 4))
    app.restore_dir_entry = ttk.Entry(box, textvariable=app.restore_dir_var, width=22)
    app.restore_dir_entry.pack(side=tk.LEFT, padx=(0, 4))
    app.restore_reboot_chk = ttk.Checkbutton(box, text="Reboot", variable=app.restore_reboot_var)
    app.restore_reboot_chk.pack(side=tk.LEFT, padx=(0, 4))
    app.start_restore_btn = ttk.Button(box, text="Restore Backup", command=app.start_ios_restore)
    app.start_restore_btn.pack(side=tk.LEFT)
    return box

def attach_manual_controls(app, parent):
    from tkinter import ttk
    box = ttk.Frame(parent)
    app.open_manual_btn = ttk.Button(box, text="User Manual", command=app.open_user_manual)
    app.open_manual_btn.pack(side=tk.LEFT)
    return box

def attach_manual_viewer_controls(app, parent):
    import tkinter as tk
    from tkinter import ttk
    box = ttk.Frame(parent)
    app.manual_search_var = tk.StringVar(value="")
    ttk.Label(box, text="Manual Search:").pack(side=tk.LEFT, padx=(0, 4))
    app.manual_search_entry = ttk.Entry(box, textvariable=app.manual_search_var, width=20)
    app.manual_search_entry.pack(side=tk.LEFT, padx=(0, 4))
    app.manual_filter_btn = ttk.Button(box, text="Filter Manual", command=app.filter_user_manual)
    app.manual_filter_btn.pack(side=tk.LEFT, padx=(0, 4))
    app.manual_reload_btn = ttk.Button(box, text="Reload Manual", command=app.reload_user_manual)
    app.manual_reload_btn.pack(side=tk.LEFT)
    return box

def attach_device_tools_controls(app, parent):
    import tkinter as tk
    from tkinter import ttk
    box = ttk.Frame(parent)
    app.bundle_id_var = tk.StringVar(value="")
    ttk.Label(box, text="Bundle ID:").pack(side=tk.LEFT, padx=(0, 4))
    app.bundle_id_entry = ttk.Entry(box, textvariable=app.bundle_id_var, width=22)
    app.bundle_id_entry.pack(side=tk.LEFT, padx=(0, 4))
    app.list_apps_btn = ttk.Button(box, text="List Apps", command=app.list_installed_apps)
    app.list_apps_btn.pack(side=tk.LEFT, padx=(0, 4))
    app.uninstall_app_btn = ttk.Button(box, text="Uninstall App", command=app.uninstall_ios_app)
    app.uninstall_app_btn.pack(side=tk.LEFT, padx=(0, 4))
    app.screenshot_btn = ttk.Button(box, text="Screenshot", command=app.capture_ios_screenshot)
    app.screenshot_btn.pack(side=tk.LEFT, padx=(0, 4))
    app.reboot_btn = ttk.Button(box, text="Reboot Device", command=app.reboot_ios_device)
    app.reboot_btn.pack(side=tk.LEFT)
    return box


def apply_user_guide_tooltips(app):
    from iphone_remote import ToolTip
    app.tooltips = []
    guide_map = {
        "Refresh": "Scan for USB and Wi-Fi paired iOS devices (idevice_id).",
        "Wi-Fi (-n)": "Include wireless-paired iOS devices on the local network (-n).",
        "Trust/Pair": "Initiate USB pairing handshake (unlock iPhone and tap Trust).",
        "Specs": "Inspect device model, iOS version, UDID, serial, CPU, and storage.",
        "Tunnel": "Toggle iOS 17+ RemoteXPC tunneld ON or OFF (127.0.0.1:49151).",
        "Wi-Fi Sync": "Enable wireless pairing over USB (idevicepair wifi on) for cable-free access.",
        "Rename": "Change the iPhone display name via idevicename.",
        "Theme": "Cycle UI theme: Dark -> Light -> Default (saved to ~/.ios_remote_cfg.json).",
        "Refresh Screen": "Capture a live screenshot from the unlocked iPhone display.",
        "Save PNG": "Save a full-resolution PNG screenshot to ./iphone_screen_<timestamp>.png.",
        "Record": "Record the iPhone display to ./iphone_rec_<timestamp>.mp4 (dvt screen-recording).",
        "Stop Rec": "Stop active screen recording and finalize the .mp4 video file.",
        "Auto (1.5s)": "Continuously refresh the iPhone screen preview every 1.5 seconds.",
        "Ports (iproxy)": "Forward local PC TCP ports to iOS TCP ports over USB (iproxy).",
        "GPS Spoof": "Set simulated GPS coordinates, play a .gpx route, or reset real hardware GPS.",
        "Reboot": "Cleanly restart the connected iPhone (idevicediagnostics restart).",
        "Backup": "Run a full unencrypted device backup to a local folder (idevicebackup2).",
        "Mount Files": "Mount shared iPhone Media/DCIM or selected app Documents sandbox via ifuse.",
        "Unmount": "Safely unmount ~/ios_mount (fusermount -u).",
        "Crash Logs": "Download iOS crash reports into ./ios_crash_logs/ (idevicecrashreport).",
        "Shutdown": "Power off the connected iPhone (idevicediagnostics shutdown).",
        "Processes": "Open live CPU & RAM process monitor (dvt sysmon) with 1-click kill.",
        "Capture PCAP": "Stream raw USB network packets to ./ios_capture_<timestamp>.pcap.",
        "Stop PCAP": "Stop USB packet capture and optionally open the .pcap in Wireshark.",
        "Profiles": "Manage .mobileprovision profiles and audit SSL root / MDM profiles.",
        "Web Inspect": "List open Safari/WKWebView tabs and launch the Web Inspector bridge.",
        "Sleep": "Immediately lock and put the iPhone screen to sleep (idevicediagnostics sleep).",
        "Battery": "Check battery cycle count, design vs. nominal capacity (mAh), and health %.",
        "Net Cond": "Simulate 3G, Edge, LTE, High Latency DNS, or 100% Packet Loss on the iPhone.",
        "Access / UI": "Toggle iOS Dark/Light Appearance, Bold Text, Reduce Motion, and Contrast.",
        "Export Audit ZIP": "Collect specs, battery health, MDM status, apps, profiles, and crash logs into a timestamped ZIP.",
        "Media Browser": "Browse, sort, Gallery grid, Backup PDFs, All Apps container search, preview photos/HEIC/DNG/MOV/DB/PLIST, batch download, upload, and delete.",
        "+Sys": "Include system bundle IDs (com.apple.*) when loading installed apps.",
        "Load": "List installed iOS apps via ideviceinstaller.",
        "Launch": "Launch the selected bundle ID on the iPhone (requires Developer Mode).",
        "Kill": "Terminate the running app process (requires Developer Mode).",
        "Install .IPA": "Select and sideload a signed .ipa package (or drag & drop onto window).",
        "Uninstall": "Uninstall the selected bundle ID from the iPhone.",
        "Send Push": "Send a simulated APNs push notification payload to the selected bundle ID.",
        "App Icon": "Extract the high-resolution PNG icon for the selected bundle ID.",
        "MDM / Activation": "Audit ActivationState, IsSupervised, HasCloudConfiguration, and BrickState.",
        "+ Macro": "Save the current CLI command as a 1-click macro button (right-click to delete).",
        "Run": "Execute the custom libimobiledevice / CLI diagnostic command.",
        "Start": "Start streaming real-time iOS system logs (idevicesyslog).",
        "Stop": "Stop the active iOS syslog stream.",
        "Clear": "Clear all text from the iOS syslog viewer.",
        "History": "View complete untruncated timestamped history of all status and error messages.",
    }
    widget_tips = [
        (getattr(app, "device_combo", None), "Select target iOS device UDID (or No iOS devices found)."),
        (getattr(app, "app_combo", None), "Select an installed bundle ID or type to filter loaded apps."),
        (getattr(app, "screen_lbl", None), "Live iPhone screen preview (drag any .ipa file onto window to install)."),
        (getattr(app, "diag_out", None), "Diagnostic output console for specs, MDM audit, battery health, and CLI commands."),
        (getattr(app, "syslog_text", None), "Real-time iOS syslog output stream (filtered by keyword)."),
        (getattr(app, "status_label", None), "Status bar (Click to copy full message to clipboard): Green = Ready/OK, Amber = Busy, Red = Error."),
        (getattr(app, "tunnel_badge_lbl", None), "Live status of iOS 17+ RemoteXPC tunneld (127.0.0.1:49151)."),
    ]
    for w, tip_txt in widget_tips:
        if w is not None:
            app.tooltips.append(ToolTip(w, tip_txt))

    def _walk(node):
        for child in node.winfo_children():
            try:
                lbl = str(child.cget("text")).strip()
                if lbl in guide_map:
                    app.tooltips.append(ToolTip(child, guide_map[lbl]))
            except Exception:
                pass
            if isinstance(child, ttk.Entry) and child is not getattr(app, "app_combo", None):
                app.tooltips.append(ToolTip(child, "Enter custom diagnostic CLI command or live syslog filter keyword."))
            _walk(child)

    _walk(app.root)
    if getattr(app, "ui_lang", "en") == "ar":
        for tp_obj in getattr(app, "tooltips", []):
            if not hasattr(tp_obj, "_en_tip"):
                tp_obj._en_tip = tp_obj.text
            tp_obj.text = translate_tooltip(tp_obj._en_tip, "ar")
