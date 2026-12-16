from ios_core import DeviceNameInfoHelper, IfuseBrowserHelper, IpaSideloadHelper, VENV_PYMOBILEDEVICE3, WifiSyncHelper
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
            set_btn, gpx_btn, clear_btn = btns_frame.winfo_children()
            set_btn.invoke()
            self.assertIn("simulate-location", mock_run.call_args[0][0])
            with patch("iphone_remote.filedialog.askopenfilename", return_value="/tmp/route.gpx"), \
                 patch("iphone_remote.subprocess.Popen") as mock_popen:
                gpx_btn.invoke()
                self.assertIn("play", mock_popen.call_args[0][0])
            clear_btn.invoke()
            self.assertIn("clear", mock_run.call_args[0][0])
            win.destroy()

        with patch("iphone_remote.filedialog.askdirectory", return_value="/tmp/ios_bak"), \
             patch.object(self.app, "run_ios_tool") as mock_tool:
            self.app.backup_device_dialog()
            bwin = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            bwin.winfo_children()[0].winfo_children()[0].invoke()
            mock_tool.assert_called_once_with("idevicebackup2", ["backup", "--full", "/tmp/ios_bak"], timeout=300)
            bwin.destroy()


    def test_tunneld_check_and_launch(self):
        with patch("ios_core.socket.create_connection", side_effect=OSError("refused")):
            self.assertFalse(IOSCore.is_tunneld_running())

        with patch("ios_core.IOSCore.is_tunneld_running", side_effect=[False, True]), \
             patch("iphone_remote.subprocess.Popen") as mock_popen, \
             patch("iphone_remote.threading.Thread") as mock_thr, \
             patch("iphone_remote.time.sleep"):
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.start_tunneld()
            self.assertEqual(mock_popen.call_args[0][0][0], "pkexec")
            self.assertIn("tunneld", mock_popen.call_args[0][0])


    def test_ifuse_mount_and_unmount(self):
        self.app.selected_app.set("com.example.docs (Docs)")
        with patch("iphone_remote.messagebox.askyesno", return_value=True), \
             patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0)) as mock_run, \
             patch("iphone_remote.subprocess.Popen") as mock_open, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.mount_ios_files()
            ifuse_call = mock_run.call_args_list[-1][0][0]
            self.assertEqual(ifuse_call[0], "ifuse")
            self.assertIn("--documents", ifuse_call)
            self.assertIn("com.example.docs", ifuse_call)
            mock_open.assert_called_once()

            self.app.unmount_ios_files()
            self.assertEqual(mock_run.call_args[0][0][0], "fusermount")


    def test_sysmon_process_monitor(self):
        sample = '[{"pid": 412, "name": "MobileSafari", "cpuUsage": 14.5, "physFootprint": 134217728}, {"pid": 1, "name": "launchd", "cpuUsage": 0.4, "physFootprint": 16777216}]'
        parsed = IOSCore.parse_sysmon_processes(sample)
        self.assertEqual(parsed[0][0], "412")
        self.assertEqual(parsed[0][1], "MobileSafari")
        self.assertEqual(parsed[0][2], "14.5%")
        self.assertEqual(parsed[0][3], "128.0 MB")

        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout=sample)) as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr, \
             patch.object(self.app.root, "after", side_effect=lambda ms, fn: fn()):
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.process_monitor_dialog()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            self.assertIn("sysmon", mock_run.call_args[0][0])
            win.destroy()


    def test_usb_pcap_capture_toggle(self):
        fake_proc = MagicMock()
        with patch("iphone_remote.subprocess.Popen", return_value=fake_proc) as mock_popen, \
             patch("iphone_remote.os.path.exists", return_value=True), \
             patch("iphone_remote.messagebox.askyesno", return_value=True):
            # Start capture
            self.app.toggle_pcap_capture()
            self.assertEqual(self.app.pcap_btn_var.get(), "Stop PCAP")
            self.assertIn("pcap", mock_popen.call_args_list[0][0][0])

            # Stop capture & launch Wireshark
            self.app.toggle_pcap_capture()
            fake_proc.terminate.assert_called_once()
            self.assertEqual(self.app.pcap_btn_var.get(), "Capture PCAP")
            self.assertEqual(mock_popen.call_args_list[-1][0][0][0], "wireshark")


    def test_provisioning_profiles_manager(self):
        sample = "Device has 2 provisioning profiles installed:\n12345678-1234-1234-1234-1234567890ab - iOS Team Provisioning Profile: com.example.app\n"
        parsed = IOSCore.parse_provisioning_profiles(sample)
        self.assertEqual(parsed, [("12345678-1234-1234-1234-1234567890ab", "iOS Team Provisioning Profile: com.example.app")])

        with patch.object(self.app, "run_ios_tool") as mock_tool, \
             patch("iphone_remote.subprocess.run", return_value=MagicMock(stdout="BurpSuite CA Profile", stderr="")) as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr, \
             patch.object(self.app.root, "after", side_effect=lambda ms, fn: fn()):
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.profiles_manager_dialog()
            mock_tool.assert_called_once()
            self.assertEqual(mock_tool.call_args[0][0], "ideviceprovision")
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            bar = win.winfo_children()[1]
            audit_btn = bar.winfo_children()[2]
            audit_btn.invoke()
            self.assertIn("profile", mock_run.call_args[0][0])
            win.destroy()


    def test_wifi_sync_and_rename_device(self):
        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0)) as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.enable_wifi_sync()
            self.assertIn("wifi-connections", mock_run.call_args[0][0])

        with patch("iphone_remote.simpledialog.askstring", return_value="Abbas iPhone"), \
             patch.object(self.app, "run_ios_tool") as mock_tool:
            self.app.rename_device_dialog()
            mock_tool.assert_called_with("idevicename", ["Abbas iPhone"])


    def test_web_inspector_dialog(self):
        fake_proc = MagicMock()
        with patch("iphone_remote.subprocess.run", return_value=MagicMock(stdout="com.apple.mobilesafari: https://example.com", stderr="")) as mock_run, \
             patch("iphone_remote.subprocess.Popen", return_value=fake_proc) as mock_popen, \
             patch("iphone_remote.threading.Thread") as mock_thr, \
             patch.object(self.app.root, "after", side_effect=lambda ms, fn: fn()):
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.web_inspector_dialog()
            self.assertIn("opened-tabs", mock_run.call_args[0][0])
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            bar = win.winfo_children()[1]
            _, bridge_btn = bar.winfo_children()
            bridge_btn.invoke()
            self.assertIn("webinspector", mock_popen.call_args[0][0])
            win.destroy()


    def test_ipa_drop_and_custom_macros(self):
        with patch("iphone_remote.os.path.exists", return_value=True), \
             patch.object(self.app, "run_ios_tool") as mock_tool:
            ev = MagicMock(data="{/tmp/MySampleApp.ipa}")
            self.app.on_ipa_drop(ev)
            mock_tool.assert_called_with("ideviceinstaller", ["install", "/tmp/MySampleApp.ipa"], timeout=90)

        with patch("iphone_remote.simpledialog.askstring", side_effect=["Serial", "ideviceinfo -k SerialNumber"]), \
             patch.object(self.app, "save_config"):
            self.app.save_custom_macro_dialog()
            self.assertEqual(self.app.custom_macros[-1], {"label": "Serial", "cmd": "ideviceinfo -k SerialNumber"})
            self.assertTrue(len(self.app.macro_bar.winfo_children()) >= 1)


    def test_preview_apps_syslog_and_dialogs(self):
        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout='com.apple.mobilesafari, "17.0", "Safari"\n', stderr="")), \
             patch("iphone_remote.threading.Thread") as mock_thr, \
             patch.object(self.app.root, "after", side_effect=lambda ms, fn: fn()):
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.load_apps()
            self.assertIn("com.apple.mobilesafari (Safari)", list(self.app.app_combo["values"]))
            self.app.launch_or_kill_app("launch")
            self.app.launch_or_kill_app("kill")
            self.app.run_shell_diag("idevicedate")

        with patch("iphone_remote.messagebox.askyesno", return_value=True), \
             patch.object(self.app, "run_ios_tool") as mock_tool:
            self.app.uninstall_app()
            mock_tool.assert_called_once()

        with patch("iphone_remote.filedialog.askopenfilename", return_value="/tmp/Demo.ipa"), \
             patch.object(self.app, "run_ios_tool") as mock_tool:
            self.app.install_ipa_dialog()
            mock_tool.assert_called_with("ideviceinstaller", ["install", "/tmp/Demo.ipa"], timeout=90)

        with patch("iphone_remote.subprocess.Popen", return_value=MagicMock(pid=999, stdout=["line1\n"])) as mock_popen, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.start_syslog()
            self.app.stop_syslog()
            self.app.iproxy_dialog()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            win.winfo_children()[0].winfo_children()[-1].invoke()
            self.assertEqual(mock_popen.call_args[0][0][:3], ["iproxy", "2222", "22"])
            win.destroy()

        with patch("iphone_remote.IOSCore.run_sync", return_value=(0, "DeviceName: MyPhone\nProductVersion: 17.5")), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.device_specs_dialog()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            win.destroy()


    def test_preview_refresh_telemetry_and_tooltip(self):
        from PIL import Image
        from iphone_remote import ToolTip

        # ToolTip show & hide
        tip = ToolTip(self.app.status_label, "Sample tooltip")
        tip.show()
        self.assertIsNotNone(tip.tip_win)
        tip.hide()
        self.assertIsNone(tip.tip_win)

        # refresh_devices & poll_telemetry
        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="00008110-NEWUDID\nBatteryCurrentCapacity: 88\nBatteryIsCharging: false\nTemperature: 2800\n", stderr="")), \
             patch("iphone_remote.threading.Thread") as mock_thr, \
             patch.object(self.app.root, "after", side_effect=lambda ms, fn: fn() if ms == 0 else 1):
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.refresh_devices()
            self.assertEqual(self.app.selected_udid.get(), "00008110-NEWUDID")
            self.app.poll_telemetry()
            self.assertEqual(self.app.telemetry_var.get(), "Bat: 88% | 28.0°C")

        # capture_preview & save_screenshot_dialog
        def fake_shot(cmd, **kw):
            out_png = cmd[-1]
            Image.new("RGB", (390, 844), color="blue").save(out_png)
            return MagicMock(returncode=0, stdout="", stderr="")

        with patch("iphone_remote.subprocess.run", side_effect=fake_shot), \
             patch("iphone_remote.threading.Thread") as mock_thr, \
             patch.object(self.app.root, "after", side_effect=lambda ms, fn: fn() if ms == 0 else 1):
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.capture_preview()
            self.assertIsNotNone(self.app.preview_photo)


    def test_screen_record_push_mdm_and_lock_state(self):
        self.assertTrue(IOSCore.is_device_locked("ERROR: Could not connect to lockdownd: PasswordProtected"))
        self.assertFalse(IOSCore.is_device_locked("OK: Done"))
        mdm = IOSCore.parse_activation_mdm("ActivationState: Activated\nIsSupervised: true\nHasCloudConfiguration: false\n")
        self.assertIn("Activated", mdm)
        self.assertIn("true", mdm)

        # Screen Recording toggle
        fake_rec = MagicMock()
        with patch("iphone_remote.subprocess.Popen", return_value=fake_rec) as mock_popen:
            self.app.toggle_screen_record()
            self.assertEqual(self.app.rec_btn_var.get(), "Stop Rec")
            self.assertIn("screen-recording", mock_popen.call_args[0][0])
            self.app.toggle_screen_record()
            fake_rec.terminate.assert_called_once()
            self.assertEqual(self.app.rec_btn_var.get(), "Record")

        # Simulated Push Notification
        self.app.selected_app.set("com.example.chat (Chat)")
        with patch("iphone_remote.simpledialog.askstring", return_value="Hello World"), \
             patch("iphone_remote.subprocess.run") as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.simulate_push_dialog()
            self.assertIn("simulate-push", mock_run.call_args[0][0])

        # MDM / Activation check
        with patch.object(self.app, "run_ios_tool") as mock_tool:
            self.app.check_activation_mdm()
            mock_tool.assert_called_once()


    def test_battery_health_and_network_conditioner(self):
        raw_bat = "CycleCount: 215\nDesignCapacity: 3279\nNominalChargeCapacity: 3010\nCurrentCapacity: 84\n"
        report = IOSCore.parse_battery_health(raw_bat)
        self.assertIn("91.8%", report)
        self.assertIn("215", report)

        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout=raw_bat, stderr="")), \
             patch("iphone_remote.threading.Thread") as mock_thr, \
             patch.object(self.app.root, "after", side_effect=lambda ms, fn: fn()):
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.battery_health_check()
            self.assertIn("91.8%", self.app.diag_out.get("1.0", "end"))

        with patch("iphone_remote.subprocess.run") as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.network_conditioner_dialog()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            apply_btn, clear_btn = win.winfo_children()[1].winfo_children()
            apply_btn.invoke()
            self.assertIn("network-conditioner", mock_run.call_args[0][0])
            clear_btn.invoke()
            self.assertIn("clear", mock_run.call_args[0][0])
            win.destroy()


    def test_accessibility_overrides_dialog(self):
        with patch("iphone_remote.subprocess.run") as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.accessibility_dialog()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            dark_btn = win.winfo_children()[0].winfo_children()[0]
            dark_btn.invoke()
            self.assertIn("accessibility", mock_run.call_args[0][0])
            self.assertIn("dark", mock_run.call_args[0][0])
            win.destroy()


    def test_springboard_extract_app_icon(self):
        self.app.selected_app.set("com.apple.mobilesafari (Safari)")
        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="", stderr="")) as mock_run, \
             patch("iphone_remote.os.path.exists", return_value=True), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.extract_app_icon()
            cmd = mock_run.call_args[0][0]
            self.assertIn("springboard", cmd)
            self.assertIn("icon", cmd)
            self.assertIn("com.apple.mobilesafari", cmd)


    def test_user_guide_tooltips_attached(self):
        self.assertTrue(hasattr(self.app, "tooltips"))
        self.assertGreaterEqual(len(self.app.tooltips), 35)
        tip_texts = [t.text for t in self.app.tooltips]
        self.assertTrue(any("RemoteXPC tunneld" in t for t in tip_texts))
        self.assertTrue(any("ifuse" in t for t in tip_texts))
        self.assertTrue(any("screen-recording" in t for t in tip_texts))


    def test_audit_zip_crash_viewer_and_encrypted_backup(self):
        # Tunnel badge ON/OFF
        with patch("ios_core.IOSCore.is_tunneld_running", return_value=True):
            self.app.refresh_tunnel_badge()
            self.assertEqual(self.app.tunnel_badge_var.get(), "Tunnel: ON")

        # Crash log summary & viewer
        ips_sample = '{"app_name":"MyApp","bug_type":"309","os_version":"iPhone OS 18.2","timestamp":"2026-12-15"}\nException Type: EXC_BAD_ACCESS'
        summ = IOSCore.summarize_crash_log(ips_sample, "MyApp-2026.ips")
        self.assertIn("MyApp", summ)
        self.assertIn("EXC_BAD_ACCESS", summ)

        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "MyApp-2026.ips"), "w", encoding="utf-8") as cf:
                cf.write(ips_sample)
            self.app.crash_logs_viewer_dialog(td)
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            win.destroy()

        # Backup, Encryption & Restore manager
        with patch("iphone_remote.filedialog.askdirectory", return_value="/tmp/bak_dir"), \
             patch("iphone_remote.simpledialog.askstring", return_value="SecretPass123"), \
             patch.object(self.app, "run_ios_tool") as mock_tool:
            self.app.backup_device_dialog()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            btns = win.winfo_children()[0].winfo_children()
            btns[0].invoke()
            self.assertEqual(mock_tool.call_args[0][1][:2], ["backup", "--full"])
            btns[2].invoke()
            self.assertEqual(mock_tool.call_args[0][1], ["encryption", "on", "SecretPass123"])
            win.destroy()

        # Full Audit ZIP bundle
        with tempfile.TemporaryDirectory() as work_td, \
             patch("iphone_remote.os.getcwd", return_value=work_td), \
             patch("iphone_remote.IOSCore.run_sync", return_value=(0, "DeviceName: TestPhone\nCycleCount: 100")), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.export_full_audit_bundle()
            zips = [f for f in os.listdir(work_td) if f.startswith("ios_audit_") and f.endswith(".zip")]
            self.assertEqual(len(zips), 1)


    def test_wifi_usbmux_discovery_parser(self):
        raw = '[{"Identifier": "00008110-WIFI1234", "ConnectionType": "Network"}]'
        self.assertEqual(IOSCore.parse_pymobiledevice3_usbmux(raw), ["00008110-WIFI1234"])


    def test_pymobiledevice3_apps_fallback_parser(self):
        raw = '{"com.example.demo": {"ApplicationType": "User", "CFBundleDisplayName": "Demo"}, "com.apple.Preferences": {"ApplicationType": "System", "CFBundleDisplayName": "Settings"}}'
        self.assertEqual(IOSCore.parse_pymobiledevice3_apps(raw, include_system=False), [("com.example.demo", "com.example.demo (Demo)")])
        self.assertEqual(len(IOSCore.parse_pymobiledevice3_apps(raw, include_system=True)), 2)


    def test_avahi_wifi_ip_discovery_and_routing(self):
        av_sample = "=;wlan0;IPv4;de:1f:a6:8d:8b:ba;_apple-mobdev2._tcp;local;Abbass-iPhone.local;192.168.3.120;32498;\"txt\"\n"
        self.assertEqual(IOSCore.parse_avahi_wifi_devices(av_sample), ["192.168.3.120 (Abbass-iPhone.local)"])
        self.assertTrue(IOSCore.is_wifi_ip_target("192.168.3.120 (Abbass-iPhone.local)"))

        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="ProductVersion: 18.2", stderr="")) as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.run_ios_tool("ideviceinfo", [])
            cmd = mock_run.call_args[0][0]
            self.assertIn("--mobdev2-host", cmd)
            self.assertIn("192.168.3.120", cmd)


    def test_json_device_info_parser(self):
        parsed = IOSCore.parse_device_info('{"DeviceName": "Abbas WiFi iPhone", "ProductVersion": "18.2"}')
        self.assertEqual(parsed["DeviceName"], "Abbas WiFi iPhone")
        self.assertEqual(parsed["ProductVersion"], "18.2")


    def test_status_bar_click_to_copy(self):
        self.app.update_status("Error: Sample full diagnostic error message")
        self.root.update()
        self.app.status_label.event_generate("<Button-1>")
        self.assertEqual(self.root.clipboard_get(), "Error: Sample full diagnostic error message")


    def test_status_history_log_and_dialog(self):
        long_err = "Error: " + ("X" * 140) + "_END_MARKER"
        self.app.update_status(long_err)
        self.assertTrue(any("_END_MARKER" in entry for entry in self.app.status_history))

        self.app.status_history_dialog()
        win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
        bar = win.winfo_children()[1]
        copy_btn, clear_btn, _ = bar.winfo_children()
        copy_btn.invoke()
        self.assertIn("_END_MARKER", self.root.clipboard_get())
        clear_btn.invoke()
        self.assertEqual(self.app.status_history, [])
        win.destroy()


    def test_usb_only_button_color_coding(self):
        self.assertTrue(hasattr(self.app, "usb_only_buttons"))
        self.assertTrue(hasattr(self.app, "tunnel_req_buttons"))
        self.assertGreaterEqual(len(self.app.usb_only_buttons), 6)
        self.assertGreaterEqual(len(self.app.tunnel_req_buttons), 10)

        # Wi-Fi mode highlights both USB-only and Tunnel-required buttons in amber/gold
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        self.app.update_usb_only_button_styles()
        self.assertTrue(all(str(b.cget("style")) == "USBOnly.TButton" for b in self.app.usb_only_buttons))
        self.assertTrue(all(str(b.cget("style")) == "USBOnly.TButton" for b in self.app.tunnel_req_buttons))

        # USB mode + Tunnel OFF highlights Tunnel-required buttons in coral/red
        self.app.selected_udid.set("00008101-001D71123C2A001E")
        self.app._tunnel_up = False
        self.app.update_usb_only_button_styles()
        self.assertTrue(all(str(b.cget("style")) == "TButton" for b in self.app.usb_only_buttons))
        self.assertTrue(all(str(b.cget("style")) == "TunnelReq.TButton" for b in self.app.tunnel_req_buttons))

        # USB mode + Tunnel ON restores normal TButton styling across all buttons
        self.app._tunnel_up = True
        self.app.update_usb_only_button_styles()
        self.assertTrue(all(str(b.cget("style")) == "TButton" for b in self.app.tunnel_req_buttons))


    def test_wifi_syslog_live_streaming(self):
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        mock_proc = MagicMock(stdout=iter(["Dec 15 SpringBoard[100]: Wi-Fi log line\n"]))
        with patch("iphone_remote.subprocess.Popen", return_value=mock_proc) as mock_popen:
            self.app.start_syslog()
            cmd = mock_popen.call_args[0][0]
            self.assertIn("syslog", cmd)
            self.assertIn("--mobdev2-host", cmd)
            self.assertIn("192.168.3.120", cmd)
            self.app.stop_syslog()


    def test_wifi_device_rename(self):
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        with patch("iphone_remote.simpledialog.askstring", return_value="Abbas-WiFi-Pro"), \
             patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="", stderr="")) as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.rename_device_dialog()
            cmd = mock_run.call_args[0][0]
            self.assertEqual(cmd[-4:], ["DeviceName", "Abbas-WiFi-Pro", "--mobdev2-host", "192.168.3.120"])


    def test_wifi_full_audit_bundle_export(self):
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        with tempfile.TemporaryDirectory() as work_td, \
             patch("iphone_remote.os.getcwd", return_value=work_td), \
             patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout='{"DeviceName":"WiFiPhone","CycleCount":500,"DesignCapacity":3600,"NominalChargeCapacity":3100}', stderr="")) as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.export_full_audit_bundle()
            self.assertTrue(any("--mobdev2-host" in c[0][0] for c in mock_run.call_args_list))
            zips = [f for f in os.listdir(work_td) if f.startswith("ios_audit_") and f.endswith(".zip")]
            self.assertEqual(len(zips), 1)


    @patch("ios_core.IOSCore.fetch_afc_stat", return_value={"st_size": 204800, "st_ifmt": "S_IFREG"})
    def test_wireless_afc_media_browser(self, _mock_stat):
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        def fake_afc(cmd, **kw):
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="DCIM\nIMG_0001.JPG\nnotes.txt\narchive.zip\n", stderr="")
            if "-c" in cmd and "stat" in cmd[2]:
                return MagicMock(returncode=0, stdout='{"st_size": "204800", "st_ifmt": "S_IFREG", "st_birthtime": "2026-12-15 10:00:00", "st_mtime": "2026-12-15 10:05:00", "st_blocks": "400"}', stderr="")
            if "pull" in cmd:
                out_dir = cmd[cmd.index("pull") + 2]
                from PIL import Image
                Image.new("RGB", (40, 40), color="blue").save(os.path.join(out_dir, "IMG_0001.JPG"))
                return MagicMock(returncode=0, stdout="", stderr="")
            return MagicMock(returncode=0, stdout="", stderr="")

        with patch("iphone_remote.subprocess.run", side_effect=fake_afc) as mock_run, \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]
            items = list(lst.get(0, "end"))
            self.assertIn("[DIR]  DCIM", items)
            self.assertIn("[IMG]  IMG_0001.JPG", items)
            self.assertIn("[DOC]  notes.txt", items)
            self.assertIn("[FILE] archive.zip", items)
            lst.selection_set(items.index("[IMG]  IMG_0001.JPG"))
            lst.event_generate("<<ListboxSelect>>")
            self.root.update_idletasks()
            self.root.update()
            self.assertTrue(any("pull" in c[0][0] for c in mock_run.call_args_list))
            self.assertTrue(any("afc" in c[0][0] for c in mock_run.call_args_list))
            info_box = pane.winfo_children()[1].winfo_children()[1]
            self.root.update()
            self.assertIn("200.0 KB", info_box.get("1.0", "end"))
            self.assertIsNotNone(win._thumb_img)
            win.destroy()


    def test_media_browser_universal_file_previews(self):
        import plistlib, zipfile
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        def fake_afc(cmd, **kw):
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="Info.plist\nbackup.zip\nraw.bin\n", stderr="")
            if "-c" in cmd:
                return MagicMock(returncode=0, stdout='{"st_size": "128", "st_ifmt": "S_IFREG"}', stderr="")
            if "pull" in cmd:
                remote_fp = cmd[cmd.index("pull") + 1]
                out_dir = cmd[cmd.index("pull") + 2]
                bname = os.path.basename(remote_fp)
                dest = os.path.join(out_dir, bname)
                if bname == "Info.plist":
                    with open(dest, "wb") as f:
                        plistlib.dump({"CFBundleName": "DemoApp"}, f)
                elif bname == "backup.zip":
                    with zipfile.ZipFile(dest, "w") as zf:
                        zf.writestr("manifest.json", "{}")
                else:
                    with open(dest, "wb") as f:
                        f.write(b"\x89PNG\r\n\x1a\nTESTDATA")
                return MagicMock(returncode=0, stdout="", stderr="")
            return MagicMock(returncode=0, stdout="", stderr="")

        with patch("iphone_remote.subprocess.run", side_effect=fake_afc), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]
            thumb_lbl = pane.winfo_children()[1].winfo_children()[0]
            items = list(lst.get(0, "end"))

            lst.selection_set(items.index("[DOC]  Info.plist"))
            lst.event_generate("<<ListboxSelect>>")
            self.root.update_idletasks()
            self.root.update()
            self.assertIn("DemoApp", str(thumb_lbl.cget("text")))

            lst.selection_clear(0, "end")
            lst.selection_set(items.index("[FILE] backup.zip"))
            lst.event_generate("<<ListboxSelect>>")
            self.root.update_idletasks()
            self.root.update()
            self.assertIn("manifest.json", str(thumb_lbl.cget("text")))

            lst.selection_clear(0, "end")
            lst.selection_set(items.index("[FILE] raw.bin"))
            lst.event_generate("<<ListboxSelect>>")
            self.root.update_idletasks()
            self.root.update()
            self.assertIn("Binary / Media Preview", str(thumb_lbl.cget("text")))
            win.destroy()


    def test_media_browser_heic_thumbnail_preview(self):
        import pillow_heif
        pillow_heif.register_heif_opener()
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        def fake_afc(cmd, **kw):
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="IMG_0854.HEIC\n", stderr="")
            if "-c" in cmd:
                return MagicMock(returncode=0, stdout='{"st_size": "1048576", "st_ifmt": "S_IFREG"}', stderr="")
            if "pull" in cmd:
                out_dir = cmd[cmd.index("pull") + 2]
                from PIL import Image
                Image.new("RGB", (64, 64), color="green").save(os.path.join(out_dir, "IMG_0854.HEIC"), format="HEIF")
                return MagicMock(returncode=0, stdout="", stderr="")
            return MagicMock(returncode=0, stdout="", stderr="")

        with patch("iphone_remote.subprocess.run", side_effect=fake_afc), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]
            items = list(lst.get(0, "end"))
            lst.selection_set(items.index("[IMG]  IMG_0854.HEIC"))
            lst.event_generate("<<ListboxSelect>>")
            self.root.update_idletasks()
            self.root.update()
            self.assertIsNotNone(win._thumb_img)
            win.destroy()


    def test_media_browser_dng_thumbnail_preview(self):
        import io
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        def fake_afc(cmd, **kw):
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="IMG_0900.DNG\n", stderr="")
            if "-c" in cmd:
                return MagicMock(returncode=0, stdout='{"st_size": "25165824", "st_ifmt": "S_IFREG"}', stderr="")
            if "pull" in cmd:
                out_dir = cmd[cmd.index("pull") + 2]
                from PIL import Image
                buf = io.BytesIO()
                Image.new("RGB", (64, 64), color="purple").save(buf, format="JPEG")
                with open(os.path.join(out_dir, "IMG_0900.DNG"), "wb") as f:
                    f.write(b"II*\x00FAKE_TIFF_HEADER" + buf.getvalue() + b"TRAILING_RAW_DATA")
                return MagicMock(returncode=0, stdout="", stderr="")
            return MagicMock(returncode=0, stdout="", stderr="")

        with patch("iphone_remote.subprocess.run", side_effect=fake_afc), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]
            items = list(lst.get(0, "end"))
            lst.selection_set(items.index("[IMG]  IMG_0900.DNG"))
            lst.event_generate("<<ListboxSelect>>")
            self.root.update_idletasks()
            self.root.update()
            self.assertIsNotNone(win._thumb_img)
            win.destroy()


    def test_media_browser_recursive_search_and_type_filter(self):
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        def fake_afc(cmd, **kw):
            if "ls" in cmd and "-r" in cmd:
                return MagicMock(
                    returncode=0,
                    stdout="/DCIM/100APPLE/IMG_0854.HEIC\n/Downloads/downloads.28.sqlitedb\n/Books/guide.pdf\n",
                    stderr="",
                )
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="DCIM\nDownloads\nBooks\n", stderr="")
            return MagicMock(returncode=0, stdout="{}", stderr="")

        with patch("iphone_remote.subprocess.run", side_effect=fake_afc), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            sbar = win.winfo_children()[2]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]

            # Filter by Images across all folders
            s_ent = sbar.winfo_children()[1]
            t_cb = sbar.winfo_children()[2]
            find_btn = sbar.winfo_children()[4]
            s_ent.insert(0, "0854")
            t_cb.set("Images")
            find_btn.invoke()
            self.root.update_idletasks()
            self.root.update()
            items = list(lst.get(0, "end"))
            self.assertEqual(len(items), 1)
            self.assertIn("IMG_0854.HEIC", items[0])
            self.assertIn("/DCIM/100APPLE", items[0])
            win.destroy()


    def test_media_browser_mov_video_thumbnail_preview(self):
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        def fake_sub(cmd, **kw):
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="IMG_0647.MOV\n", stderr="")
            if "-c" in cmd:
                return MagicMock(returncode=0, stdout='{"st_size": "5242880", "st_ifmt": "S_IFREG"}', stderr="")
            if "pull" in cmd:
                out_dir = cmd[cmd.index("pull") + 2]
                with open(os.path.join(out_dir, "IMG_0647.MOV"), "wb") as f:
                    f.write(b"\x00\x00\x00\x18ftypqt  FAKE_MOV")
                return MagicMock(returncode=0, stdout="", stderr="")
            if cmd and "ffmpeg" in str(cmd[0]):
                from PIL import Image
                Image.new("RGB", (64, 64), color="orange").save(cmd[-1])
                return MagicMock(returncode=0, stdout="", stderr="")
            if cmd and "ffprobe" in str(cmd[0]):
                return MagicMock(returncode=0, stdout='{"streams": [{"width": 1920, "height": 1080, "duration": "12.5"}]}', stderr="")
            return MagicMock(returncode=0, stdout="", stderr="")

        with patch("iphone_remote.shutil.which", side_effect=lambda x: f"/usr/bin/{x}" if x in ("ffmpeg", "ffprobe") else None), \
             patch("iphone_remote.subprocess.run", side_effect=fake_sub), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]
            info_box = pane.winfo_children()[1].winfo_children()[1]
            items = list(lst.get(0, "end"))
            lst.selection_set(items.index("[VID]  IMG_0647.MOV"))
            lst.event_generate("<<ListboxSelect>>")
            self.root.update_idletasks()
            self.root.update()
            self.assertIsNotNone(win._thumb_img)
            info_txt = info_box.get("1.0", "end")
            self.assertIn("1920x1080 px", info_txt)
            self.assertIn("12.5 s", info_txt)
            win.destroy()


    def test_media_browser_batch_download_upload_and_delete(self):
        from tkinter import ttk
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        def fake_afc(cmd, **kw):
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="a.jpg\nb.jpg\n", stderr="")
            return MagicMock(returncode=0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as td, \
             patch("iphone_remote.subprocess.run", side_effect=fake_afc) as mock_run, \
             patch("iphone_remote.filedialog.askdirectory", return_value=td), \
             patch("iphone_remote.filedialog.askopenfilenames", return_value=[os.path.join(td, "up.txt")]), \
             patch("iphone_remote.messagebox.askyesno", return_value=True), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            top_bar = win.winfo_children()[0]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]
            lst.selection_set(0, 1)
            dl_btn = [b for b in top_bar.winfo_children() if isinstance(b, ttk.Button) and str(b.cget("text")) == "Download"][0]
            up_btn = [b for b in top_bar.winfo_children() if isinstance(b, ttk.Button) and str(b.cget("text")) == "Upload"][0]
            del_btn = [b for b in top_bar.winfo_children() if isinstance(b, ttk.Button) and str(b.cget("text")) == "Delete"][0]
            dl_btn.invoke()
            up_btn.invoke()
            del_btn.invoke()
            cmds = [c[0][0] for c in mock_run.call_args_list]
            self.assertEqual(sum(1 for c in cmds if "pull" in c), 2)
            self.assertTrue(any("push" in c for c in cmds))
            self.assertEqual(sum(1 for c in cmds if "rm" in c), 2)
            win.destroy()


    def test_media_browser_sort_modes(self):
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="zeta.txt\nalpha.jpg\nDCIM\n", stderr="")), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            sbar = win.winfo_children()[2]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]
            sort_cb = sbar.winfo_children()[3]

            sort_cb.set("Name Z-A")
            sort_cb.event_generate("<<ComboboxSelected>>")
            self.root.update_idletasks()
            self.root.update()
            self.assertEqual(lst.get(0), "[DOC]  zeta.txt")

            sort_cb.set("Name A-Z")
            sort_cb.event_generate("<<ComboboxSelected>>")
            self.root.update_idletasks()
            self.root.update()
            self.assertEqual(lst.get(0), "[IMG]  alpha.jpg")
            win.destroy()


    def test_media_browser_photo_gallery_view(self):
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        def fake_afc(cmd, **kw):
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="pic1.jpg\npic2.png\n", stderr="")
            if "pull" in cmd:
                rfp = cmd[cmd.index("pull") + 1]
                out_d = cmd[cmd.index("pull") + 2]
                from PIL import Image
                Image.new("RGB", (40, 40), color="red").save(os.path.join(out_d, os.path.basename(rfp)))
                return MagicMock(returncode=0, stdout="", stderr="")
            return MagicMock(returncode=0, stdout="{}", stderr="")

        with patch("iphone_remote.subprocess.run", side_effect=fake_afc), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            sbar = win.winfo_children()[2]
            gal_btn = [b for b in sbar.winfo_children() if str(b.cget("text")) == "Gallery"][0]
            gal_btn.invoke()
            self.root.update_idletasks()
            self.root.update()
            gwin = [w for w in win.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            self.assertEqual(len(gwin._thumbs), 2)
            gwin.destroy()
            win.destroy()


    def test_media_browser_backup_pdf_extractor(self):
        import sqlite3
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        with tempfile.TemporaryDirectory() as bdir, tempfile.TemporaryDirectory() as out_d:
            udid_dir = os.path.join(bdir, "00008101-TEST")
            os.makedirs(os.path.join(udid_dir, "ab"), exist_ok=True)
            fid = "abcdef1234567890"
            with open(os.path.join(udid_dir, "ab", fid), "wb") as f:
                f.write(b"%PDF-1.4 TEST_CONTENT")
            conn = sqlite3.connect(os.path.join(udid_dir, "Manifest.db"))
            conn.execute("CREATE TABLE Files (fileID TEXT, domain TEXT, relativePath TEXT, flags INT)")
            conn.execute("INSERT INTO Files VALUES (?, ?, ?, 1)", (fid, "AppDomainGroup-group.com.apple.FileProvider.LocalStorage", "File Provider Storage/Downloads/invoice.pdf"))
            conn.execute("INSERT INTO Files VALUES ('11223344', 'CameraRollDomain', 'Media/DCIM/100APPLE/IMG_0001.JPG', 1)")
            conn.commit()
            conn.close()

            with patch("iphone_remote.subprocess.run", return_value=MagicMock(returncode=0, stdout="", stderr="")), \
                 patch("iphone_remote.filedialog.askdirectory", side_effect=[bdir, out_d]), \
                 patch("iphone_remote.threading.Thread") as mock_thr:
                mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
                self.app.media_browser_dialog()
                self.root.update()
                win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                qbar = win.winfo_children()[1]
                bak_btn = [b for b in qbar.winfo_children() if str(b.cget("text")) == "Backup PDFs"][0]
                bak_btn.invoke()
                self.root.update()
                bwin = [w for w in win.winfo_children() if isinstance(w, tk.Toplevel)][-1]
                mid_b = bwin.winfo_children()[1]
                blst = [w for w in mid_b.winfo_children() if isinstance(w, tk.Listbox)][0]
                self.assertEqual(blst.size(), 2)
                top_b = bwin.winfo_children()[0]
                dom_cb = top_b.winfo_children()[1]
                dom_cb.set("AppDomainGroup-group.com.apple.FileProvider.LocalStorage")
                dom_cb.event_generate("<<ComboboxSelected>>")
                self.root.update()
                self.assertEqual(blst.size(), 1)
                self.assertIn("invoice.pdf", blst.get(0))
                blst.selection_set(0)
                ext_btn = [b for b in top_b.winfo_children() if str(b.cget("text")) == "Extract"][0]
                ext_btn.invoke()
                self.assertTrue(os.path.exists(os.path.join(out_d, "invoice.pdf")))
                bwin.destroy()
                win.destroy()


    def test_media_browser_search_all_app_containers(self):
        self.app.selected_udid.set("192.168.3.120 (Abbass-iPhone.local)")
        def fake_afc(cmd, **kw):
            if "apps" in cmd and "list" in cmd:
                return MagicMock(returncode=0, stdout='{"com.example.reader": {}, "com.apple.mobilesafari": {}}', stderr="")
            if "apps" in cmd and "afc" in cmd and "ls" in cmd:
                return MagicMock(returncode=0, stdout="/Documents/manual.pdf\n", stderr="")
            if "ls" in cmd:
                return MagicMock(returncode=0, stdout="DCIM\n", stderr="")
            return MagicMock(returncode=0, stdout="{}", stderr="")

        with patch("iphone_remote.subprocess.run", side_effect=fake_afc), \
             patch("iphone_remote.threading.Thread") as mock_thr:
            mock_thr.side_effect = lambda target, daemon=True: MagicMock(start=target)
            self.app.media_browser_dialog()
            self.root.update()
            win = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            sbar = win.winfo_children()[2]
            pane = win.winfo_children()[3]
            lst = [w for w in pane.winfo_children()[0].winfo_children() if isinstance(w, tk.Listbox)][0]
            s_ent = sbar.winfo_children()[1]
            all_apps_btn = [b for b in sbar.winfo_children() if str(b.cget("text")) == "All Apps"][0]
            s_ent.insert(0, "*.pdf")
            all_apps_btn.invoke()
            self.root.update_idletasks()
            self.root.update()
            self.assertEqual(lst.size(), 1)
            self.assertIn("[com.example.reader]", lst.get(0))
            self.assertIn("manual.pdf", lst.get(0))
            win.destroy()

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

class TestIpaSideloadHelper(unittest.TestCase):
    @patch("ios_core.shutil.which", return_value="/usr/bin/ideviceinstaller")
    def test_build_install_command(self, _mock_which):
        cmd = IpaSideloadHelper.build_install_command("{/tmp/App.ipa}", udid="UDID1")
        self.assertEqual(cmd, ["/usr/bin/ideviceinstaller", "-u", "UDID1", "install", "/tmp/App.ipa"])

    def test_is_valid_ipa_path_rejects_non_ipa(self):
        self.assertFalse(IpaSideloadHelper.is_valid_ipa_path("/nonexistent/file.txt"))

class TestControllerMixinsAndUiHooks(unittest.TestCase):
    def test_wifi_sync_mixin_toggle_and_callback(self):
        from iphone_remote import WifiSyncMixin

        class DummyApp(WifiSyncMixin):
            def __init__(self):
                self.is_closing = False
                self.selected_udid = "UDID-TEST"
                self.statuses = []

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

            def _ui_call(self, fn):
                fn()

        app = DummyApp()
        app._on_wifi_sync_complete(True, True, "OK")
        self.assertEqual(app.statuses[-1][1], "ok")
        app._on_wifi_sync_complete(True, False, "Err")
        self.assertEqual(app.statuses[-1][1], "error")

    def test_device_info_mixin_status_update(self):
        from iphone_remote import DeviceNameInfoMixin

        class DummyInfoApp(DeviceNameInfoMixin):
            def __init__(self):
                self.is_closing = False
                self.statuses = []

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

        app = DummyInfoApp()
        app._on_status_ready({"device_name": "iPhone", "activation_state": "Activated", "is_supervised": "true"})
        self.assertEqual(app.statuses[-1][1], "ok")
        app._on_status_failed("timeout")
        self.assertEqual(app.statuses[-1][1], "error")

class TestIfuseAndIpaMixins(unittest.TestCase):
    @patch("ios_core.shutil.which", return_value="/usr/bin/fusermount")
    @patch("iphone_remote.subprocess.run")
    def test_unmount_ifuse_success(self, mock_run, _mock_which):
        from iphone_remote import IfuseBrowserMixin
        mock_run.return_value = unittest.mock.MagicMock(returncode=0, stdout="", stderr="")

        class DummyIfuseApp(IfuseBrowserMixin):
            def __init__(self):
                self.is_closing = False
                self._active_ifuse_mount = "/tmp/iosctrl_mnt"
                self.statuses = []

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

        app = DummyIfuseApp()
        app.unmount_ifuse()
        self.assertIsNone(app._active_ifuse_mount)
        self.assertEqual(app.statuses[-1][1], "ok")

    @patch("ios_core.shutil.which", return_value="/usr/bin/ideviceinstaller")
    @patch("iphone_remote.subprocess.run")
    def test_ipa_install_worker_success(self, mock_run, _mock_which):
        from iphone_remote import IpaSideloadMixin
        mock_run.return_value = unittest.mock.MagicMock(returncode=0, stdout="Complete", stderr="")

        class DummyIpaApp(IpaSideloadMixin):
            def __init__(self):
                self.is_closing = False
                self.statuses = []

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

            def _ui_call(self, fn):
                fn()

        app = DummyIpaApp()
        app._ipa_install_worker("/tmp/Test.ipa", "UDID-1")
        self.assertEqual(app.statuses[-1][1], "ok")

class TestBackupManagerHelperAndMixin(unittest.TestCase):
    @patch("ios_core.shutil.which", return_value="/usr/bin/idevicebackup2")
    def test_build_backup_command(self, _mock_which):
        from ios_core import BackupManagerHelper
        cmd = BackupManagerHelper.build_backup_command("/tmp/bk", udid="UDID9", full_backup=True)
        self.assertEqual(cmd, ["/usr/bin/idevicebackup2", "-u", "UDID9", "backup", "--full", "/tmp/bk"])

    def test_backup_mixin_complete_callbacks(self):
        from iphone_remote import BackupManagerMixin

        class DummyBackupApp(BackupManagerMixin):
            def __init__(self):
                self.is_closing = False
                self.statuses = []

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

        app = DummyBackupApp()
        app._on_backup_complete(True, "Done")
        self.assertEqual(app.statuses[-1][1], "ok")
        app._on_backup_complete(False, "Disk full")
        self.assertEqual(app.statuses[-1][1], "error")

class TestSyslogDiagnosticsHelperAndMixin(unittest.TestCase):
    @patch("ios_core.shutil.which", return_value="/usr/bin/idevicesyslog")
    def test_build_syslog_command_and_filter(self, _mock_which):
        from ios_core import SyslogDiagnosticsHelper
        cmd = SyslogDiagnosticsHelper.build_syslog_command(udid="UDID7", process_filter="SpringBoard")
        self.assertEqual(cmd, ["/usr/bin/idevicesyslog", "-u", "UDID7", "-p", "SpringBoard"])
        self.assertTrue(SyslogDiagnosticsHelper.matches_filter("Dec 14 SpringBoard[100]: event", "springboard"))
        self.assertFalse(SyslogDiagnosticsHelper.matches_filter("Dec 14 backboardd[80]: event", "springboard"))

    def test_syslog_mixin_stop_sets_flag(self):
        from iphone_remote import SyslogDiagnosticsMixin

        class DummySyslogApp(SyslogDiagnosticsMixin):
            def __init__(self):
                self._syslog_stop = False
                self._syslog_proc = None

        app = DummySyslogApp()
        app.stop_syslog_stream()
        self.assertTrue(app._syslog_stop)

class TestBackupRestoreHelperAndMixin(unittest.TestCase):
    @patch("ios_core.shutil.which", return_value="/usr/bin/idevicebackup2")
    def test_build_restore_command(self, _mock_which):
        from ios_core import BackupRestoreHelper
        cmd = BackupRestoreHelper.build_restore_command("/tmp/bk", udid="UDID5", reboot=True, system_domains=False)
        self.assertEqual(cmd, ["/usr/bin/idevicebackup2", "-u", "UDID5", "restore", "--reboot", "/tmp/bk"])

    def test_restore_mixin_complete_callbacks(self):
        from iphone_remote import BackupRestoreMixin

        class DummyRestoreApp(BackupRestoreMixin):
            def __init__(self):
                self.is_closing = False
                self.statuses = []

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

        app = DummyRestoreApp()
        app._on_restore_complete(True, "Restored")
        self.assertEqual(app.statuses[-1][1], "ok")
        app._on_restore_complete(False, "Failed")
        self.assertEqual(app.statuses[-1][1], "error")

class TestUiBuildersAndWorkers(unittest.TestCase):
    def test_ui_attach_builders_headless(self):
        import sys
        import types
        from unittest.mock import MagicMock

        class DummyVar:
            def __init__(self, value=None):
                self.value = value

            def get(self):
                return self.value

            def set(self, v):
                self.value = v

        class DummyWidget:
            def __init__(self, *args, **kwargs):
                self.kwargs = kwargs

            def pack(self, *args, **kwargs):
                return self

            def configure(self, **kwargs):
                self.kwargs.update(kwargs)

            def drop_target_register(self, *args, **kwargs):
                pass

            def dnd_bind(self, *args, **kwargs):
                pass

        tk_mod = types.ModuleType("tkinter")
        tk_mod.StringVar = lambda value=None, **kw: DummyVar(value)
        tk_mod.BooleanVar = lambda value=False, **kw: DummyVar(value)
        tk_mod.LEFT = "left"
        tk_mod.DISABLED = "disabled"
        tk_mod.NORMAL = "normal"

        ttk_mod = types.ModuleType("tkinter.ttk")
        ttk_mod.Frame = DummyWidget
        ttk_mod.Label = DummyWidget
        ttk_mod.Entry = DummyWidget
        ttk_mod.Checkbutton = DummyWidget
        ttk_mod.Button = DummyWidget
        tk_mod.ttk = ttk_mod

        with unittest.mock.patch.dict(sys.modules, {"tkinter": tk_mod, "tkinter.ttk": ttk_mod}):
            import importlib
            import ios_ui
            importlib.reload(ios_ui)

            app = types.SimpleNamespace(
                on_ipa_drop=MagicMock(),
                start_ios_backup=MagicMock(),
                start_syslog_stream=MagicMock(),
                stop_syslog_stream=MagicMock(),
                start_ios_restore=MagicMock(),
            )
            parent = DummyWidget()
            self.assertTrue(ios_ui.attach_ipa_drop_target(app, DummyWidget()))
            self.assertIsNotNone(ios_ui.attach_backup_controls(app, parent))
            self.assertIsNotNone(ios_ui.attach_syslog_controls(app, parent))
            self.assertIsNotNone(ios_ui.attach_restore_controls(app, parent))

    @patch("ios_core.shutil.which", return_value="/usr/bin/idevicebackup2")
    @patch("iphone_remote.subprocess.run")
    def test_backup_and_restore_workers(self, mock_run, _mock_which):
        from iphone_remote import BackupManagerMixin, BackupRestoreMixin
        mock_run.return_value = unittest.mock.MagicMock(returncode=0, stdout="OK", stderr="")

        class DummyWorkerApp(BackupManagerMixin, BackupRestoreMixin):
            def __init__(self):
                self.is_closing = False
                self.statuses = []

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

            def _ui_call(self, fn):
                fn()

        app = DummyWorkerApp()
        app._backup_worker("/tmp/bk", "UDID-W", False)
        self.assertEqual(app.statuses[-1][1], "ok")
        app._restore_worker("/tmp/bk", "UDID-W", True)
        self.assertEqual(app.statuses[-1][1], "ok")

class TestSyslogAndIpaPaths(unittest.TestCase):
    def test_syslog_reader_worker_filters_and_logs(self):
        from iphone_remote import SyslogDiagnosticsMixin

        class DummyProc:
            def __init__(self, lines):
                self.stdout = iter(lines)
                self.terminated = False

            def terminate(self):
                self.terminated = True

        class DummySyslogStreamApp(SyslogDiagnosticsMixin):
            def __init__(self):
                self.is_closing = False
                self._syslog_stop = False
                self._syslog_proc = None
                self.logs = []
                self.statuses = []

            def append_log(self, line):
                self.logs.append(line)

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

            def _ui_call(self, fn):
                fn()

        app = DummySyslogStreamApp()
        proc = DummyProc(["SpringBoard active\n", "kernel thermal ok\n", "SpringBoard wake\n"])
        app._syslog_reader_worker(proc, "SpringBoard")
        self.assertEqual(app.logs, ["SpringBoard active", "SpringBoard wake"])
        self.assertTrue(proc.terminated)
        self.assertEqual(app.statuses[-1][1], "ok")

    def test_ipa_on_drop_and_worker_error(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from iphone_remote import IpaSideloadMixin

        class ImmediateThread:
            def __init__(self, target=None, args=(), kwargs=None, daemon=None):
                self._target = target
                self._args = args
                self._kwargs = kwargs or {}

            def start(self):
                if self._target:
                    self._target(*self._args, **self._kwargs)

        class DummyIpaApp(IpaSideloadMixin):
            def __init__(self):
                self.is_closing = False
                self.selected_udid = "UDID-IPA"
                self.current_udid = "UDID-IPA"
                self.statuses = []
                self.logs = []

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

            def append_log(self, msg):
                self.logs.append(msg)

            def _ui_call(self, fn):
                fn()

        app = DummyIpaApp()
        drop_handler = getattr(app, "on_ipa_drop", None) or getattr(app, "handle_ipa_drop", None)
        with tempfile.TemporaryDirectory() as tmpdir, \
             patch("ios_core.shutil.which", return_value="/usr/bin/ideviceinstaller"), \
             patch("iphone_remote.subprocess.run") as mock_run, \
             patch("iphone_remote.threading.Thread", ImmediateThread):
            mock_run.return_value = unittest.mock.MagicMock(returncode=0, stdout="Complete", stderr="")
            ipa_file = Path(tmpdir) / "Sample.ipa"
            ipa_file.write_bytes(b"PK\x03\x04")
            if callable(drop_handler):
                drop_handler(f"{{{ipa_file}}}")
                self.assertTrue(len(app.statuses) > 0 or len(app.logs) > 0)

        worker_fn = getattr(app, "_ipa_install_worker", None) or getattr(app, "_install_ipa_worker", None)
        if callable(worker_fn):
            with patch("ios_core.shutil.which", return_value="/usr/bin/ideviceinstaller"), \
                 patch("iphone_remote.subprocess.run", side_effect=RuntimeError("install boom")):
                worker_fn("/tmp/Sample.ipa", "UDID-IPA")
                self.assertEqual(app.statuses[-1][1], "error")

class TestUserManualHelperAndMixin(unittest.TestCase):
    def test_load_manual_text_and_mixin(self):
        import sys
        import tempfile
        import types
        from pathlib import Path
        from ios_core import UserManualHelper
        from iphone_remote import UserManualMixin

        with tempfile.TemporaryDirectory() as tmpdir:
            mpath = Path(tmpdir) / "USER_MANUAL.md"
            mpath.write_text("# iosCtrl Manual\nSample section.\n", encoding="utf-8")
            loaded = UserManualHelper.load_manual_text(str(mpath))
            self.assertIn("Sample section.", loaded)

        class DummyText:
            def __init__(self, *args, **kwargs):
                self.content = []
                self.kwargs = kwargs

            def pack(self, *args, **kwargs):
                return self

            def insert(self, _idx, text):
                self.content.append(text)

            def configure(self, **kwargs):
                self.kwargs.update(kwargs)

        class DummyWin:
            def __init__(self, *args, **kwargs):
                pass

            def title(self, *args):
                pass

            def geometry(self, *args):
                pass

        tk_mod = types.ModuleType("tkinter")
        tk_mod.Toplevel = DummyWin
        tk_mod.WORD = "word"
        tk_mod.END = "end"
        tk_mod.BOTH = "both"
        tk_mod.DISABLED = "disabled"

        st_mod = types.ModuleType("tkinter.scrolledtext")
        st_mod.ScrolledText = DummyText
        tk_mod.scrolledtext = st_mod

        class DummyManualApp(UserManualMixin):
            def __init__(self):
                self.is_closing = False
                self.root = None
                self.statuses = []

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

        with unittest.mock.patch.dict(sys.modules, {"tkinter": tk_mod, "tkinter.scrolledtext": st_mod}), \
             unittest.mock.patch("ios_core.UserManualHelper.load_manual_text", return_value="Manual body"):
            app = DummyManualApp()
            win = app.open_user_manual()
            self.assertIsNotNone(win)
            self.assertEqual(app.statuses[-1][1], "ok")

class TestManualViewerSearchAndReload(unittest.TestCase):
    def test_filter_and_reload_manual(self):
        from unittest.mock import patch
        from ios_core import ManualViewerHelper
        from iphone_remote import ManualViewerSearchMixin

        sample = "Alpha line\nBeta syslog entry\nGamma line"
        self.assertEqual(ManualViewerHelper.filter_manual_text(sample, "syslog"), "Beta syslog entry")
        self.assertIn("No matching lines for:", ManualViewerHelper.filter_manual_text(sample, "missing"))

        class DummyApp(ManualViewerSearchMixin):
            def __init__(self):
                self.is_closing = False
                self.statuses = []

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

        app = DummyApp()
        with patch("ios_core.UserManualHelper.load_manual_text", return_value=sample):
            reloaded = app.reload_user_manual()
            self.assertEqual(reloaded, sample)
            self.assertEqual(app.statuses[-1][1], "ok")

class TestDeviceToolsHelperAndMixin(unittest.TestCase):
    @patch("ios_core.shutil.which", side_effect=lambda name: f"/usr/bin/{name}")
    def test_device_tools_command_builders(self, _mock_which):
        from ios_core import DeviceToolsHelper
        self.assertEqual(
            DeviceToolsHelper.build_app_list_cmd("UDID-1"),
            ["/usr/bin/ideviceinstaller", "-u", "UDID-1", "-l", "-o", "list_user"],
        )
        self.assertEqual(
            DeviceToolsHelper.build_app_uninstall_cmd("com.example.app", "UDID-1"),
            ["/usr/bin/ideviceinstaller", "-u", "UDID-1", "-U", "com.example.app"],
        )
        self.assertEqual(
            DeviceToolsHelper.build_screenshot_cmd("/tmp/shot.png", "UDID-1"),
            ["/usr/bin/idevicescreenshot", "-u", "UDID-1", "/tmp/shot.png"],
        )
        self.assertEqual(
            DeviceToolsHelper.build_reboot_cmd("UDID-1"),
            ["/usr/bin/idevicediagnostics", "-u", "UDID-1", "restart"],
        )

    @patch("ios_core.shutil.which", side_effect=lambda name: f"/usr/bin/{name}")
    @patch("iphone_remote.subprocess.run")
    def test_device_tools_mixin_actions(self, mock_run, _mock_which):
        from iphone_remote import DeviceToolsMixin
        mock_run.return_value = unittest.mock.MagicMock(returncode=0, stdout="com.example.app - Demo", stderr="")

        class ImmediateThread:
            def __init__(self, target=None, args=(), kwargs=None, daemon=None):
                self._target = target
                self._args = args
                self._kwargs = kwargs or {}

            def start(self):
                if self._target:
                    self._target(*self._args, **self._kwargs)

        class DummyVar:
            def __init__(self, v=""):
                self.v = v

            def get(self):
                return self.v

        class DummyToolsApp(DeviceToolsMixin):
            def __init__(self):
                self.is_closing = False
                self.selected_udid = "UDID-1"
                self.bundle_id_var = DummyVar("com.example.app")
                self.logs = []
                self.statuses = []

            def append_log(self, line):
                self.logs.append(line)

            def set_status(self, msg, kind="info"):
                self.statuses.append((msg, kind))

            def _ui_call(self, fn):
                fn()

        with patch("iphone_remote.threading.Thread", ImmediateThread):
            app = DummyToolsApp()
            app.list_installed_apps()
            self.assertIn("com.example.app - Demo", app.logs)
            app.uninstall_ios_app()
            app.capture_ios_screenshot("/tmp/test_shot.png")
            app.reboot_ios_device()
            self.assertEqual(app.statuses[-1][1], "ok")

class TestNewUiBuilders(unittest.TestCase):
    def test_manual_and_device_tools_ui_builders(self):
        import importlib
        import sys
        import types
        from unittest.mock import MagicMock

        class DummyVar:
            def __init__(self, value=None):
                self.value = value

            def get(self):
                return self.value

            def set(self, v):
                self.value = v

        class DummyWidget:
            def __init__(self, *args, **kwargs):
                self.kwargs = kwargs

            def pack(self, *args, **kwargs):
                return self

            def configure(self, **kwargs):
                self.kwargs.update(kwargs)

        tk_mod = types.ModuleType("tkinter")
        tk_mod.StringVar = lambda value=None, **kw: DummyVar(value)
        tk_mod.LEFT = "left"

        ttk_mod = types.ModuleType("tkinter.ttk")
        ttk_mod.Frame = DummyWidget
        ttk_mod.Label = DummyWidget
        ttk_mod.Entry = DummyWidget
        ttk_mod.Button = DummyWidget
        tk_mod.ttk = ttk_mod

        with unittest.mock.patch.dict(sys.modules, {"tkinter": tk_mod, "tkinter.ttk": ttk_mod}):
            import ios_ui
            importlib.reload(ios_ui)

            app = types.SimpleNamespace(
                open_user_manual=MagicMock(),
                filter_user_manual=MagicMock(),
                reload_user_manual=MagicMock(),
                list_installed_apps=MagicMock(),
                uninstall_ios_app=MagicMock(),
                capture_ios_screenshot=MagicMock(),
                reboot_ios_device=MagicMock(),
            )
            parent = DummyWidget()
            self.assertIsNotNone(ios_ui.attach_manual_controls(app, parent))
            self.assertIsNotNone(ios_ui.attach_manual_viewer_controls(app, parent))
            self.assertIsNotNone(ios_ui.attach_device_tools_controls(app, parent))
