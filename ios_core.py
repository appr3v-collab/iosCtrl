import json
import os
import re
import shutil
import subprocess

class IOSCore:
    """Stateless & config-aware helper layer for libimobiledevice & pymobiledevice3."""

    DEFAULT_CFG = {
        "theme": "dark",
        "sash_pos": 560,
        "macros": [],
    }

    def __init__(self, cfg_file=None):
        self.cfg_file = cfg_file or os.path.expanduser("~/.ios_remote_cfg.json")

    def load_config(self):
        cfg = dict(self.DEFAULT_CFG)
        cfg["macros"] = []
        if os.path.exists(self.cfg_file):
            try:
                with open(self.cfg_file, encoding="utf-8") as f:
                    data = json.load(f)
                cfg["theme"] = data.get("theme", "dark")
                cfg["sash_pos"] = int(data.get("sash_pos", 560))
                cfg["macros"] = list(data.get("macros", []))
            except Exception:
                pass
        return cfg

    def save_config(self, data):
        try:
            with open(self.cfg_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    @staticmethod
    def build_cmd(tool, args, udid=None, use_network=True):
        cmd = [tool]
        if udid and udid != "No iOS devices found":
            cmd.extend(["-u", udid])
        if use_network and tool in ("ideviceinfo", "idevicesyslog", "idevicediagnostics", "ideviceinstaller", "idevicescreenshot"):
            cmd.append("-n")
        cmd.extend(args)
        return cmd

    @staticmethod
    def parse_udids(idevice_id_output):
        seen = []
        for line in idevice_id_output.splitlines():
            clean = line.strip().split()[0] if line.strip() else ""
            if clean and clean not in seen:
                seen.append(clean)
        return seen

    @staticmethod
    def parse_device_info(raw_text):
        info = {}
        for line in raw_text.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                info[k.strip()] = v.strip()
        return info

    @staticmethod
    def parse_battery_telemetry(raw_battery_text):
        info = IOSCore.parse_device_info(raw_battery_text)
        cap = info.get("BatteryCurrentCapacity")
        if not cap:
            return None
        charging = " [Chg]" if info.get("BatteryIsCharging", "").lower() == "true" else ""
        temp_raw = info.get("Temperature")
        if temp_raw and temp_raw.isdigit():
            t_val = int(temp_raw)
            celsius = t_val / 100.0 if t_val > 1000 else t_val / 10.0
            t_str = f"{celsius:.1f}°C"
        else:
            t_str = "--°C"
        return f"Bat: {cap}%{charging} | {t_str}"

    @staticmethod
    def parse_apps_list(raw_apps_text):
        apps = []
        for line in raw_apps_text.splitlines():
            line = line.strip()
            if not line or line.startswith("CFBundleIdentifier"):
                continue
            # ideviceinstaller -l outputs: com.example.app, "1.0", "App Name"
            parts = [p.strip().strip('"') for p in line.split(",")]
            if parts and "." in parts[0]:
                label = f"{parts[0]} ({parts[2]})" if len(parts) >= 3 and parts[2] else parts[0]
                apps.append((parts[0], label))
        return sorted(apps, key=lambda x: x[0].lower())

    @staticmethod
    def has_tool(name):
        return shutil.which(name) is not None

    @staticmethod
    def run_sync(tool, args, udid=None, use_network=True, timeout=10):
        cmd = IOSCore.build_cmd(tool, args, udid=udid, use_network=use_network)
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return res.returncode, (res.stdout.strip() or res.stderr.strip())
