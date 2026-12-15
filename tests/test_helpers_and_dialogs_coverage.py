import importlib
import os
import tempfile
import unittest
import tkinter as tk
from unittest.mock import MagicMock, patch
import ios_ui
from iphone_remote import (
    ToolTip,
    WifiSyncMixin,
    DeviceNameInfoMixin,
    IfuseBrowserMixin,
    IpaSideloadMixin,
    BackupManagerMixin,
    SyslogDiagnosticsMixin,
    BackupRestoreMixin,
    IOSPhoneController,
)

class DummyMixinHarness(
    WifiSyncMixin,
    DeviceNameInfoMixin,
    IfuseBrowserMixin,
    IpaSideloadMixin,
    BackupManagerMixin,
    SyslogDiagnosticsMixin,
    BackupRestoreMixin,
):
    def __init__(self, root):
        self.root = root
        self.is_closing = False
        self.selected_udid = "00008101-001D71123C2A001E"
        self.wifi_sync_var = tk.BooleanVar(value=True)
        self.device_name_var = tk.StringVar(value="TestPhone")
        self.device_status_var = tk.StringVar()
        self.mount_point_var = tk.StringVar()
        self.mount_bundle_var = tk.StringVar()
        self.backup_dir_var = tk.StringVar()
        self.full_backup_var = tk.BooleanVar(value=True)
        self.restore_dir_var = tk.StringVar()
        self.restore_reboot_var = tk.BooleanVar(value=False)
        self.syslog_filter_var = tk.StringVar(value="SpringBoard")
        self.syslog_text = tk.Text(root)
        self.status_messages = []

    def set_status(self, msg, level="info"):
        self.status_messages.append((msg, level))

    def _ui_call(self, fn):
        fn()

class TestHelpersAndDialogsCoverage(unittest.TestCase):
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

    def test_all_controller_mixins_end_to_end(self):
        btn = tk.Button(self.root, text="TipTarget")
        tip = ToolTip(btn, "Helpful tip")
        tip.show()
        tip.hide()

        h = DummyMixinHarness(self.root)
        with tempfile.TemporaryDirectory() as td:
            mnt = os.path.join(td, "mnt")
            os.makedirs(mnt, exist_ok=True)
            ipa_fp = os.path.join(td, "demo.ipa")
            with open(ipa_fp, "wb") as f:
                f.write(b"PK\x03\x04")
            h.mount_point_var.set(mnt)
            h.backup_dir_var.set(td)
            h.restore_dir_var.set(td)

            fake_proc = MagicMock()
            fake_proc.stdout = iter(["SpringBoard[123]: Active\n", "OtherDaemon: Ignored\n"])
            fake_proc.poll.return_value = None

            with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="DeviceName: TestPhone\nProductVersion: 18.2\n", stderr="")), \
                 patch("iphone_remote.subprocess.Popen", return_value=fake_proc), \
                 patch("iphone_remote.os.path.ismount", side_effect=[False, True]), \
                 patch("iphone_remote.threading.Thread") as mock_thr:
                mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))

                h.toggle_wifi_sync()
                h.rename_ios_device()
                h.refresh_device_status()
                h.mount_and_open_ifuse()
                h.unmount_ifuse()
                h.on_ipa_drop(MagicMock(data="{" + ipa_fp + "}"))
                h.start_ios_backup()
                h.start_syslog_stream()
                h.stop_syslog_stream()
                h.start_ios_restore()
                self.root.update()
                self.assertGreater(len(h.status_messages), 5)

    def test_controller_wifi_mapper_telemetry_preview_and_battery(self):
        ip = "192.168.3.120"
        self.assertIn("--mobdev2-host", self.app._pym_cmd_for_wifi_ip("ideviceinfo", ["-q", "com.apple.mobile.battery"], ip))
        self.assertIn("apps", self.app._pym_cmd_for_wifi_ip("ideviceinstaller", ["list"], ip))
        self.assertIn("install", self.app._pym_cmd_for_wifi_ip("ideviceinstaller", ["install", "a.ipa"], ip))
        self.assertIn("uninstall", self.app._pym_cmd_for_wifi_ip("ideviceinstaller", ["uninstall", "com.a"], ip))
        self.assertIn("battery", self.app._pym_cmd_for_wifi_ip("idevicediagnostics", ["diagnostics"], ip))
        self.assertIn("screenshot", self.app._pym_cmd_for_wifi_ip("idevicescreenshot", ["out.png"], ip))
        self.assertIn("crash", self.app._pym_cmd_for_wifi_ip("idevicecrashreport", ["out"], ip))
        self.assertIn("backup2", self.app._pym_cmd_for_wifi_ip("idevicebackup2", ["backup", "dir"], ip))
        self.assertIn("DeviceName", self.app._pym_cmd_for_wifi_ip("idevicename", ["NewName"], ip))
        self.assertIn("provision", self.app._pym_cmd_for_wifi_ip("ideviceprovision", ["list"], ip))
        self.assertIsNone(self.app._pym_cmd_for_wifi_ip("unknown_tool", [], ip))

        with tempfile.TemporaryDirectory() as td:
            prev_png = os.path.join(td, "prev.png")
            def fake_run(cmd, **kw):
                c_str = " ".join(str(x) for x in cmd)
                if "screenshot" in c_str:
                    with open(prev_png, "wb") as f:
                        f.write(b"\x89PNG\r\n\x1a\n")
                    return MagicMock(returncode=0, stdout="OK", stderr="")
                if "diagnostics" in c_str or "ioreg" in c_str:
                    return MagicMock(returncode=0, stdout='{"CycleCount": 120, "NominalChargeCapacity": 3100, "DesignCapacity": 3274}', stderr="")
                return MagicMock(returncode=0, stdout="00008101-001D71123C2A001E\nDeviceName: Abbas iPhone\nProductType: iPhone15,3\nProductVersion: 18.2\nBatteryCurrentCapacity: 88\n", stderr="")

            with patch("iphone_remote.subprocess.run", side_effect=fake_run), \
                 patch("iphone_remote.shutil.which", return_value="/usr/bin/pymobiledevice3"), \
                 patch("iphone_remote.threading.Thread") as mock_thr:
                mock_thr.side_effect = lambda target, args=(), daemon=True: MagicMock(start=lambda: target(*args))

                self.app.refresh_devices()
                self.app.poll_telemetry()
                self.app.enable_wifi_sync()
                self.app.pair_device()
                self.app.device_specs_dialog()
                self.app.battery_health_check()
                self.root.update()
                for w in self.root.winfo_children():
                    if isinstance(w, tk.Toplevel):
                        w.destroy()

if __name__ == "__main__":
    unittest.main()
