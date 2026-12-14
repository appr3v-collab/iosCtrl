import os
import tempfile
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch
from ios_core import IOSCore
from iphone_remote import IOSPhoneController

class TestIOSPhoneController(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        with patch.object(IOSPhoneController, "refresh_devices"), \
             patch.object(IOSPhoneController, "poll_telemetry"):
            self.app = IOSPhoneController(self.root)
            self.app.selected_udid.set("00008110-001A2B3C4D5E6F")

    def test_cmd_builder_and_udid_parser(self):
        cmd = IOSCore.build_cmd("ideviceinfo", ["-q", "com.apple.disk_usage"], udid="UDID123", use_network=True)
        self.assertEqual(cmd, ["ideviceinfo", "-u", "UDID123", "-n", "-q", "com.apple.disk_usage"])
        parsed = IOSCore.parse_udids("00008110-AAA\n00008110-AAA\n00008110-BBB (Network)\n")
        self.assertEqual(parsed, ["00008110-AAA", "00008110-BBB"])

    def test_battery_and_apps_parsers(self):
        bat = IOSCore.parse_battery_telemetry("BatteryCurrentCapacity: 92\nBatteryIsCharging: true\nTemperature: 2950\n")
        self.assertEqual(bat, "Bat: 92% [Chg] | 29.5°C")
        apps = IOSCore.parse_apps_list('CFBundleIdentifier, "CFBundleShortVersionString", "CFBundleDisplayName"\ncom.apple.mobilesafari, "17.0", "Safari"\n')
        self.assertEqual(apps, [("com.apple.mobilesafari", "com.apple.mobilesafari (Safari)")])

    def test_app_filter_and_theme_cycle(self):
        self.app.all_apps = [("com.test.one", "com.test.one (One)"), ("com.demo.two", "com.demo.two (Two)")]
        self.app.selected_app.set("demo")
        self.app.filter_apps()
        self.assertEqual(list(self.app.app_combo["values"]), ["com.demo.two (Two)"])
        self.app.theme_mode = "dark"
        with patch.object(self.app, "save_config"):
            self.app.toggle_theme()
            self.assertEqual(self.app.theme_mode, "light")
            self.app.toggle_theme()
            self.assertEqual(self.app.theme_mode, "default")

    def test_clean_shutdown(self):
        with tempfile.NamedTemporaryFile(delete=False) as tf:
            self.app.core.cfg_file = tf.name
        p1, p2 = MagicMock(), MagicMock()
        self.app.syslog_proc = p1
        self.app.iproxy_procs = [p2]
        with patch.object(self.app.root, "quit"), patch.object(self.app.root, "destroy"):
            self.app.on_close()
            p1.terminate.assert_called_once()
            p2.terminate.assert_called_once()
        os.remove(self.app.core.cfg_file)


    def test_gps_location_spoofer_and_backup(self):
        with patch("iphone_remote.subprocess.run") as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.simulate_location_dialog()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            btns_frame = win.winfo_children()[1]
            set_btn, clear_btn = btns_frame.winfo_children()
            set_btn.invoke()
            self.assertIn("simulate-location", mock_run.call_args[0][0])
            clear_btn.invoke()
            self.assertIn("clear", mock_run.call_args[0][0])
            win.destroy()

        with patch("iphone_remote.filedialog.askdirectory", return_value="/tmp/ios_bak"), \
             patch.object(self.app, "run_ios_tool") as mock_tool:
            self.app.backup_device_dialog()
            mock_tool.assert_called_once_with("idevicebackup2", ["backup", "--full", "/tmp/ios_bak"], timeout=300)

if __name__ == "__main__":
    unittest.main(verbosity=2)

class TestWifiSyncHelper(unittest.TestCase):
    @patch("ios_core.Path.is_file", return_value=True)
    def test_build_wifi_toggle_command_pymobiledevice3(self, _mock_isfile):
        cmd = WifiSyncHelper.build_wifi_toggle_command(
            enabled=True,
            udid="00008110-001234567890001E",
            prefer_pymobiledevice3=True,
        )
        self.assertEqual(
            cmd,
            [
                VENV_PYMOBILEDEVICE3,
                "lockdown",
                "wifi-connections",
                "on",
                "--udid",
                "00008110-001234567890001E",
            ],
        )

    @patch("ios_core.shutil.which", return_value="/usr/bin/idevicepair")
    def test_build_wifi_toggle_command_idevicepair_fallback(self, _mock_which):
        cmd = WifiSyncHelper.build_wifi_toggle_command(
            enabled=False,
            udid="ABC123",
            prefer_pymobiledevice3=False,
        )
        self.assertEqual(cmd, ["/usr/bin/idevicepair", "-u", "ABC123", "wifi", "off"])

    def test_parse_wifi_toggle_output_success_and_error(self):
        ok, msg = WifiSyncHelper.parse_wifi_toggle_output(0, "Enabled", "")
        self.assertTrue(ok)
        self.assertEqual(msg, "Enabled")

        err_ok, err_msg = WifiSyncHelper.parse_wifi_toggle_output(1, "", "Device not paired")
        self.assertFalse(err_ok)
        self.assertEqual(err_msg, "Device not paired")

class TestDeviceNameInfoHelper(unittest.TestCase):
    @patch("ios_core.shutil.which", return_value="/usr/bin/idevicename")
    def test_build_rename_command(self, _mock_which):
        cmd = DeviceNameInfoHelper.build_rename_command("Lab-iPhone-16", udid="00008110-001234567890001E")
        self.assertEqual(cmd, ["/usr/bin/idevicename", "-u", "00008110-001234567890001E", "Lab-iPhone-16"])

    @patch("ios_core.shutil.which", return_value="/usr/bin/ideviceinfo")
    def test_build_info_command(self, _mock_which):
        cmd = DeviceNameInfoHelper.build_info_command(udid="00008110-001234567890001E")
        self.assertEqual(cmd, ["/usr/bin/ideviceinfo", "-u", "00008110-001234567890001E"])

    def test_parse_device_status(self):
        raw = "DeviceName: Abbas iPhone\nActivationState: Activated\nIsSupervised: true\n"
        parsed = DeviceNameInfoHelper.parse_device_status(raw)
        self.assertEqual(
            parsed,
            {
                "device_name": "Abbas iPhone",
                "activation_state": "Activated",
                "is_supervised": "true",
            },
        )

class TestIfuseBrowserHelper(unittest.TestCase):
    @patch("ios_core.shutil.which", return_value="/usr/bin/ifuse")
    def test_build_mount_command_media_and_documents(self, _mock_which):
        media_cmd = IfuseBrowserHelper.build_mount_command("/tmp/mnt", udid="UDID1")
        self.assertEqual(media_cmd, ["/usr/bin/ifuse", "-u", "UDID1", "/tmp/mnt"])
        doc_cmd = IfuseBrowserHelper.build_mount_command("/tmp/mnt", udid="UDID1", bundle_id="com.apple.Pages")
        self.assertEqual(doc_cmd, ["/usr/bin/ifuse", "-u", "UDID1", "--documents", "com.apple.Pages", "/tmp/mnt"])

    @patch("ios_core.shutil.which", side_effect=lambda name: "/usr/bin/fusermount" if name == "fusermount" else None)
    def test_build_unmount_command(self, _mock_which):
        self.assertEqual(IfuseBrowserHelper.build_unmount_command("/tmp/mnt"), ["fusermount", "-u", "/tmp/mnt"])
