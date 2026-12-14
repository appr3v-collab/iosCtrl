"""Unit tests for DeviceSpecService and DeviceSpecReport."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from ios_specs import BYTES_PER_GB, DeviceSpecService


def _fake_parse(raw: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in raw.splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            result[key.strip()] = val.strip()
    return result


class TestDeviceSpecService(unittest.TestCase):
    def test_collect_and_format_text(self) -> None:
        total = 128 * BYTES_PER_GB
        free = 64 * BYTES_PER_GB

        def fake_run_sync(tool: str, args: list[str], **kwargs):
            if not args:
                return (
                    0,
                    "DeviceName: iPhone Test\n"
                    "ProductType: iPhone15,2\n"
                    "ProductVersion: 18.2\n"
                    "BuildVersion: 22C152\n"
                    "WiFiAddress: AA:BB:CC:DD:EE:FF\n"
                    "ActivationState: Activated\n",
                )
            return 0, f"TotalDataCapacity: {total}\nTotalDataAvailable: {free}\n"

        service = DeviceSpecService(run_sync_fn=fake_run_sync, parse_info_fn=_fake_parse)
        report = service.collect(udid="00008120-TESTUDID", use_network=False)
        text = service.format_text(report)

        self.assertFalse(report.disk_timed_out)
        self.assertIn("Device Name:   iPhone Test", text)
        self.assertIn("Product Type:  iPhone15,2", text)
        self.assertIn("Data Storage:  64.0 GB free / 128.0 GB total", text)

    def test_disk_timeout_fallback_preserves_main_info(self) -> None:
        def fake_run_sync(tool: str, args: list[str], **kwargs):
            if not args:
                return 0, "DeviceName: TimeoutPhone\nActivationState: Activated\n"
            raise subprocess.TimeoutExpired(cmd="ideviceinfo", timeout=6)

        service = DeviceSpecService(
            run_sync_fn=fake_run_sync,
            parse_info_fn=_fake_parse,
            disk_timeout=6.0,
        )
        report = service.collect(udid="UDID-123", use_network=True)
        text = service.format_text(report)

        self.assertTrue(report.disk_timed_out)
        self.assertEqual(report.info.get("DeviceName"), "TimeoutPhone")
        self.assertIn("Disk usage query timed out after 6s.", text)

    def test_export_json_and_markdown(self) -> None:
        def fake_run_sync(tool: str, args: list[str], **kwargs):
            if not args:
                return 0, "DeviceName: ExportPhone\nProductVersion: 18.0\n"
            return 0, f"TotalDataCapacity: {64 * BYTES_PER_GB}\nTotalDataAvailable: {16 * BYTES_PER_GB}\n"

        service = DeviceSpecService(run_sync_fn=fake_run_sync, parse_info_fn=_fake_parse)
        report = service.collect(udid="UDID-EXP", use_network=False)

        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = service.export_report(report, Path(tmpdir) / "spec.json")
            md_path = service.export_report(report, Path(tmpdir) / "spec.md")

            payload = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["info"]["DeviceName"], "ExportPhone")
            self.assertEqual(payload["storage"]["total_gb"], 64.0)

            md_text = md_path.read_text(encoding="utf-8")
            self.assertIn("# iOS Device Specs — ExportPhone", md_text)
            self.assertIn("16.0 GB free / 64.0 GB total", md_text)


if __name__ == "__main__":
    unittest.main()
