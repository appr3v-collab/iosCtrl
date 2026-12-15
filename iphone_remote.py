import shutil
import json
import zipfile
import io
import os
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from PIL import Image, ImageTk
from ios_core import IOSCore
import ios_ui
from ios_specs import DeviceSpecService
from ios_syslog import SyslogStreamController

try:
    import sv_ttk
    HAS_SV_TTK = True
except ImportError:
    HAS_SV_TTK = False

class ToolTip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip_win = None
        self.after_id = None
        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def schedule(self, event=None):
        self.hide()
        self.after_id = self.widget.after(450, self.show)

    def show(self):
        if self.tip_win or not self.text:
            return
        x = self.widget.winfo_rootx() + 14
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tip_win = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        tk.Label(
            tw, text=self.text, justify="left", background="#252526",
            foreground="#f5f5f5", relief="solid", borderwidth=1,
            font=("DejaVu Sans", 9), padx=8, pady=4, wraplength=280
        ).pack()

    def hide(self, event=None):
        if self.after_id:
            self.widget.after_cancel(self.after_id)
            self.after_id = None
        if self.tip_win:
            self.tip_win.destroy()
            self.tip_win = None


class WifiSyncMixin:
    def toggle_wifi_sync(self):
        import threading
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        enabled = bool(self.wifi_sync_var.get()) if hasattr(self, "wifi_sync_var") else True
        udid = getattr(self, "selected_udid", None) or getattr(self, "current_udid", None)
        if hasattr(self, "wifi_sync_chk"):
            self.wifi_sync_chk.configure(state=tk.DISABLED)
        self.set_status(f"{'Enabling' if enabled else 'Disabling'} Wi-Fi sync...", "busy")
        threading.Thread(target=self._wifi_sync_worker, args=(enabled, udid), daemon=True).start()

    def _wifi_sync_worker(self, enabled, udid):
        import subprocess
        from ios_core import WifiSyncHelper
        cmd = WifiSyncHelper.build_wifi_toggle_command(enabled=enabled, udid=udid)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            ok, msg = WifiSyncHelper.parse_wifi_toggle_output(proc.returncode, proc.stdout, proc.stderr)
        except Exception as exc:
            ok, msg = False, str(exc)
        self._ui_call(lambda: self._on_wifi_sync_complete(enabled, ok, msg))

    def _on_wifi_sync_complete(self, enabled, ok, msg):
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        if hasattr(self, "wifi_sync_chk"):
            self.wifi_sync_chk.configure(state=tk.NORMAL)
        if ok:
            self.set_status(f"Wi-Fi sync {'enabled' if enabled else 'disabled'}: {msg}", "ok")
        else:
            if hasattr(self, "wifi_sync_var"):
                self.wifi_sync_var.set(not enabled)
            self.set_status(f"Wi-Fi sync failed: {msg}", "error")

class DeviceNameInfoMixin:
    def rename_ios_device(self):
        import threading
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        new_name = self.device_name_var.get().strip() if hasattr(self, "device_name_var") else ""
        if not new_name:
            self.set_status("Enter a device name before renaming.", "error")
            return
        udid = getattr(self, "selected_udid", None) or getattr(self, "current_udid", None)
        if hasattr(self, "rename_device_btn"):
            self.rename_device_btn.configure(state=tk.DISABLED)
        self.set_status(f"Renaming device to '{new_name}'...", "busy")
        threading.Thread(target=self._rename_device_worker, args=(new_name, udid), daemon=True).start()

    def _rename_device_worker(self, new_name, udid):
        import subprocess
        from ios_core import DeviceNameInfoHelper
        cmd = DeviceNameInfoHelper.build_rename_command(new_name=new_name, udid=udid)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            ok = proc.returncode == 0
            err = (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip()
        except Exception as exc:
            ok, err = False, str(exc)
        self._ui_call(lambda: self._on_rename_complete(new_name, ok, err))

    def _on_rename_complete(self, new_name, ok, err):
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        if hasattr(self, "rename_device_btn"):
            self.rename_device_btn.configure(state=tk.NORMAL)
        if ok:
            self.set_status(f"Device renamed to '{new_name}'.", "ok")
        else:
            self.set_status(f"Rename failed: {err}", "error")

    def refresh_device_status(self):
        import threading
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        udid = getattr(self, "selected_udid", None) or getattr(self, "current_udid", None)
        if hasattr(self, "refresh_info_btn"):
            self.refresh_info_btn.configure(state=tk.DISABLED)
        self.set_status("Reading activation and supervision status...", "busy")
        threading.Thread(target=self._refresh_status_worker, args=(udid,), daemon=True).start()

    def _refresh_status_worker(self, udid):
        import subprocess
        from ios_core import DeviceNameInfoHelper
        cmd = DeviceNameInfoHelper.build_info_command(udid=udid)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            if proc.returncode == 0:
                info = DeviceNameInfoHelper.parse_device_status(proc.stdout)
                self._ui_call(lambda: self._on_status_ready(info))
                return
            err = (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip()
        except Exception as exc:
            err = str(exc)
        self._ui_call(lambda: self._on_status_failed(err))

    def _on_status_ready(self, info):
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        if hasattr(self, "refresh_info_btn"):
            self.refresh_info_btn.configure(state=tk.NORMAL)
        if hasattr(self, "device_name_var") and info.get("device_name"):
            self.device_name_var.set(info["device_name"])
        if hasattr(self, "device_status_var"):
            self.device_status_var.set(
                f"Activation: {info.get('activation_state', 'Unknown')} | Supervised: {info.get('is_supervised', 'false')}"
            )
        self.set_status("Device activation and supervision info updated.", "ok")

    def _on_status_failed(self, err):
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        if hasattr(self, "refresh_info_btn"):
            self.refresh_info_btn.configure(state=tk.NORMAL)
        self.set_status(f"Status check failed: {err}", "error")

class IfuseBrowserMixin:
    def mount_and_open_ifuse(self):
        import os
        import subprocess
        import threading
        from ios_core import IfuseBrowserHelper
        if getattr(self, "is_closing", False):
            return
        mountpoint = getattr(self, "ifuse_mount_var", None).get().strip() if hasattr(self, "ifuse_mount_var") else "/tmp/iosctrl_mnt"
        bundle_id = getattr(self, "ifuse_bundle_var", None).get().strip() or None if hasattr(self, "ifuse_bundle_var") else None
        udid = getattr(self, "selected_udid", None) or getattr(self, "current_udid", None)
        os.makedirs(mountpoint, exist_ok=True)
        self._active_ifuse_mount = mountpoint
        self.set_status(f"Mounting {'app ' + bundle_id if bundle_id else 'Media'} at {mountpoint}...", "busy")
        threading.Thread(target=self._ifuse_mount_worker, args=(mountpoint, udid, bundle_id), daemon=True).start()

    def _ifuse_mount_worker(self, mountpoint, udid, bundle_id):
        import subprocess
        from ios_core import IfuseBrowserHelper
        cmd = IfuseBrowserHelper.build_mount_command(mountpoint=mountpoint, udid=udid, bundle_id=bundle_id)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            if proc.returncode == 0:
                subprocess.Popen(IfuseBrowserHelper.build_open_folder_command(mountpoint))
                self._ui_call(lambda: self.set_status(f"Mounted {mountpoint}", "ok"))
                return
            err = (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip()
        except Exception as exc:
            err = str(exc)
        self._ui_call(lambda: self.set_status(f"Mount failed: {err}", "error"))

    def unmount_ifuse(self):
        import subprocess
        from ios_core import IfuseBrowserHelper
        mountpoint = getattr(self, "_active_ifuse_mount", None) or (
            self.ifuse_mount_var.get().strip() if hasattr(self, "ifuse_mount_var") else "/tmp/iosctrl_mnt"
        )
        cmd = IfuseBrowserHelper.build_unmount_command(mountpoint)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if proc.returncode == 0:
                self._active_ifuse_mount = None
                self.set_status(f"Unmounted {mountpoint}", "ok")
            else:
                err = (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip()
                self.set_status(f"Unmount failed: {err}", "error")
        except Exception as exc:
            self.set_status(f"Unmount error: {exc}", "error")

class IpaSideloadMixin:
    def on_ipa_drop(self, event):
        import threading
        from ios_core import IpaSideloadHelper
        if getattr(self, "is_closing", False):
            return
        raw = getattr(event, "data", "") or ""
        first_path = raw.split()[0] if raw.split() else ""
        if not IpaSideloadHelper.is_valid_ipa_path(first_path):
            self.set_status("Drop a valid .ipa file to sideload.", "error")
            return
        udid = getattr(self, "selected_udid", None) or getattr(self, "current_udid", None)
        self.set_status(f"Installing {first_path}...", "busy")
        threading.Thread(target=self._ipa_install_worker, args=(first_path, udid), daemon=True).start()

    def _ipa_install_worker(self, ipa_path, udid):
        import subprocess
        from ios_core import IpaSideloadHelper
        cmd = IpaSideloadHelper.build_install_command(ipa_path=ipa_path, udid=udid)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if proc.returncode == 0:
                self._ui_call(lambda: self.set_status(f"Installed {ipa_path}", "ok"))
                return
            err = (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip()
        except Exception as exc:
            err = str(exc)
        self._ui_call(lambda: self.set_status(f"IPA install failed: {err}", "error"))

class BackupManagerMixin:
    def start_ios_backup(self):
        import os
        import threading
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        backup_dir = self.backup_dir_var.get().strip() if hasattr(self, "backup_dir_var") else "/tmp/iosctrl_backups"
        full_backup = bool(self.full_backup_var.get()) if hasattr(self, "full_backup_var") else False
        udid = getattr(self, "selected_udid", None) or getattr(self, "current_udid", None)
        os.makedirs(backup_dir, exist_ok=True)
        if hasattr(self, "start_backup_btn"):
            self.start_backup_btn.configure(state=tk.DISABLED)
        self.set_status(f"Starting {'full ' if full_backup else ''}backup to {backup_dir}...", "busy")
        threading.Thread(target=self._backup_worker, args=(backup_dir, udid, full_backup), daemon=True).start()

    def _backup_worker(self, backup_dir, udid, full_backup):
        import subprocess
        from ios_core import BackupManagerHelper
        cmd = BackupManagerHelper.build_backup_command(backup_dir=backup_dir, udid=udid, full_backup=full_backup)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            ok = proc.returncode == 0
            msg = (proc.stdout or proc.stderr or f"Exit code {proc.returncode}").strip()
        except Exception as exc:
            ok, msg = False, str(exc)
        self._ui_call(lambda: self._on_backup_complete(ok, msg))

    def _on_backup_complete(self, ok, msg):
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        if hasattr(self, "start_backup_btn"):
            self.start_backup_btn.configure(state=tk.NORMAL)
        if ok:
            self.set_status(f"Backup completed: {msg}", "ok")
        else:
            self.set_status(f"Backup failed: {msg}", "error")

class SyslogDiagnosticsMixin:
    def start_syslog_stream(self):
        import subprocess
        import threading
        from ios_core import SyslogDiagnosticsHelper
        if getattr(self, "is_closing", False):
            return
        if getattr(self, "_syslog_proc", None) is not None:
            return
        udid = getattr(self, "selected_udid", None) or getattr(self, "current_udid", None)
        flt = self.syslog_filter_var.get().strip() if hasattr(self, "syslog_filter_var") else ""
        cmd = SyslogDiagnosticsHelper.build_syslog_command(udid=udid, process_filter=flt or None)
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except Exception as exc:
            self.set_status(f"Syslog start failed: {exc}", "error")
            return
        self._syslog_proc = proc
        self._syslog_stop = False
        self.set_status("Streaming iOS syslog...", "busy")
        threading.Thread(target=self._syslog_reader_worker, args=(proc, flt), daemon=True).start()

    def _syslog_reader_worker(self, proc, keyword):
        from ios_core import SyslogDiagnosticsHelper
        try:
            if proc.stdout is not None:
                for raw_line in proc.stdout:
                    if getattr(self, "_syslog_stop", False) or getattr(self, "is_closing", False):
                        break
                    line = raw_line.rstrip("\r\n")
                    if SyslogDiagnosticsHelper.matches_filter(line, keyword):
                        self._ui_call(lambda l=line: self._on_syslog_line(l))
        finally:
            try:
                proc.terminate()
            except Exception:
                pass
            self._syslog_proc = None
            self._ui_call(lambda: self.set_status("Syslog stream stopped.", "ok"))

    def _on_syslog_line(self, line):
        if hasattr(self, "append_log"):
            self.append_log(line)

    def stop_syslog_stream(self):
        self._syslog_stop = True
        proc = getattr(self, "_syslog_proc", None)
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass

class BackupRestoreMixin:
    def start_ios_restore(self):
        import os
        import threading
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        restore_dir = self.restore_dir_var.get().strip() if hasattr(self, "restore_dir_var") else "/tmp/iosctrl_backups"
        reboot = bool(self.restore_reboot_var.get()) if hasattr(self, "restore_reboot_var") else True
        udid = getattr(self, "selected_udid", None) or getattr(self, "current_udid", None)
        if not os.path.isdir(restore_dir):
            self.set_status(f"Restore directory not found: {restore_dir}", "error")
            return
        if hasattr(self, "start_restore_btn"):
            self.start_restore_btn.configure(state=tk.DISABLED)
        self.set_status(f"Starting backup restore from {restore_dir}...", "busy")
        threading.Thread(target=self._restore_worker, args=(restore_dir, udid, reboot), daemon=True).start()

    def _restore_worker(self, restore_dir, udid, reboot):
        import subprocess
        from ios_core import BackupRestoreHelper
        cmd = BackupRestoreHelper.build_restore_command(backup_dir=restore_dir, udid=udid, reboot=reboot)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
            ok = proc.returncode == 0
            msg = (proc.stdout or proc.stderr or f"Exit code {proc.returncode}").strip()
        except Exception as exc:
            ok, msg = False, str(exc)
        self._ui_call(lambda: self._on_restore_complete(ok, msg))

    def _on_restore_complete(self, ok, msg):
        import tkinter as tk
        if getattr(self, "is_closing", False):
            return
        if hasattr(self, "start_restore_btn"):
            self.start_restore_btn.configure(state=tk.NORMAL)
        if ok:
            self.set_status(f"Restore completed: {msg}", "ok")
        else:
            self.set_status(f"Restore failed: {msg}", "error")


class UserManualMixin:
    def open_user_manual(self):
        import tkinter as tk
        from tkinter import scrolledtext
        from ios_core import UserManualHelper
        if getattr(self, "is_closing", False):
            return
        content = UserManualHelper.load_manual_text()
        win = tk.Toplevel(getattr(self, "root", None))
        win.title("iosCtrl User Manual")
        win.geometry("760x520")
        txt = scrolledtext.ScrolledText(win, wrap=tk.WORD)
        txt.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        txt.insert(tk.END, content)
        txt.configure(state=tk.DISABLED)
        if hasattr(self, "set_status"):
            self.set_status("Opened User Manual viewer.", "ok")
        return win

class ManualViewerSearchMixin:
    def _set_manual_viewer_text(self, content: str):
        import tkinter as tk
        txt = getattr(self, "_manual_text_widget", None)
        if txt is not None:
            txt.configure(state=tk.NORMAL)
            txt.delete("1.0", tk.END)
            txt.insert(tk.END, content)
            txt.configure(state=tk.DISABLED)

    def filter_user_manual(self):
        from ios_core import ManualViewerHelper, UserManualHelper
        if getattr(self, "is_closing", False):
            return
        query = self.manual_search_var.get() if hasattr(self, "manual_search_var") else ""
        raw_text = getattr(self, "_manual_raw_text", None)
        if raw_text is None:
            raw_text = UserManualHelper.load_manual_text()
            self._manual_raw_text = raw_text
        filtered = ManualViewerHelper.filter_manual_text(raw_text, query)
        self._set_manual_viewer_text(filtered)
        if hasattr(self, "set_status"):
            self.set_status("Filtered User Manual text.", "ok")
        return filtered

    def reload_user_manual(self):
        from ios_core import UserManualHelper
        if getattr(self, "is_closing", False):
            return
        fresh = UserManualHelper.load_manual_text()
        self._manual_raw_text = fresh
        self._set_manual_viewer_text(fresh)
        if hasattr(self, "set_status"):
            self.set_status("Reloaded User Manual from disk.", "ok")
        return fresh

class DeviceToolsMixin:
    def _run_device_tool_worker(self, cmd: list[str], success_msg: str):
        import subprocess
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if getattr(self, "is_closing", False):
                return
            if res.returncode == 0:
                if res.stdout and hasattr(self, "append_log"):
                    self._ui_call(lambda: self.append_log(res.stdout.strip()))
                if hasattr(self, "set_status"):
                    self._ui_call(lambda: self.set_status(success_msg, "ok"))
            else:
                err = (res.stderr or res.stdout or f"Exit code {res.returncode}").strip()
                if hasattr(self, "set_status"):
                    self._ui_call(lambda: self.set_status(f"Command failed: {err}", "error"))
        except Exception as exc:
            if not getattr(self, "is_closing", False) and hasattr(self, "set_status"):
                self._ui_call(lambda: self.set_status(f"Device tool error: {exc}", "error"))

    def list_installed_apps(self):
        import threading
        from ios_core import DeviceToolsHelper
        if getattr(self, "is_closing", False):
            return
        udid = getattr(self, "selected_udid", None)
        cmd = DeviceToolsHelper.build_app_list_cmd(udid=udid)
        threading.Thread(
            target=self._run_device_tool_worker,
            args=(cmd, "Listed installed iOS apps."),
            daemon=True,
        ).start()

    def uninstall_ios_app(self):
        import threading
        from ios_core import DeviceToolsHelper
        if getattr(self, "is_closing", False):
            return
        bundle_id = self.bundle_id_var.get().strip() if hasattr(self, "bundle_id_var") else ""
        udid = getattr(self, "selected_udid", None)
        cmd = DeviceToolsHelper.build_app_uninstall_cmd(bundle_id=bundle_id, udid=udid)
        threading.Thread(
            target=self._run_device_tool_worker,
            args=(cmd, f"Uninstalled {bundle_id}."),
            daemon=True,
        ).start()

    def capture_ios_screenshot(self, output_path: str = "/tmp/ios_screenshot.png"):
        import threading
        from ios_core import DeviceToolsHelper
        if getattr(self, "is_closing", False):
            return
        udid = getattr(self, "selected_udid", None)
        cmd = DeviceToolsHelper.build_screenshot_cmd(output_path=output_path, udid=udid)
        threading.Thread(
            target=self._run_device_tool_worker,
            args=(cmd, f"Saved screenshot to {output_path}."),
            daemon=True,
        ).start()

    def reboot_ios_device(self):
        import threading
        from ios_core import DeviceToolsHelper
        if getattr(self, "is_closing", False):
            return
        udid = getattr(self, "selected_udid", None)
        cmd = DeviceToolsHelper.build_reboot_cmd(udid=udid)
        threading.Thread(
            target=self._run_device_tool_worker,
            args=(cmd, "Sent reboot command to device."),
            daemon=True,
        ).start()

class IOSPhoneController(UserManualMixin, ManualViewerSearchMixin, DeviceToolsMixin):
    def __init__(self, root):
        self.root = root
        self.root.title("iOS iPhone Controller")
        self.root.geometry("1000x700")
        self.root.minsize(860, 580)

        self.core = IOSCore()
        cfg = self.core.load_config()
        self.theme_mode = cfg["theme"]
        self.sash_pos = cfg["sash_pos"]
        self.custom_macros = cfg["macros"]

        self.selected_udid = tk.StringVar(value="No iOS devices found")
        self.use_wifi = tk.BooleanVar(value=True)
        self.telemetry_var = tk.StringVar(value="Bat: --% | --°C")
        self.auto_refresh = tk.BooleanVar(value=False)
        self.include_system = tk.BooleanVar(value=False)
        self.selected_app = tk.StringVar()
        self.syslog_filter = tk.StringVar()
        self.custom_cmd_var = tk.StringVar(value="ideviceinfo -s")
        self.all_apps = []

        self.preview_photo = None
        self.is_capturing = False
        self.is_closing = False
        self.after_ids = []
        self.syslog_proc = None
        self.pcap_proc = None
        self.webinspector_proc = None
        self.rec_proc = None
        self.gpx_proc = None
        self.status_history = []
        self.rec_file = None
        self.pcap_file = None
        self.iproxy_procs = []

        self.native_theme = ttk.Style().theme_use()
        self.apply_theme(self.theme_mode)
        ios_ui.build_ui(self)

        self.root.after(200, self.refresh_devices)
        self.root.after(2000, self.poll_telemetry)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def save_config(self):
        self.core.save_config({
            "theme": self.theme_mode,
            "sash_pos": self.sash_pos,
            "macros": self.custom_macros,
        })

    def apply_theme(self, mode):
        style = ttk.Style()
        if mode in ("dark", "light") and HAS_SV_TTK:
            sv_ttk.set_theme(mode)
        else:
            style.theme_use(self.native_theme)
        style.configure("TButton", padding=(4, 4))
        amber_fg = "#ffb703" if mode == "dark" else "#b45309"
        coral_fg = "#ff6b6b" if mode == "dark" else "#c92a2a"
        style.configure("USBOnly.TButton", padding=(4, 4), foreground=amber_fg)
        style.configure("TunnelReq.TButton", padding=(4, 4), foreground=coral_fg)
        if hasattr(self, "usb_only_buttons"):
            self.update_usb_only_button_styles()

    def update_usb_only_button_styles(self):
        is_wifi = IOSCore.is_wifi_ip_target(self.selected_udid.get())
        tunnel_up = getattr(self, "_tunnel_up", False)
        usb_style = "USBOnly.TButton" if is_wifi else "TButton"
        for btn in getattr(self, "usb_only_buttons", []):
            try:
                btn.configure(style=usb_style)
            except Exception:
                pass
        tun_style = "USBOnly.TButton" if is_wifi else ("TunnelReq.TButton" if not tunnel_up else "TButton")
        for btn in getattr(self, "tunnel_req_buttons", []):
            try:
                btn.configure(style=tun_style)
            except Exception:
                pass

    def toggle_theme(self):
        order = ["dark", "light", "default"] if HAS_SV_TTK else ["default"]
        nxt = order[(order.index(self.theme_mode) + 1) % len(order)] if self.theme_mode in order else order[0]
        self.theme_mode = nxt
        self.apply_theme(self.theme_mode)
        self.save_config()
        self.update_status(f"Theme switched to {self.theme_mode.title()} mode.")

    def start_tunneld(self):
        if IOSCore.is_tunneld_running():
            self.update_status("Stopping RemoteXPC tunneld...")
            def stop_worker():
                try:
                    proc = subprocess.Popen(["pkexec", "pkill", "-f", "remote tunneld"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    proc.wait(timeout=8)
                except Exception:
                    for term in ("x-terminal-emulator", "xfce4-terminal", "gnome-terminal", "xterm"):
                        if shutil.which(term):
                            subprocess.Popen([term, "-e", "sudo pkill -f 'remote tunneld'"])
                            break
                for _ in range(10):
                    if not IOSCore.is_tunneld_running():
                        self.root.after(0, self.refresh_tunnel_badge)
                        self.update_status("RemoteXPC tunneld stopped (Tunnel: OFF).")
                        return
                    time.sleep(0.4)
                self.root.after(0, self.refresh_tunnel_badge)
            threading.Thread(target=stop_worker, daemon=True).start()
            return
        pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
        if not os.path.exists(pym):
            pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
        self.update_status("Starting RemoteXPC tunneld (enter password if prompted)...")
        def worker():
            try:
                proc = subprocess.Popen(["pkexec", pym, "remote", "tunneld"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                time.sleep(1.8)
                if proc.poll() is not None and not IOSCore.is_tunneld_running():
                    err = (proc.stderr.read() if proc.stderr else "").strip()
                    for term in ("x-terminal-emulator", "xfce4-terminal", "gnome-terminal", "xterm"):
                        if shutil.which(term):
                            subprocess.Popen([term, "-e", f"sudo {pym} remote tunneld"])
                            time.sleep(2.5)
                            break
                    else:
                        self.update_status(f"Tunnel error: {err or 'Polkit agent unavailable'}")
                        return
                for _ in range(20):
                    if IOSCore.is_tunneld_running():
                        self.root.after(0, self.refresh_tunnel_badge)
                        self.update_status("RemoteXPC tunneld active on 127.0.0.1:49151.")
                        return
                    time.sleep(0.5)
                self.update_status("Tunneld launched — complete password prompt to activate.")
            except FileNotFoundError:
                self.update_status("Error: pkexec not found in PATH.")
            except Exception as e:
                self.update_status(f"Tunnel error: {e}")
        threading.Thread(target=worker, daemon=True).start()

    def update_status(self, message):
        full_msg = str(message or "").strip()
        if full_msg and not full_msg.startswith("{") and "BatteryCurrentCapacity:" not in full_msg:
            if not hasattr(self, "status_history"):
                self.status_history = []
            ts = time.strftime("%H:%M:%S")
            self.status_history.append(f"[{ts}] {full_msg}")
            if len(self.status_history) > 500:
                self.status_history = self.status_history[-500:]
        msg = full_msg[:95]
        low = full_msg.lower()
        if any(k in low for k in ("error", "failed", "not found", "invalid", "locked", "denied")):
            fg = "#ff6b6b"
        elif any(k in low for k in ("capturing", "installing", "pulling", "scanning", "forwarding", "restarting")):
            fg = "#ffd166"
        else:
            fg = "#51cf66"
        self.root.after(0, lambda: self.status_label.config(text=msg, foreground=fg))

    def status_history_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("Status & Error Message History")
        win.geometry("680x360")
        box = tk.Text(win, wrap="word", font=("DejaVu Sans Mono", 9), bg="#141414", fg="#f5f5f5", padx=10, pady=10)
        box.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        entries = getattr(self, "status_history", [])
        box.insert("1.0", "\n".join(entries) if entries else "(No status messages recorded yet)")
        box.see("end")

        def copy_all():
            content = box.get("1.0", "end").strip()
            self.root.clipboard_clear()
            self.root.clipboard_append(content)
            self.root.update_idletasks()
            self.update_status(f"Copied {len(entries)} status history entries to clipboard.")

        def clear_hist():
            self.status_history.clear()
            box.delete("1.0", "end")
            box.insert("1.0", "(History cleared)")

        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(bar, text="Copy All", command=copy_all).pack(side="left", padx=2)
        ttk.Button(bar, text="Clear History", command=clear_hist).pack(side="left", padx=4)
        ttk.Button(bar, text="Close", command=win.destroy).pack(side="right", padx=2)

    def mount_ios_files(self):
        mnt = os.path.expanduser("~/ios_mount")
        os.makedirs(mnt, exist_ok=True)
        udid = self.selected_udid.get()
        bid = self._active_bundle_id() if hasattr(self, "_active_bundle_id") else ""
        use_app = bool(bid) and messagebox.askyesno(
            "Mount Mode",
            f"Mount app sandbox for:\n{bid}\n\n(Click No to mount shared iPhone Media/DCIM instead)"
        )
        cmd = ["ifuse", mnt] + (["--documents", bid] if use_app else [])
        if udid and udid != "No iOS devices found":
            cmd.extend(["-u", udid])
        self.update_status(f"Mounting iOS files to {mnt}...")
        def worker():
            try:
                subprocess.run(["fusermount", "-u", mnt], capture_output=True)
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                if res.returncode == 0:
                    self.update_status(f"Mounted iOS files at {mnt}")
                    subprocess.Popen(["xdg-open", mnt], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    self.update_status(f"Mount failed: {res.stderr.strip() or res.stdout.strip()}")
            except FileNotFoundError:
                self.update_status("Error: ifuse not found in PATH.")
            except Exception as e:
                self.update_status(f"Mount error: {e}")
        threading.Thread(target=worker, daemon=True).start()

    def unmount_ios_files(self):
        mnt = os.path.expanduser("~/ios_mount")
        subprocess.run(["fusermount", "-u", mnt], capture_output=True)
        self.update_status(f"Unmounted {mnt}")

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
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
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
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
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
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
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

        pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
        if not os.path.exists(pym):
            pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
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

    def on_ipa_drop(self, event):
        raw = event.data.strip()
        path = raw[1:-1] if (raw.startswith("{") and raw.endswith("}")) else raw.split()[0]
        if path.lower().endswith(".ipa") and os.path.exists(path):
            self.update_status(f"Installing dropped {os.path.basename(path)}...")
            self.run_ios_tool("ideviceinstaller", ["install", path], timeout=90)
        else:
            self.update_status("Drop a valid .ipa file to sideload.")

    def render_custom_macros(self):
        if not hasattr(self, "macro_bar"):
            return
        for w in self.macro_bar.winfo_children():
            w.destroy()
        for idx, m in enumerate(self.custom_macros):
            lbl, cmd = m.get("label", "Cmd"), m.get("cmd", "")
            btn = ttk.Button(self.macro_bar, text=lbl, command=lambda c=cmd: self.run_shell_diag(c))
            btn.pack(side="left", padx=2)
            btn.bind("<Button-3>", lambda e, i=idx: (self.custom_macros.pop(i), self.save_config(), self.render_custom_macros()))

    def save_custom_macro_dialog(self):
        lbl = simpledialog.askstring("Save CLI Macro", "Macro Button Label:", parent=self.root)
        if not lbl or not lbl.strip():
            return
        cmd = simpledialog.askstring("Save CLI Macro", "CLI Command:", initialvalue=self.custom_cmd_var.get(), parent=self.root)
        if cmd and cmd.strip():
            self.custom_macros.append({"label": lbl.strip(), "cmd": cmd.strip()})
            self.save_config()
            self.render_custom_macros()
            self.update_status(f"Saved macro: {lbl.strip()}")

    def on_close(self):
        self.is_closing = True
        self.auto_refresh.set(False)
        for aid in self.after_ids:
            try:
                self.root.after_cancel(aid)
            except Exception:
                pass
        try:
            self.sash_pos = self.main_pane.sashpos(0)
            self.save_config()
        except Exception:
            pass
        for pr in [self.syslog_proc, self.pcap_proc, self.webinspector_proc, self.rec_proc, self.gpx_proc] + list(self.iproxy_procs):
            if pr:
                try:
                    pr.terminate()
                except Exception:
                    pass
        subprocess.run(["fusermount", "-u", os.path.expanduser("~/ios_mount")], capture_output=True)
        self.root.quit()
        self.root.destroy()

    def _pym_cmd_for_wifi_ip(self, tool, args, ip):
        pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
        if not os.path.exists(pym):
            pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
        if tool == "ideviceinfo":
            if "-q" in args and "com.apple.mobile.battery" in args:
                return [pym, "lockdown", "get", "com.apple.mobile.battery", "--mobdev2-host", ip]
            return [pym, "lockdown", "info", "--mobdev2-host", ip]
        if tool == "ideviceinstaller":
            if args and args[0] == "list":
                return [pym, "apps", "list", "--mobdev2-host", ip]
            if len(args) >= 2 and args[0] == "install":
                return [pym, "apps", "install", "--mobdev2-host", ip, args[1]]
            if len(args) >= 2 and args[0] == "uninstall":
                return [pym, "apps", "uninstall", "--mobdev2-host", ip, args[1]]
        if tool == "idevicediagnostics" and args:
            if args[0] == "diagnostics":
                return [pym, "diagnostics", "battery", "single", "--mobdev2-host", ip]
            return [pym, "diagnostics", args[0], "--mobdev2-host", ip]
        if tool == "idevicescreenshot" and args:
            return [pym, "developer", "dvt", "screenshot", "--mobdev2-host", ip, args[-1]]
        if tool == "idevicecrashreport" and args:
            return [pym, "crash", "pull", "--mobdev2-host", ip, args[-1]]
        if tool == "idevicebackup2" and args:
            return [pym, "backup2"] + args + ["--mobdev2-host", ip]
        if tool == "idevicename" and args:
            return [pym, "lockdown", "set-value", "DeviceName", args[0], "--mobdev2-host", ip]
        if tool == "ideviceprovision" and args:
            return [pym, "provision", "list", "--mobdev2-host", ip]
        return None

    def run_ios_tool(self, tool, args, use_udid=True, callback=None, timeout=12):
        def task():
            udid = self.selected_udid.get() if use_udid else None
            if IOSCore.is_wifi_ip_target(udid):
                ip = udid.split()[0]
                cmd = self._pym_cmd_for_wifi_ip(tool, args, ip) or IOSCore.build_cmd(tool, args, udid=ip, use_network=True)
            else:
                cmd = IOSCore.build_cmd(tool, args, udid=udid, use_network=self.use_wifi.get())
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
                out = res.stdout.strip() or res.stderr.strip()
                if res.returncode != 0 and out:
                    if IOSCore.is_device_locked(out):
                        self.update_status("Error: iPhone is passcode-locked — unlock screen & tap Trust.")
                    else:
                        self.update_status(f"Error: {out}")
                else:
                    if not callback:
                        clean_out = out.splitlines()[0] if (out and not out.lstrip().startswith(("{", "["))) else ""
                        self.update_status(clean_out or f"OK: {tool} {' '.join(args)}")
                if callback:
                    self.root.after(0, lambda o=out, rc=res.returncode: callback(o, rc))
            except FileNotFoundError:
                self.update_status(f"Error: '{tool}' not found in PATH.")
            except subprocess.TimeoutExpired:
                self.update_status(f"Error: '{tool}' timed out.")
            except Exception as e:
                self.update_status(f"Error: {e}")
        threading.Thread(target=task, daemon=True).start()

    def refresh_devices(self):
        def task():
            udids = []
            for flag in ([], ["-n"]):
                try:
                    res = subprocess.run(["idevice_id"] + flag, capture_output=True, text=True, timeout=4)
                    for u in IOSCore.parse_udids(res.stdout):
                        if u not in udids:
                            udids.append(u)
                except Exception:
                    pass
            if self.use_wifi.get() or not udids:
                try:
                    pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
                    if not os.path.exists(pym):
                        pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
                    res = subprocess.run([pym, "usbmux", "list"], capture_output=True, text=True, timeout=6)
                    for u in IOSCore.parse_pymobiledevice3_usbmux(res.stdout):
                        if u not in udids:
                            udids.append(u)
                except Exception:
                    pass
                try:
                    av = subprocess.run(["avahi-browse", "-rpt", "_apple-mobdev2._tcp"], capture_output=True, text=True, timeout=4)
                    for wdev in IOSCore.parse_avahi_wifi_devices(av.stdout):
                        if wdev not in udids:
                            udids.append(wdev)
                except Exception:
                    pass
            def update_ui():
                if udids:
                    self.device_combo["values"] = udids
                    if self.selected_udid.get() not in udids:
                        self.selected_udid.set(udids[0])
                    self.update_usb_only_button_styles()
                    self.update_status(f"Connected: {len(udids)} iOS device(s)")
                else:
                    self.device_combo["values"] = ["No iOS devices found"]
                    self.selected_udid.set("No iOS devices found")
                    self.update_status("No iOS devices found (unlock iPhone & tap Trust).")
            self.root.after(0, update_ui)
        threading.Thread(target=task, daemon=True).start()

    def poll_telemetry(self):
        if self.is_closing:
            return
        self.refresh_tunnel_badge()
        udid = self.selected_udid.get()
        if udid and udid != "No iOS devices found":
            def on_bat(out, rc):
                parsed = IOSCore.parse_battery_telemetry(out)
                if parsed:
                    self.telemetry_var.set(parsed)
                    if "--°C" in parsed:
                        def on_temp(tout, trc):
                            tinfo = IOSCore.parse_device_info(tout)
                            traw = str(tinfo.get("Temperature", "")).strip()
                            if traw.isdigit():
                                tv = int(traw)
                                cel = tv / 100.0 if tv > 1000 else tv / 10.0
                                self.telemetry_var.set(parsed.replace("--°C", f"{cel:.1f}°C"))
                        self.run_ios_tool("idevicediagnostics", ["diagnostics", "GasGauge"], callback=on_temp, timeout=6)
            self.run_ios_tool("ideviceinfo", ["-q", "com.apple.mobile.battery"], callback=on_bat, timeout=5)
        self.after_ids.append(self.root.after(20000, self.poll_telemetry))

    def enable_wifi_sync(self):
        self.update_status("Enabling Wi-Fi sync over USB...")
        pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
        if not os.path.exists(pym):
            pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
        udid = self.selected_udid.get()
        cmd = [pym, "lockdown", "wifi-connections", "on"]
        if udid and udid != "No iOS devices found":
            cmd.extend(["--udid", udid])
        def worker():
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                self.update_status("Wi-Fi sync enabled! You can unplug USB and click Refresh.")
            else:
                err = (res.stderr or res.stdout or "Failed").strip().splitlines()[-1]
                self.update_status(f"Wi-Fi Sync error: {err}")
        threading.Thread(target=worker, daemon=True).start()

    def rename_device_dialog(self):
        new_name = simpledialog.askstring("Rename iPhone", "Enter new iOS device name:", parent=self.root)
        if new_name and new_name.strip():
            clean = new_name.strip()
            self.update_status(f"Renaming iPhone to '{clean}'...")
            self.run_ios_tool("idevicename", [clean])

    def pair_device(self):
        self.update_status("Pairing device (tap 'Trust' on iPhone)...")
        self.run_ios_tool("idevicepair", ["pair"])

    def device_specs_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS Device Hardware & System Specs")
        win.geometry("480x380")
        box = tk.Text(win, font=("DejaVu Sans Mono", 10), bg="#1e1e1e", fg="#f5f5f5", relief="flat", padx=12, pady=12)
        box.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        box.insert("1.0", "Querying iOS device specifications...")

        def gather():
            udid = self.selected_udid.get()
            def _wifi_aware_run(tool, args, udid=None, use_network=True, timeout=8):
                if IOSCore.is_wifi_ip_target(udid):
                    ip = udid.split()[0]
                    pym_cmd = self._pym_cmd_for_wifi_ip(tool, args, ip)
                    if pym_cmd:
                        res = subprocess.run(pym_cmd, capture_output=True, text=True, timeout=timeout)
                        return res.returncode, (res.stdout or res.stderr or "").strip()
                return IOSCore.run_sync(tool, args, udid=udid, use_network=use_network, timeout=timeout)
            service = DeviceSpecService(_wifi_aware_run, IOSCore.parse_device_info)
            spec_report = service.collect(udid=udid, use_network=self.use_wifi.get())
            report = service.format_text(spec_report)
            def _update_box():
                try:
                    if box.winfo_exists():
                        box.delete("1.0", "end")
                        box.insert("1.0", report)
                except tk.TclError:
                    pass
            self.root.after(0, _update_box)

        threading.Thread(target=gather, daemon=True).start()
        ttk.Button(win, text="Copy Report", command=lambda: (self.root.clipboard_clear(), self.root.clipboard_append(box.get("1.0", "end").strip()), self.update_status("Specs copied to clipboard."))).pack(pady=(0, 10))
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

        pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
        if not os.path.exists(pym):
            pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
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
        pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
        if not os.path.exists(pym):
            pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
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
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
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

    def load_apps(self):
        args = ["list", "-o"] if self.include_system.get() else ["list"]
        self.update_status("Loading installed iOS apps...")

        def _apply_apps(parsed):
            self.all_apps = parsed
            labels = [lbl for _, lbl in parsed]
            self.app_combo["values"] = labels
            if labels:
                self.selected_app.set(labels[0])
            self.update_status(f"Loaded {len(parsed)} app(s).")

        def on_apps(out, rc):
            if (out or "").lstrip().startswith("{"):
                parsed = IOSCore.parse_pymobiledevice3_apps(out, include_system=self.include_system.get())
            else:
                parsed = IOSCore.parse_apps_list(out)
            if parsed:
                _apply_apps(parsed)
                return
            def fallback():
                pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
                if not os.path.exists(pym):
                    pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
                udid = self.selected_udid.get()
                cmd = [pym, "apps", "list"]
                if udid and udid != "No iOS devices found":
                    cmd.extend(["--udid", udid])
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
                fb_parsed = IOSCore.parse_pymobiledevice3_apps(res.stdout, include_system=self.include_system.get())
                self.root.after(0, lambda: _apply_apps(fb_parsed))
            threading.Thread(target=fallback, daemon=True).start()

        self.run_ios_tool("ideviceinstaller", args, callback=on_apps, timeout=15)

    def filter_apps(self, event=None):
        q = self.selected_app.get().strip().lower()
        self.app_combo["values"] = [lbl for _, lbl in self.all_apps if q in lbl.lower()] if q else [lbl for _, lbl in self.all_apps]

    def _active_bundle_id(self):
        return self.selected_app.get().strip().split(" (")[0].strip()

    def install_ipa_dialog(self):
        path = filedialog.askopenfilename(title="Select iOS .ipa Package", filetypes=[("iOS App Archive", "*.ipa"), ("All Files", "*.*")])
        if path:
            self.update_status(f"Installing {os.path.basename(path)}...")
            self.run_ios_tool("ideviceinstaller", ["install", path], timeout=90)

    def extract_app_icon(self):
        bid = self._active_bundle_id()
        if not bid:
            self.update_status("Select or type a bundle ID first.")
            return
        pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
        if not os.path.exists(pym):
            pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
        out_png = os.path.join(os.getcwd(), f"{bid}_icon.png")
        udid = self.selected_udid.get()
        cmd = [pym, "springboard", "icon", bid, out_png]
        if udid and udid != "No iOS devices found":
            cmd.extend(["--udid", udid])
        self.update_status(f"Extracting icon for {bid}...")
        def worker():
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if res.returncode == 0 and os.path.exists(out_png):
                self.update_status(f"Saved icon: {os.path.basename(out_png)}")
            else:
                self.update_status(f"Icon error: {res.stderr.strip() or res.stdout.strip()}")
        threading.Thread(target=worker, daemon=True).start()

    def uninstall_app(self):
        bid = self._active_bundle_id()
        if bid and messagebox.askyesno("Uninstall App", f"Uninstall {bid}?"):
            self.run_ios_tool("ideviceinstaller", ["uninstall", bid], callback=lambda *_: self.load_apps(), timeout=30)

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

    def iproxy_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS USB Port Forwarding (iproxy)")
        win.geometry("400x240")
        local_p, ios_p = tk.StringVar(value="2222"), tk.StringVar(value="22")
        row = ttk.Frame(win)
        row.pack(fill="x", padx=12, pady=10)
        ttk.Label(row, text="Local:").pack(side="left")
        ttk.Entry(row, textvariable=local_p, width=6).pack(side="left", padx=4)
        ttk.Label(row, text="iPhone:").pack(side="left")
        ttk.Entry(row, textvariable=ios_p, width=6).pack(side="left", padx=4)
        lst = tk.Listbox(win, height=6, bg="#1e1e1e", fg="#66d9ef", font=("DejaVu Sans Mono", 9))
        lst.pack(fill="both", expand=True, padx=12, pady=6)
        def start_t():
            lp, ip = local_p.get().strip(), ios_p.get().strip()
            if lp.isdigit() and ip.isdigit():
                udid = self.selected_udid.get()
                cmd = ["iproxy", lp, ip] + (["-u", udid] if udid and udid != "No iOS devices found" else [])
                pr = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.iproxy_procs.append(pr)
                lst.insert("end", f"127.0.0.1:{lp} -> iPhone:{ip} (PID {pr.pid})")
        ttk.Button(row, text="Forward", command=start_t).pack(side="right")

    def pull_crash_logs(self):
        out_dir = os.path.join(os.getcwd(), "ios_crash_logs")
        os.makedirs(out_dir, exist_ok=True)
        self.run_ios_tool("idevicecrashreport", ["-e", out_dir], callback=lambda *_: self.crash_logs_viewer_dialog(out_dir), timeout=25)

    def crash_logs_viewer_dialog(self, out_dir):
        win = tk.Toplevel(self.root)
        win.title("iOS Crash Logs Viewer")
        win.geometry("680x380")
        pane = ttk.PanedWindow(win, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=8, pady=8)
        lst = tk.Listbox(pane, width=28, font=("DejaVu Sans Mono", 9), bg="#1e1e1e", fg="#f5f5f5")
        view = tk.Text(pane, wrap="word", font=("DejaVu Sans Mono", 9), bg="#141414", fg="#ff6b6b", padx=8, pady=8)
        pane.add(lst, weight=1)
        pane.add(view, weight=3)
        files = sorted([f for f in os.listdir(out_dir) if f.endswith((".ips", ".crash", ".log"))]) if os.path.exists(out_dir) else []
        for fn in files:
            lst.insert("end", fn)
        if not files:
            lst.insert("end", "(No crash logs found)")

        def on_sel(evt=None):
            sel = lst.curselection()
            if not sel or sel[0] >= len(files):
                return
            fp = os.path.join(out_dir, files[sel[0]])
            with open(fp, encoding="utf-8", errors="replace") as f:
                summary = IOSCore.summarize_crash_log(f.read(), files[sel[0]])
            view.delete("1.0", "end")
            view.insert("1.0", summary)

        lst.bind("<<ListboxSelect>>", on_sel)
        if files:
            lst.selection_set(0)
            on_sel()

    def run_shell_diag(self, override=None):
        raw = (override or self.custom_cmd_var.get()).strip()
        if not raw:
            return
        parts = raw.split()
        def on_done(out, rc):
            self.diag_out.delete("1.0", "end")
            self.diag_out.insert("1.0", out or "(no output)")
        self.run_ios_tool(parts[0], parts[1:], callback=on_done, timeout=15)

    def start_syslog(self):
        if self.syslog_proc:
            return
        udid = self.selected_udid.get()
        if IOSCore.is_wifi_ip_target(udid):
            pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            if not os.path.exists(pym):
                pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
            cmd = [pym, "syslog", "live", "--mobdev2-host", udid.split()[0]]
        else:
            cmd = IOSCore.build_cmd("idevicesyslog", [], udid=udid, use_network=self.use_wifi.get())
        try:
            self.syslog_proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            self.update_status("Streaming iOS syslog...")
            def reader():
                try:
                    for line in self.syslog_proc.stdout:
                        if not self.syslog_proc or self.is_closing:
                            break
                        flt = self.syslog_filter.get().strip().lower()
                        if not flt or flt in line.lower():
                            self.root.after(0, lambda l=line: self.append_syslog(l))
                except Exception:
                    pass
            threading.Thread(target=reader, daemon=True).start()
        except FileNotFoundError:
            self.update_status("Error: idevicesyslog not found.")

    def append_syslog(self, line):
        self.syslog_text.insert("end", line)
        if int(self.syslog_text.index("end-1c").split(".")[0]) > 400:
            self.syslog_text.delete("1.0", "50.0")
        self.syslog_text.see("end")

    def stop_syslog(self):
        if self.syslog_proc:
            try:
                self.syslog_proc.terminate()
            except Exception:
                pass
            self.syslog_proc = None
            self.update_status("Stopped iOS syslog.")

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

    def backup_device_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS Backup, Encryption & Restore Manager")
        win.geometry("430x210")
        win.resizable(False, False)

        def do_backup():
            out_dir = filedialog.askdirectory(title="Select Backup Destination Folder")
            if out_dir:
                self.update_status(f"Starting iOS backup to {os.path.basename(out_dir)}...")
                self.run_ios_tool("idevicebackup2", ["backup", "--full", out_dir], timeout=300)

        def do_restore():
            src_dir = filedialog.askdirectory(title="Select Existing iOS Backup Folder to Restore")
            if src_dir and messagebox.askyesno("Confirm Restore", f"Restore backup from:\n{src_dir}\n\nDevice will reboot after restore."):
                self.run_ios_tool("idevicebackup2", ["restore", "--system", "--settings", src_dir], timeout=300)

        def set_enc(enable):
            pw = simpledialog.askstring("Backup Encryption", "Enter backup encryption password:", show="*", parent=win)
            if pw:
                mode = "on" if enable else "off"
                self.run_ios_tool("idevicebackup2", ["encryption", mode, pw], timeout=20)

        grid = ttk.Frame(win)
        grid.pack(fill="both", expand=True, padx=14, pady=14)
        for c in range(2):
            grid.columnconfigure(c, weight=1, uniform="bk")
        ttk.Button(grid, text="Run Full Backup", command=do_backup).grid(row=0, column=0, sticky="ew", padx=4, pady=6)
        ttk.Button(grid, text="Restore Backup", command=do_restore).grid(row=0, column=1, sticky="ew", padx=4, pady=6)
        ttk.Button(grid, text="Enable Encryption", command=lambda: set_enc(True)).grid(row=1, column=0, sticky="ew", padx=4, pady=6)
        ttk.Button(grid, text="Disable Encryption", command=lambda: set_enc(False)).grid(row=1, column=1, sticky="ew", padx=4, pady=6)

    def media_browser_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("iOS Universal Media & File Browser (AFC)")
        win.geometry("820x480")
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
        ttk.Entry(top, textvariable=path_var).pack(side="left", fill="x", expand=True, padx=4)

        qbar = ttk.Frame(win)
        qbar.pack(fill="x", padx=10, pady=(0, 4))
        for qpath in ("/", "/DCIM", "/Downloads", "/Books", "/Photos", "/Documents"):
            ttk.Button(qbar, text=qpath, width=10, command=lambda qp=qpath: list_dir(qp)).pack(side="left", padx=2)
        ttk.Button(qbar, text="Files App", width=10, command=lambda: (container_var.set("com.apple.DocumentsApp"), list_dir("/"))).pack(side="left", padx=2)
        ttk.Button(qbar, text="Media Root", width=10, command=lambda: (container_var.set("Media (/var/mobile/Media)"), list_dir("/"))).pack(side="left", padx=2)
        ttk.Button(qbar, text="Backup PDFs", width=11, command=lambda: open_backup_extractor()).pack(side="left", padx=2)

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
        ttk.Button(sbar, text="Find All", width=8, command=lambda: search_all_folders()).pack(side="left", padx=2)
        ttk.Button(sbar, text="All Apps", width=8, command=lambda: search_all_app_containers()).pack(side="left", padx=2)
        ttk.Button(sbar, text="Gallery", width=8, command=lambda: open_gallery_view()).pack(side="left", padx=2)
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
                return [pym, "apps", "afc", scope], tail
            return [pym, "afc"], tail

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
            base_root = "/" 
            win._list_req_id += 1
            req_id = win._list_req_id
            self.update_status(f"Searching all folders under {base_root} for '{q or '*'}' ({tfilter})...")
            def worker():
                import re
                pym, tail = _afc_base()
                res = subprocess.run(pym + ["ls", "-r", base_root] + tail, capture_output=True, text=True, timeout=30)
                ansi_re = re.compile(chr(27) + r"\[[0-9;]*m")
                matches = []
                for ln in (res.stdout or "").splitlines():
                    p_item = ansi_re.sub("", ln).strip()
                    if not p_item or p_item in (".", ".."):
                        continue
                    bname = os.path.basename(p_item.rstrip("/"))
                    if not bname:
                        continue
                    if q and q not in bname.lower() and q not in p_item.lower():
                        continue
                    if raw_q and "*" in raw_q:
                        import fnmatch
                        if not fnmatch.fnmatch(bname.lower(), raw_q):
                            continue
                    if tfilter != "All Types" and not _matches_type(bname, tfilter):
                        continue
                    matches.append((bname, p_item))
                def _fill_search():
                    if not win.winfo_exists() or req_id != win._list_req_id:
                        return
                    raw_names.clear()
                    raw_paths.clear()
                    lst.delete(0, "end")
                    for bname, full_p in matches:
                        raw_names.append(bname)
                        raw_paths.append(full_p)
                        lst.insert("end", f"{_tag_entry(bname)}  ({os.path.dirname(full_p)})")
                    self.update_status(f"Found {len(matches)} matching item(s) across all folders.")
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

        def _run_house_arrest_op(bid, op, remote_fp="/", local_fp=""):
            pym_base, _ = _afc_base()
            py_exe = os.path.join(os.path.dirname(pym_base[0]), "python")
            if not os.path.exists(py_exe):
                py_exe = sys.executable
            udid = self.selected_udid.get()
            is_wifi = IOSCore.is_wifi_ip_target(udid)
            tgt = udid.split()[0] if is_wifi else (udid if udid and udid != "No iOS devices found" else "")
            code = "\n".join([
                "import asyncio, os, json, sys",
                "from pymobiledevice3.lockdown import create_using_usbmux, create_using_mobdev2",
                "from pymobiledevice3.services.house_arrest import HouseArrestService",
                "async def walk_all(afc, root='/'):",
                "    out = []",
                "    stack = [root]",
                "    while stack:",
                "        d = stack.pop()",
                "        items = await afc.listdir(d)",
                "        for it in items:",
                "            if it in ('.', '..'): continue",
                "            fp = f'{d.rstrip("/")}/{it}' if d != '/' else f'/{it}'",
                "            st = await afc.stat(fp)",
                "            if str(st.get('st_ifmt', '')) == 'S_IFDIR':",
                "                stack.append(fp)",
                "            else:",
                "                out.append(fp)",
                "    return out",
                "async def main():",
                "    mode, tgt, bid, op, rfp, lfp = sys.argv[1:7]",
                "    ld = await create_using_mobdev2(tgt) if mode == 'wifi' else await create_using_usbmux(serial=tgt or None)",
                "    ha = await HouseArrestService.create(lockdown=ld, bundle_id=bid, documents_only=False)",
                "    try:",
                "        if op == 'ls':",
                "            print(json.dumps(await ha.listdir(rfp)))",
                "        elif op == 'walk':",
                "            print(json.dumps(await walk_all(ha, rfp)))",
                "        elif op == 'pull':",
                "            await ha.pull(rfp, lfp)",
                "            print('OK')",
                "    finally:",
                "        await ha.close()",
                "asyncio.run(main())",
            ])
            return subprocess.run([py_exe, "-c", code, "wifi" if is_wifi else "usb", tgt, bid, op, remote_fp, local_fp], capture_output=True, text=True, timeout=20)

        def search_all_app_containers():
            raw_q = search_var.get().strip().lower()
            q = raw_q.replace("*", "").strip()
            tfilter = type_var.get()
            win._list_req_id += 1
            req_id = win._list_req_id
            self.update_status("Scanning all installed user apps (InstallationProxy + HouseArrest)...")
            def worker():
                import fnmatch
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
                    "from pymobiledevice3.services.house_arrest import HouseArrestService",
                    "async def walk_all(afc, root='/'):",
                    "    out = []",
                    "    stack = [root]",
                    "    while stack:",
                    "        d = stack.pop()",
                    "        items = await afc.listdir(d)",
                    "        for it in items:",
                    "            if it in ('.', '..'): continue",
                    "            fp = f'{d.rstrip("/")}/{it}' if d != '/' else f'/{it}'",
                    "            st = await afc.stat(fp)",
                    "            if str(st.get('st_ifmt', '')) == 'S_IFDIR':",
                    "                stack.append(fp)",
                    "            else:",
                    "                out.append(fp)",
                    "    return out",
                    "async def main():",
                    "    mode, tgt = sys.argv[1:3]",
                    "    ld = await create_using_mobdev2(tgt) if mode == 'wifi' else await create_using_usbmux(serial=tgt or None)",
                    "    apps = await InstallationProxyService(ld).get_apps(application_type='User')",
                    "    found = []",
                    "    open_apps = 0",
                    "    for bid in apps.keys():",
                    "        try:",
                    "            ha = await HouseArrestService.create(lockdown=ld, bundle_id=bid, documents_only=False)",
                    "            open_apps += 1",
                    "            try:",
                    "                for fp in await walk_all(ha, '/'):",
                    "                    found.append([bid, fp])",
                    "            finally:",
                    "                await ha.close()",
                    "        except Exception:",
                    "            pass",
                    "    print(json.dumps({'total_apps': len(apps), 'open_apps': open_apps, 'files': found}))",
                    "asyncio.run(main())",
                ])
                res = subprocess.run([py_exe, "-c", code, "wifi" if is_wifi else "usb", tgt], capture_output=True, text=True, timeout=60)
                raw_out = (res.stdout or "").strip()
                payload = {}
                for ln in reversed(raw_out.splitlines()):
                    if ln.strip().startswith("{"):
                        try:
                            payload = json.loads(ln.strip())
                            break
                        except Exception:
                            pass
                total_apps = payload.get("total_apps", 0)
                open_apps = payload.get("open_apps", 0)
                all_files = payload.get("files", [])
                matches = []
                for bid, p_item in all_files:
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
                    self.update_status(f"Scanned {total_apps} user apps ({open_apps} file-sharing open): found {len(matches)} matching file(s).")
                self.root.after(0, _fill_apps)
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

        def _run_house_arrest_op(bid, op, remote_fp="/", local_fp=""):
            pym_base, _ = _afc_base()
            py_exe = os.path.join(os.path.dirname(pym_base[0]), "python")
            if not os.path.exists(py_exe):
                py_exe = sys.executable
            udid = self.selected_udid.get()
            is_wifi = IOSCore.is_wifi_ip_target(udid)
            tgt = udid.split()[0] if is_wifi else (udid if udid and udid != "No iOS devices found" else "")
            code = "\n".join([
                "import asyncio, os, json, sys",
                "from pymobiledevice3.lockdown import create_using_usbmux, create_using_mobdev2",
                "from pymobiledevice3.services.house_arrest import HouseArrestService",
                "async def walk_all(afc, root='/'):",
                "    out = []",
                "    stack = [root]",
                "    while stack:",
                "        d = stack.pop()",
                "        items = await afc.listdir(d)",
                "        for it in items:",
                "            if it in ('.', '..'): continue",
                "            fp = f'{d.rstrip("/")}/{it}' if d != '/' else f'/{it}'",
                "            st = await afc.stat(fp)",
                "            if str(st.get('st_ifmt', '')) == 'S_IFDIR':",
                "                stack.append(fp)",
                "            else:",
                "                out.append(fp)",
                "    return out",
                "async def main():",
                "    mode, tgt, bid, op, rfp, lfp = sys.argv[1:7]",
                "    ld = await create_using_mobdev2(tgt) if mode == 'wifi' else await create_using_usbmux(serial=tgt or None)",
                "    ha = await HouseArrestService.create(lockdown=ld, bundle_id=bid, documents_only=False)",
                "    try:",
                "        if op == 'ls':",
                "            print(json.dumps(await ha.listdir(rfp)))",
                "        elif op == 'walk':",
                "            print(json.dumps(await walk_all(ha, rfp)))",
                "        elif op == 'pull':",
                "            await ha.pull(rfp, lfp)",
                "            print('OK')",
                "    finally:",
                "        await ha.close()",
                "asyncio.run(main())",
            ])
            return subprocess.run([py_exe, "-c", code, "wifi" if is_wifi else "usb", tgt, bid, op, remote_fp, local_fp], capture_output=True, text=True, timeout=20)

        def search_all_app_containers():
            raw_q = search_var.get().strip().lower()
            q = raw_q.replace("*", "").strip()
            tfilter = type_var.get()
            win._list_req_id += 1
            req_id = win._list_req_id
            self.update_status("Querying installed user apps and scanning HouseArrest containers...")
            def worker():
                import fnmatch
                pym_base, tail = _afc_base()
                pym_bin = pym_base[0]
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
                matches = []
                for idx_b, bid in enumerate(bids, 1):
                    if req_id != win._list_req_id:
                        return
                    self.update_status(f"Scanning app {idx_b}/{len(bids)}: {bid}...")
                    res = _run_house_arrest_op(bid, "walk", "/")
                    raw_out = (res.stdout or "").strip()
                    if not raw_out.startswith("["):
                        continue
                    try:
                        files = json.loads(raw_out)
                    except Exception:
                        continue
                    for p_item in files:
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
                    self.update_status(f"Scanned {len(bids)} user app(s): found {len(matches)} matching file(s).")
                self.root.after(0, _fill_apps)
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
                for idx_b, bid in enumerate(bids, 1):
                    if req_id != win._list_req_id:
                        return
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
                    self.update_status(f"Scanned {len(bids)} user app(s): found {len(matches)} matching file(s).")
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
                thumb_lbl.configure(image="", text=f"Folder: {name}\n\n(Double-click to open folder)")
                return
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
                                thumb_lbl.configure(image=tk_im, text="")
                                st_fallback = stat_holder or {"st_size": os.path.getsize(local_fp), "st_ifmt": "S_IFREG"}
                                info_box.delete("1.0", "end")
                                info_box.insert("1.0", _format_afc_stat(name, remote_fp, st_fallback, vid_meta))
                                return
                        except Exception:
                            pass

                    win._thumb_img = None
                    try:
                        if low.endswith(".plist"):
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
                        thumb_lbl.configure(image="", text=preview_txt)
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
        def open_external():
            fp = getattr(win, "_last_pulled_fp", None)
            if fp and os.path.exists(fp):
                subprocess.Popen(["xdg-open", fp])
                self.update_status(f"Opened {os.path.basename(fp)} with system viewer.")
            else:
                self.update_status("Select a file first so it downloads to preview cache, then click Open File.")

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
                                lbl = tk.Label(tw, text=msg, bg="#1e293b", fg="#f8fafc", relief="solid", borderwidth=1, padx=8, pady=4, font=("DejaVu Sans", 9))
                                lbl.pack()
                                lbl.bind("<Enter>", _hide)
                                tw.lift()
                                win._active_tip = tw
                                win._active_tip_owner = w
                                win.after(4000, _hide)
                            w.unbind("<Enter>")
                            w.unbind("<Leave>")
                            w.unbind("<ButtonPress>")
                            w.bind("<Enter>", lambda e: (_enter(e), "break")[1])
                            w.bind("<Leave>", lambda e: (_hide(e), "break")[1])
                            w.bind("<ButtonPress>", lambda e: (_hide(e), "break")[1])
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
                        if hasattr(ios_ui, "attach_tooltip"):
                            ios_ui.attach_tooltip(child, tip_msg)
                        else:
                            def _bind_tip(w=child, msg=tip_msg):
                                def _enter(e):
                                    tw = tk.Toplevel(w)
                                    tw.wm_overrideredirect(True)
                                    tw.wm_geometry(f"+{e.x_root + 12}+{e.y_root + 14}")
                                    tk.Label(tw, text=msg, bg="#222222", fg="#f8f9fa", relief="solid", borderwidth=1, padx=6, pady=3, font=("DejaVu Sans", 8)).pack()
                                    w._mb_tip_win = tw
                                def _leave(e):
                                    tw = getattr(w, "_mb_tip_win", None)
                                    if tw and tw.winfo_exists():
                                        tw.destroy()
                                    w._mb_tip_win = None
                                w.bind("<Enter>", _enter, add="+")
                                w.bind("<Leave>", _leave, add="+")
                            _bind_tip()
        _attach_mb_tips()
        threading.Thread(target=_populate_scope_apps, daemon=True).start()
        list_dir("/")

    def export_full_audit_bundle(self):
        self.update_status("Generating full iOS device audit ZIP...")
        def worker():
            ts = int(time.time())
            audit_dir = os.path.join(tempfile.gettempdir(), f"ios_audit_{ts}")
            os.makedirs(audit_dir, exist_ok=True)
            udid = self.selected_udid.get()
            wifi = self.use_wifi.get()
            def _aud_run(tool, args, to=8):
                if IOSCore.is_wifi_ip_target(udid):
                    pym_cmd = self._pym_cmd_for_wifi_ip(tool, args, udid.split()[0])
                    if pym_cmd:
                        r = subprocess.run(pym_cmd, capture_output=True, text=True, timeout=to)
                        return r.returncode, (r.stdout or r.stderr or "").strip()
                return IOSCore.run_sync(tool, args, udid=udid, use_network=wifi, timeout=to)
            _, info_raw = _aud_run("ideviceinfo", [], to=8)
            _, gas_raw = _aud_run("idevicediagnostics", ["diagnostics", "GasGauge"], to=8)
            _, bat_sub = _aud_run("ideviceinfo", ["-q", "com.apple.mobile.battery"], to=6)
            bat_raw = f"{gas_raw}\n{bat_sub}"
            _, apps_raw = _aud_run("ideviceinstaller", ["list"], to=10)
            _, prof_raw = _aud_run("ideviceprovision", ["list"], to=8)
            with open(os.path.join(audit_dir, "device_info.txt"), "w", encoding="utf-8") as f:
                f.write(info_raw or "")
            with open(os.path.join(audit_dir, "mdm_activation.txt"), "w", encoding="utf-8") as f:
                f.write(IOSCore.parse_activation_mdm(info_raw))
            with open(os.path.join(audit_dir, "battery_health.txt"), "w", encoding="utf-8") as f:
                f.write(IOSCore.parse_battery_health(bat_raw))
            with open(os.path.join(audit_dir, "installed_apps.txt"), "w", encoding="utf-8") as f:
                f.write(apps_raw or "")
            with open(os.path.join(audit_dir, "provisioning_profiles.txt"), "w", encoding="utf-8") as f:
                f.write(prof_raw or "")
            zip_out = os.path.join(os.getcwd(), f"ios_audit_{ts}.zip")
            with zipfile.ZipFile(zip_out, "w", zipfile.ZIP_DEFLATED) as zf:
                for fn in os.listdir(audit_dir):
                    zf.write(os.path.join(audit_dir, fn), arcname=fn)
            self.update_status(f"Saved full audit bundle: {os.path.basename(zip_out)}")
        threading.Thread(target=worker, daemon=True).start()

if __name__ == "__main__":
    root = tk.Tk()
    app = IOSPhoneController(root)
    root.mainloop()

    def open_syslog_viewer(self):
        udid = self.selected_udid.get() if hasattr(self, "selected_udid") else None
        win = tk.Toplevel(self.root)
        win.title(f"iOS Syslog Stream - {udid or 'Default'}")
        win.geometry("760x460")

        ctrl = SyslogStreamController()
        filter_var = tk.StringVar(value="")

        top_bar = ttk.Frame(win, padding=6)
        top_bar.pack(fill="x")
        ttk.Label(top_bar, text="Filter:").pack(side="left", padx=(0, 4))
        filter_entry = ttk.Entry(top_bar, textvariable=filter_var, width=28)
        filter_entry.pack(side="left", padx=(0, 8))

        text_box = tk.Text(win, wrap="none", font=("TkFixedFont", 9))
        text_box.pack(fill="both", expand=True, padx=6, pady=4)

        def _refresh_view():
            try:
                if not win.winfo_exists() or not text_box.winfo_exists():
                    return
                matched = ctrl.get_lines(filter_text=filter_var.get())
                text_box.delete("1.0", "end")
                if matched:
                    text_box.insert("1.0", "\n".join(matched) + "\n")
                    text_box.see("end")
                win.after(250, _refresh_view)
            except tk.TclError:
                pass

        def _on_close():
            ctrl.stop()
            try:
                if win.winfo_exists():
                    win.destroy()
            except tk.TclError:
                pass

        btn_bar = ttk.Frame(win, padding=6)
        btn_bar.pack(fill="x")
        ttk.Button(btn_bar, text="Start", command=lambda: ctrl.start(udid=udid)).pack(side="left", padx=2)
        ttk.Button(btn_bar, text="Pause/Resume", command=lambda: ctrl.set_paused(not ctrl.is_paused)).pack(side="left", padx=2)
        ttk.Button(btn_bar, text="Clear", command=lambda: (ctrl.clear(), _refresh_view())).pack(side="left", padx=2)
        ttk.Button(btn_bar, text="Stop", command=ctrl.stop).pack(side="left", padx=2)

        win.protocol("WM_DELETE_WINDOW", _on_close)
        ctrl.start(udid=udid)
        win.after(250, _refresh_view)

    def start_tunneld(self):
        if IOSCore.is_tunneld_running():
            self.refresh_tunnel_badge()
            self.update_status("RemoteXPC tunneld is already running (127.0.0.1:49151).")
            return
        pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
        if not os.path.exists(pym):
            pym = os.path.expanduser("~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3")
        self.update_status("Starting RemoteXPC tunneld (enter password if prompted)...")
        def worker():
            try:
                proc = subprocess.Popen(["pkexec", pym, "remote", "tunneld"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                time.sleep(1.8)
                if proc.poll() is not None and not IOSCore.is_tunneld_running():
                    err = (proc.stderr.read() if proc.stderr else "").strip()
                    for term in ("x-terminal-emulator", "xfce4-terminal", "gnome-terminal", "xterm"):
                        if shutil.which(term):
                            subprocess.Popen([term, "-e", f"sudo {pym} remote tunneld"])
                            time.sleep(2.5)
                            break
                    else:
                        self.update_status(f"Tunnel error: {err or 'Polkit agent unavailable'}")
                        return
                for _ in range(6):
                    if IOSCore.is_tunneld_running():
                        self.root.after(0, self.refresh_tunnel_badge)
                        self.update_status("RemoteXPC tunneld active on 127.0.0.1:49151.")
                        return
                    time.sleep(0.5)
                self.update_status("Tunneld launched — complete password prompt to activate.")
            except FileNotFoundError:
                self.update_status("Error: pkexec not found in PATH.")
            except Exception as e:
                self.update_status(f"Tunnel error: {e}")
        threading.Thread(target=worker, daemon=True).start()

    def export_device_spec(self, report, fmt="json"):
        if report is None:
            self.update_status("No device specification report available to export.")
            return None
        ext = ".json" if fmt == "json" else ".md"
        filetypes = [("JSON files", "*.json")] if fmt == "json" else [("Markdown files", "*.md")]
        chosen = filedialog.asksaveasfilename(
            parent=self.root,
            defaultextension=ext,
            filetypes=filetypes,
            initialfile=f"ios_specs{ext}",
        )
        if not chosen:
            return None
        saved = DeviceSpecService.export_report(report, chosen, fmt=fmt)
        self.update_status(f"Exported specs to {saved}")
        return saved

