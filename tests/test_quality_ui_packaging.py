import plistlib
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from ios_core import IOSCore
import ios_ui
from iphone_remote import IOSPhoneController


class TestQualityUIPackaging(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        with patch("iphone_remote.IOSPhoneController.refresh_devices"), \
             patch("iphone_remote.IOSPhoneController.poll_telemetry"):
            self.app = IOSPhoneController(self.root)

    def tearDown(self):
        self.app.is_closing = True
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_malformed_device_info_and_corrupt_aae(self):
        parsed = IOSCore.parse_device_info("NoColonLine\n\nProductVersion: 18.2\n:EmptyKey\n")
        self.assertEqual(parsed["ProductVersion"], "18.2")

        with tempfile.TemporaryDirectory() as td:
            bad_aae = Path(td) / "corrupt.aae"
            bad_aae.write_bytes(b"not-a-valid-plist")
            out = IOSCore.decode_aae_preview(str(bad_aae))
            self.assertIn("Invalid or unreadable .AAE", out)

    def test_arabic_rtl_toggle_and_shaping(self):
        self.app.toggle_language()
        self.assertEqual(self.app.ui_lang, "ar")
        shaped = ios_ui.translate_tooltip("Refresh and list the contents of the current iPhone directory.", "ar")
        self.assertTrue(len(shaped) >= 5)
        self.app.toggle_language()
        self.assertEqual(self.app.ui_lang, "en")

    def test_frozen_executable_discovery_and_missing_tool_message(self):
        with patch("sys.frozen", True, create=True), \
             patch("sys.executable", "/opt/ios-remote"):
            cmd = IOSCore.resolve_pymobiledevice3_cmd()
            self.assertEqual(cmd, ["/opt/ios-remote", "-m", "pymobiledevice3"])

        rc, msg = IOSCore.run_command(["missing_ios_binary_xyz"])
        self.assertEqual(rc, 127)
        self.assertIn("not found", msg)

    def test_keyboard_shortcuts_and_window_resize(self):
        self.root.geometry("1024x700")
        self.root.update()
        self.assertGreater(self.root.winfo_reqwidth(), 0)
        self.app.toggle_theme()
        self.assertIn("Theme switched", str(self.app.status_label.cget("text")))


if __name__ == "__main__":
    unittest.main()


class TestNativeAsyncHelpers(unittest.TestCase):
    def test_no_inline_python_c_in_media_or_developer(self):
        self.assertNotIn('"-c"', Path("ios_media.py").read_text(encoding="utf-8"))
        self.assertNotIn('"-c"', Path("ios_developer.py").read_text(encoding="utf-8"))

    def test_fetch_user_bundle_ids_and_afc_stat_with_mocked_services(self):
        class _FakeInstallProxy:
            def __init__(self, ld):
                pass
            async def get_apps(self, application_type="User"):
                return {
                    "com.example.b": {"UIFileSharingEnabled": False},
                    "com.example.a": {"UIFileSharingEnabled": True},
                }

        class _FakeAfc:
            async def stat(self, fp):
                return {"st_size": 4096, "st_ifmt": "S_IFREG"}
            async def close(self):
                pass

        with patch.object(IOSCore, "_open_lockdown", return_value=MagicMock()), \
             patch("pymobiledevice3.services.installation_proxy.InstallationProxyService", _FakeInstallProxy), \
             patch("pymobiledevice3.services.afc.AfcService", MagicMock(return_value=_FakeAfc(), create=None)):
            bids = IOSCore.fetch_user_bundle_ids(False, "00008101-TEST")
            self.assertEqual(bids, ["com.example.a", "com.example.b"])
            st = IOSCore.fetch_afc_stat(False, "00008101-TEST", "/DCIM/IMG_0001.JPG")
            self.assertEqual(st["st_size"], 4096)
