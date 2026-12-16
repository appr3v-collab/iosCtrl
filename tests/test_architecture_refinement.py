import subprocess
import tkinter as tk
import unittest
from unittest.mock import MagicMock, patch

from ios_core import DeviceTargetRouter, IOSCommandRunner, IOSCore
from iphone_remote import IOSPhoneController

class TestArchitectureRefinement(unittest.TestCase):
    def test_device_target_router_usb_wifi_and_usb_only_gating(self):
        self.assertEqual(DeviceTargetRouter.parse_target("", False), ("none", ""))
        self.assertEqual(DeviceTargetRouter.parse_target("No iOS devices found", True), ("none", ""))
        self.assertEqual(DeviceTargetRouter.parse_target("00008101-AAA", False), ("usb", "00008101-AAA"))
        self.assertEqual(DeviceTargetRouter.parse_target("00008101-AAA", True), ("wifi_usbmux", "00008101-AAA"))
        self.assertEqual(DeviceTargetRouter.parse_target("192.168.3.120 (Abbass-iPhone.local)", False), ("wifi_ip", "192.168.3.120"))

        cmd, err = DeviceTargetRouter.route_tool("idevicepair", ["pair"], "192.168.3.120")
        self.assertIsNone(cmd)
        self.assertIn("requires a USB cable", err)

        cmd_ok, err_ok = DeviceTargetRouter.route_tool("ideviceinfo", ["-k", "ProductVersion"], "192.168.3.120")
        self.assertIsNone(err_ok)
        self.assertIn("--mobdev2-host", cmd_ok)
        self.assertIn("ProductVersion", cmd_ok)

    def test_ios_command_runner_dependency_injection(self):
        fake_run = MagicMock(return_value=MagicMock(returncode=0, stdout="OK_OUT\n", stderr=""))
        runner = IOSCommandRunner(run_fn=fake_run)
        rc, out = runner.run(["echo", "hi"], timeout=5)
        self.assertEqual(rc, 0)
        self.assertEqual(out, "OK_OUT")
        fake_run.assert_called_once()

        timeout_runner = IOSCommandRunner(run_fn=MagicMock(side_effect=subprocess.TimeoutExpired(["x"], 3)))
        rc_t, out_t = timeout_runner.run(["x"], timeout=3)
        self.assertEqual(rc_t, 124)
        self.assertIn("timed out", out_t)

    def test_standalone_mixin_imports_without_circular_dependency(self):
        import ios_media
        import ios_developer
        self.assertTrue(hasattr(ios_media, "MediaBrowserMixin"))
        self.assertTrue(hasattr(ios_developer, "DeveloperToolsMixin"))

if __name__ == "__main__":
    unittest.main()
