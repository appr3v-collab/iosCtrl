"""Device specification collection, formatting, and export utilities."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

BYTES_PER_GB = 1024**3


@dataclass(frozen=True)
class DeviceSpecReport:
    """Structured representation of collected iOS device specifications."""

    udid: str | None
    use_network: bool
    info: dict[str, str]
    disk: dict[str, str]
    raw_main: str
    raw_disk: str
    disk_timed_out: bool = False

    @property
    def total_bytes(self) -> int:
        return _safe_int(self.disk.get("TotalDataCapacity", "0"))

    @property
    def available_bytes(self) -> int:
        return _safe_int(self.disk.get("TotalDataAvailable", "0"))

    @property
    def total_gb(self) -> float:
        return self.total_bytes / BYTES_PER_GB

    @property
    def available_gb(self) -> float:
        return self.available_bytes / BYTES_PER_GB

    def to_dict(self) -> dict[str, Any]:
        """Serialize report into a JSON-compatible dictionary."""
        return {
            "udid": self.udid,
            "use_network": self.use_network,
            "disk_timed_out": self.disk_timed_out,
            "info": dict(self.info),
            "disk": dict(self.disk),
            "storage": {
                "available_bytes": self.available_bytes,
                "total_bytes": self.total_bytes,
                "available_gb": round(self.available_gb, 2),
                "total_gb": round(self.total_gb, 2),
                "raw_status": self.raw_disk if self.disk_timed_out else None,
            },
        }


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


class DeviceSpecService:
    """Collects, formats, and exports iOS device specifications."""

    def __init__(
        self,
        run_sync_fn: Callable[..., tuple[Any, str]],
        parse_info_fn: Callable[[str], Mapping[str, str]],
        disk_timeout: float = 6.0,
    ) -> None:
        self._run_sync = run_sync_fn
        self._parse_info = parse_info_fn
        self._disk_timeout = disk_timeout

    def collect(
        self,
        udid: str | None = None,
        use_network: bool = False,
    ) -> DeviceSpecReport:
        """Query main device info and disk usage with timeout protection."""
        _, raw_main = self._run_sync(
            "ideviceinfo",
            [],
            udid=udid,
            use_network=use_network,
            timeout=6,
        )
        raw_main_str = raw_main or ""

        disk_timed_out = False
        try:
            _, raw_disk = self._run_sync(
                "ideviceinfo",
                ["-q", "com.apple.disk_usage"],
                udid=udid,
                use_network=use_network,
                timeout=self._disk_timeout,
            )
            raw_disk_str = raw_disk or ""
        except subprocess.TimeoutExpired:
            disk_timed_out = True
            raw_disk_str = f"Disk usage query timed out after {int(self._disk_timeout)}s."

        parsed_info = dict(self._parse_info(raw_main_str))
        parsed_disk = {} if disk_timed_out else dict(self._parse_info(raw_disk_str))

        return DeviceSpecReport(
            udid=udid,
            use_network=use_network,
            info=parsed_info,
            disk=parsed_disk,
            raw_main=raw_main_str,
            raw_disk=raw_disk_str,
            disk_timed_out=disk_timed_out,
        )

    @staticmethod
    def format_text(report: DeviceSpecReport) -> str:
        """Render a human-readable plain-text device report."""
        info = report.info
        storage_line = (
            report.raw_disk
            if report.disk_timed_out
            else (
                f"{report.available_gb:.1f} GB free / "
                f"{report.total_gb:.1f} GB total"
            )
        )
        return (
            f"Device Name:   {info.get('DeviceName', 'Unknown')}\n"
            f"Product Type:  {info.get('ProductType', 'Unknown')}\n"
            f"iOS Version:   iOS {info.get('ProductVersion', '?')} "
            f"({info.get('BuildVersion', '?')})\n"
            f"Wi-Fi MAC:     {info.get('WiFiAddress', 'Unknown')}\n"
            f"Activation:    {info.get('ActivationState', 'Unknown')}\n"
            f"----------------------------------------------\n"
            f"Data Storage:  {storage_line}"
        )

    @classmethod
    def format_markdown(cls, report: DeviceSpecReport) -> str:
        """Render a Markdown report suitable for notes, issues, or docs."""
        info = report.info
        storage_val = (
            f"*{report.raw_disk}*"
            if report.disk_timed_out
            else (
                f"{report.available_gb:.1f} GB free / "
                f"{report.total_gb:.1f} GB total"
            )
        )
        lines = [
            f"# iOS Device Specs — {info.get('DeviceName', 'Unknown')}",
            "",
            "| Field | Value |",
            "| --- | --- |",
            f"| UDID | `{report.udid or 'Default'}` |",
            f"| Product Type | `{info.get('ProductType', 'Unknown')}` |",
            f"| iOS Version | iOS {info.get('ProductVersion', '?')} ({info.get('BuildVersion', '?')}) |",
            f"| Wi-Fi MAC | `{info.get('WiFiAddress', 'Unknown')}` |",
            f"| Activation | {info.get('ActivationState', 'Unknown') } |",
            f"| Data Storage | {storage_val} |",
        ]
        return "\n".join(lines)

    @classmethod
    def format_json(cls, report: DeviceSpecReport) -> str:
        """Render formatted JSON for structured export."""
        return json.dumps(report.to_dict(), indent=2, sort_keys=True)

    @classmethod
    def export_report(
        cls,
        report: DeviceSpecReport,
        target_path: str | Path,
        fmt: str | None = None,
    ) -> Path:
        """Write report to disk as `.json`, `.md`, or `.txt`."""
        path = Path(target_path)
        resolved_fmt = (fmt or path.suffix.lstrip(".") or "txt").lower()

        if resolved_fmt == "json":
            content = cls.format_json(report)
        elif resolved_fmt in ("md", "markdown"):
            content = cls.format_markdown(report)
        elif resolved_fmt in ("txt", "text"):
            content = cls.format_text(report)
        else:
            raise ValueError(f"Unsupported export format: {resolved_fmt}")

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path
