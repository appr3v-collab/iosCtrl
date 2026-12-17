import socket
import json
import os
import re
import shutil
import subprocess
import tempfile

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
        """Load validated settings, falling back safely when the file is invalid."""
        cfg = dict(self.DEFAULT_CFG)
        cfg["macros"] = []
        try:
            with open(self.cfg_file, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return cfg
            theme = data.get("theme", cfg["theme"])
            if isinstance(theme, str) and theme:
                cfg["theme"] = theme
            try:
                cfg["sash_pos"] = int(data.get("sash_pos", cfg["sash_pos"]))
            except (TypeError, ValueError):
                pass
            macros = data.get("macros", [])
            if isinstance(macros, list):
                cfg["macros"] = macros
        except FileNotFoundError:
            pass
        except (OSError, UnicodeError, json.JSONDecodeError):
            # Preserve safe defaults; callers can still start if settings are damaged.
            pass
        return cfg

    def save_config(self, data):
        """Atomically persist settings; propagate failures to the caller."""
        if not isinstance(data, dict):
            raise TypeError("Configuration must be a dictionary.")
        target = os.fspath(self.cfg_file)
        parent = os.path.dirname(os.path.abspath(target))
        os.makedirs(parent, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=parent,
                prefix=f".{os.path.basename(target)}.",
                suffix=".tmp",
                delete=False,
            ) as stream:
                temp_path = stream.name
                json.dump(data, stream, indent=2, ensure_ascii=False)
                stream.write("\\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_path, target)
            temp_path = None
        finally:
            if temp_path is not None:
                try:
                    os.unlink(temp_path)
                except FileNotFoundError:
                    pass

    @staticmethod
    async def _open_lockdown(is_wifi: bool, target: str):
        import inspect
        from pymobiledevice3.lockdown import create_using_usbmux, create_using_mobdev2
        ld = create_using_mobdev2(target) if is_wifi else create_using_usbmux(serial=target or None)
        return await ld if inspect.isawaitable(ld) else ld

    @classmethod
    def fetch_user_bundle_ids(cls, is_wifi: bool, target: str) -> list[str]:
        import asyncio
        from pymobiledevice3.services.installation_proxy import InstallationProxyService
        async def _run():
            ld = await cls._open_lockdown(is_wifi, target)
            apps = await InstallationProxyService(ld).get_apps(application_type="User")
            sharing = [b for b, info in apps.items() if isinstance(info, dict) and info.get("UIFileSharingEnabled")]
            others = [b for b in apps.keys() if b not in sharing]
            return sorted(sharing) + sorted(others)
        return asyncio.run(_run())

    @classmethod
    def fetch_afc_stat(cls, is_wifi: bool, target: str, remote_fp: str) -> dict:
        import asyncio
        from pymobiledevice3.services.afc import AfcService
        async def _run():
            ld = await cls._open_lockdown(is_wifi, target)
            afc = await AfcService.create(lockdown=ld) if callable(getattr(AfcService, "create", None)) else AfcService(ld)
            try:
                return await afc.stat(remote_fp)
            finally:
                if hasattr(afc, "close"):
                    await afc.close()
        return asyncio.run(_run())

    @classmethod
    def run_dvt_app_action(cls, is_wifi: bool, target: str, action: str, bundle_id: str) -> str:
        import asyncio
        from pymobiledevice3.services.dvt.dvt_secure_socket_proxy import DvtSecureSocketProxyService
        from pymobiledevice3.services.dvt.instruments.process_control import ProcessControl
        async def _run():
            ld = await cls._open_lockdown(is_wifi, target)
            async with DvtSecureSocketProxyService(lockdown=ld) as dvt:
                pc = ProcessControl(dvt)
                if action == "kill":
                    await pc.kill(bundle_id)
                    return f"Killed {bundle_id}"
                pid = await pc.launch(bundle_id=bundle_id, kill_existing=True)
                return f"Launched {bundle_id} (PID {pid})"
        return asyncio.run(_run())

    @classmethod
    def run_dvt_simulate_location(cls, is_wifi: bool, target: str, lat: float, lon: float) -> str:
        import asyncio
        from pymobiledevice3.services.dvt.dvt_secure_socket_proxy import DvtSecureSocketProxyService
        from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation
        async def _run():
            ld = await cls._open_lockdown(is_wifi, target)
            async with DvtSecureSocketProxyService(lockdown=ld) as dvt:
                await LocationSimulation(dvt).set(lat, lon)
                return f"Simulated GPS ({lat}, {lon})"
        return asyncio.run(_run())


    @staticmethod
    def is_wifi_ip_target(target) -> bool:
        if not isinstance(target, str) or not target.strip():
            return False
        host = target.strip().split()[0]
        if host.startswith("[") and host.endswith("]"):
            host = host[1:-1]
        import ipaddress
        try:
            ipaddress.ip_address(host)
            return True
        except ValueError:
            return False

    @staticmethod
    def resolve_pymobiledevice3_cmd() -> list[str]:
        import sys
        if getattr(sys, "frozen", False):
            return [sys.executable, "-m", "pymobiledevice3"]
        base_dir = os.path.dirname(os.path.abspath(__file__))
        if os.name == "nt":
            win_pym = os.path.join(base_dir, ".venv", "Scripts", "pymobiledevice3.exe")
            if os.path.exists(win_pym):
                return [win_pym]
            found = shutil.which("pymobiledevice3")
            return [found] if found else [sys.executable, "-m", "pymobiledevice3"]
        nix_pym = os.path.join(base_dir, ".venv", "bin", "pymobiledevice3")
        if os.path.exists(nix_pym):
            return [nix_pym]
        found = shutil.which("pymobiledevice3")
        return [found] if found else [sys.executable, "-m", "pymobiledevice3"]

    @staticmethod
    def build_push_payload_json(title: str, body: str, badge: int = 1) -> str:
        return json.dumps({
            "aps": {
                "alert": {"title": str(title or ""), "body": str(body or "")},
                "badge": int(badge),
                "sound": "default",
            }
        })

    @staticmethod
    def validate_remote_afc_path(remote_path: str) -> str:
        if not isinstance(remote_path, str) or not remote_path.strip() or "\x00" in remote_path:
            raise ValueError("Invalid remote iOS path.")
        cleaned = remote_path.strip()
        if not cleaned.startswith("/"):
            cleaned = "/" + cleaned
        parts = [p for p in cleaned.split("/") if p]
        if any(p == ".." for p in parts):
            raise ValueError("Path traversal ('..') is not allowed in remote iOS paths.")
        return "/" + "/".join(parts)

    @staticmethod
    def run_command(cmd: list[str], timeout: int = 12) -> tuple[int, str]:
        if not cmd:
            return 1, "Empty command."
        kw = {"capture_output": True, "text": True, "timeout": timeout}
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        try:
            res = subprocess.run(cmd, **kw)
            return res.returncode, (res.stdout.strip() or res.stderr.strip())
        except subprocess.TimeoutExpired:
            return 124, f"Command timed out after {timeout}s."
        except FileNotFoundError:
            return 127, f"Executable not found: {cmd[0]}"
        except Exception as exc:
            return 1, str(exc)

    @staticmethod
    def parse_avahi_wifi_devices(avahi_out):
        devices = []
        seen = set()
        for line in (avahi_out or "").splitlines():
            if line.startswith("=;"):
                cols = line.split(";")
                if len(cols) >= 8:
                    host, ip = cols[6].strip(), cols[7].strip()
                    if IOSCore.is_wifi_ip_target(ip) and ip not in seen:
                        seen.add(ip)
                        devices.append(f"{ip} ({host})" if host else ip)
        return devices

    @staticmethod
    def build_cmd(tool, args, udid=None, use_network=True):
        cmd = [tool]
        if udid and udid != "No iOS devices found":
            cmd.extend(["-u", udid])
        if use_network and tool in ("ideviceinfo", "idevicesyslog", "idevicediagnostics", "ideviceinstaller", "idevicescreenshot"):
            usb_udids = []
            try:
                r = subprocess.run(["idevice_id", "-l"], capture_output=True, text=True, timeout=2)
                usb_udids = IOSCore.parse_udids(r.stdout)
            except Exception:
                pass
            if not udid or udid not in usb_udids:
                cmd.append("-n")
        cmd.extend(args)
        return cmd

    @staticmethod
    def parse_pymobiledevice3_usbmux(raw_json):
        udids = []
        try:
            items = json.loads(raw_json)
            if isinstance(items, list):
                for d in items:
                    u = str(d.get("UniqueDeviceID") or d.get("Identifier") or "").strip()
                    if u and u not in udids:
                        udids.append(u)
        except Exception:
            pass
        return udids

    @staticmethod
    def parse_udids(idevice_id_output):
        seen = []
        for line in idevice_id_output.splitlines():
            clean = line.strip().split()[0] if line.strip() else ""
            if clean and clean not in seen:
                seen.append(clean)
        return seen

    @staticmethod
    def decode_aae_preview(aae_path):
        import base64, plistlib, zlib
        try:
            with open(aae_path, "rb") as pf:
                pdata = plistlib.load(pf)
        except Exception as exc:
            return f"Invalid or unreadable .AAE sidecar ({exc})."
        if not isinstance(pdata, dict):
            return json.dumps(pdata, indent=2, default=str)[:1400]
        lines = ["Apple Photos Non-Destructive Edit Sidecar (.AAE):"]
        for k, label in (
            ("adjustmentFormatIdentifier", "Format ID"),
            ("adjustmentFormatVersion", "Format Version"),
            ("adjustmentBaseVersion", "Base Version"),
            ("adjustmentTimestamp", "Edit Timestamp"),
            ("adjustmentEditorBundleID", "Editor App"),
            ("adjustmentRenderTypes", "Render Types"),
        ):
            if k in pdata and pdata[k] is not None:
                lines.append(f"• {label}: {pdata[k]}")
        adj_raw = pdata.get("adjustmentData")
        if isinstance(adj_raw, (bytes, bytearray)) and adj_raw:
            decoded_payload = None
            for wbits in (-15, 15, 31):
                try:
                    decoded_payload = zlib.decompress(adj_raw, wbits).decode("utf-8", errors="replace")
                    break
                except Exception:
                    pass
            if decoded_payload is None:
                try:
                    b64 = base64.b64decode(adj_raw)
                    for wbits in (-15, 15, 31):
                        try:
                            decoded_payload = zlib.decompress(b64, wbits).decode("utf-8", errors="replace")
                            break
                        except Exception:
                            pass
                except Exception:
                    pass
            if decoded_payload:
                try:
                    jobj = json.loads(decoded_payload)
                    lines.append("\nDecoded Edit Stack:")
                    lines.append(json.dumps(jobj, indent=2, default=str))
                except Exception:
                    lines.append("\nDecoded Edit Payload:\n" + decoded_payload)
            else:
                lines.append(f"• Adjustment Data: {len(adj_raw):,} bytes (binary/compressed)")
        extra = {k: v for k, v in pdata.items() if k not in (
            "adjustmentFormatIdentifier", "adjustmentFormatVersion", "adjustmentBaseVersion",
            "adjustmentTimestamp", "adjustmentEditorBundleID", "adjustmentRenderTypes", "adjustmentData"
        )}
        if extra:
            lines.append("\nAdditional Plist Keys:")
            lines.append(json.dumps(extra, indent=2, default=str))
        return "\n".join(lines)

    @staticmethod
    def parse_device_info(raw_text):
        txt = (raw_text or "").strip()
        if txt.startswith("{"):
            try:
                data = json.loads(txt)
                if isinstance(data, dict):
                    flat = {}
                    def _walk(d):
                        for k, v in d.items():
                            if isinstance(v, dict):
                                _walk(v)
                            else:
                                flat[str(k)] = str(v)
                    _walk(data)
                    return flat
            except Exception:
                pass
        info = {}
        for line in txt.splitlines():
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
    def parse_pymobiledevice3_apps(raw_json, include_system=False):
        apps = []
        try:
            data = json.loads(raw_json)
            if isinstance(data, dict):
                for bid, meta in data.items():
                    atype = str((meta or {}).get("ApplicationType", ""))
                    if not include_system and atype.lower() == "system":
                        continue
                    name = (meta or {}).get("CFBundleDisplayName") or (meta or {}).get("CFBundleName") or bid
                    apps.append((bid, f"{bid} ({name})"))
        except Exception:
            pass
        apps.sort(key=lambda x: x[1].lower())
        return apps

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
    def parse_provisioning_profiles(raw_text):
        profiles = []
        for line in raw_text.splitlines():
            line = line.strip()
            if not line or line.lower().startswith("device has"):
                continue
            if " - " in line:
                uuid_part, name_part = line.split(" - ", 1)
                profiles.append((uuid_part.strip(), name_part.strip()))
            elif len(line) >= 32 and "-" in line:
                profiles.append((line.split()[0], line))
        return profiles

    @staticmethod
    def summarize_crash_log(raw_text, filename=""):
        lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
        if not lines:
            return f"File: {filename}\n(Empty crash report)"
        if lines[0].startswith("{"):
            try:
                hdr = json.loads(lines[0])
                proc = hdr.get("app_name") or hdr.get("procName") or "Unknown"
                bug = hdr.get("bug_type", "?")
                os_v = hdr.get("os_version", "?")
                ts = hdr.get("timestamp", "?")
                return f"File: {filename}\nProcess: {proc} | Bug Type: {bug}\niOS: {os_v} | Time: {ts}\n" + "-" * 48 + "\n" + "\n".join(lines[1:25])
            except Exception:
                pass
        hits = [ln for ln in lines if any(ln.startswith(k) for k in ("Process:", "Identifier:", "Exception Type:", "Exception Codes:", "Termination Reason:", "Triggered by Thread:"))]
        summary = "\n".join(hits) if hits else "\n".join(lines[:15])
        return f"File: {filename}\n" + summary + "\n" + "-" * 48 + "\n" + "\n".join(lines[:35])

    @staticmethod
    def parse_battery_health(raw_text):
        info = IOSCore.parse_device_info(raw_text)
        cycles = info.get("CycleCount", info.get("BatteryCycleCount", "Unknown"))
        design = info.get("DesignCapacity", "")
        nominal = info.get("NominalChargeCapacity", info.get("AppleRawMaxCapacity", ""))
        health_pct = "Unknown"
        if design.isdigit() and nominal.isdigit() and int(design) > 0:
            health_pct = f"{(int(nominal) / int(design)) * 100:.1f}%"
        return (
            f"Battery Health:    {health_pct}\n"
            f"Cycle Count:       {cycles}\n"
            f"Design Capacity:   {design or '?'} mAh\n"
            f"Max Charge Cap:    {nominal or '?'} mAh\n"
            f"Current Charge:    {info.get('CurrentCapacity', info.get('BatteryCurrentCapacity', '?'))}%"
        )

    @staticmethod
    def is_device_locked(raw_error_text):
        low = (raw_error_text or "").lower()
        return any(k in low for k in ("passwordprotected", "device is locked", "passcode", "pair record"))

    @staticmethod
    def parse_activation_mdm(raw_info_text):
        info = IOSCore.parse_device_info(raw_info_text)
        return (
            f"Activation State:  {info.get('ActivationState', 'Unknown')}\n"
            f"Supervised (MDM):  {info.get('IsSupervised', 'false')}\n"
            f"Cloud Config:      {info.get('HasCloudConfiguration', 'false')}\n"
            f"Brick State:       {info.get('BrickState', 'false')}\n"
            f"Time Zone:         {info.get('TimeZone', 'Unknown')}"
        )

    @staticmethod
    def is_tunneld_running(host="127.0.0.1", port=49151, timeout=0.4):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            return False

    @staticmethod
    def parse_sysmon_processes(raw_text):
        procs = []
        try:
            data = json.loads(raw_text)
            if isinstance(data, list):
                for item in data:
                    pid = str(item.get("pid", item.get("PID", "")))
                    name = str(item.get("name", item.get("comm", "unknown")))
                    cpu = f"{float(item.get('cpuUsage', 0.0)):.1f}%"
                    mem_b = float(item.get("physFootprint", item.get("memResidentSize", 0)) or 0)
                    ram = f"{mem_b / (1024 * 1024):.1f} MB"
                    if pid:
                        procs.append((pid, name, cpu, ram))
                return procs
        except Exception:
            pass
        for line in raw_text.splitlines():
            m = re.match(r"^\s*(\d+)\s+(.+)$", line.strip())
            if m:
                procs.append((m.group(1), m.group(2).strip(), "--", "--"))
        return procs

    @staticmethod
    def map_tool_to_wifi_pymobiledevice3(base_cmd, tool, args, ip):
        _pbase = list(base_cmd)
        if tool == "ideviceinfo":
            if "-q" in args:
                dom = args[args.index("-q") + 1] if args.index("-q") + 1 < len(args) else ""
                return _pbase + ["lockdown", "get", dom, "--mobdev2-host", ip] if dom else _pbase + ["lockdown", "info", "--mobdev2-host", ip]
            if "-k" in args:
                key = args[args.index("-k") + 1] if args.index("-k") + 1 < len(args) else ""
                return _pbase + ["lockdown", "get", "--key", key, "--mobdev2-host", ip] if key else _pbase + ["lockdown", "info", "--mobdev2-host", ip]
            return _pbase + ["lockdown", "info", "--mobdev2-host", ip]
        if tool == "ideviceinstaller":
            if args and args[0] == "list":
                return _pbase + ["apps", "list", "--mobdev2-host", ip]
            if len(args) >= 2 and args[0] == "install":
                return _pbase + ["apps", "install", "--mobdev2-host", ip, args[1]]
            if len(args) >= 2 and args[0] == "uninstall":
                return _pbase + ["apps", "uninstall", "--mobdev2-host", ip, args[1]]
        if tool == "idevicediagnostics" and args:
            if args[0] == "diagnostics":
                return _pbase + ["diagnostics", "battery", "single", "--mobdev2-host", ip]
            return _pbase + ["diagnostics", args[0], "--mobdev2-host", ip]
        if tool == "idevicescreenshot" and args:
            return _pbase + ["developer", "dvt", "screenshot", "--mobdev2-host", ip, args[-1]]
        if tool == "idevicecrashreport" and args:
            return _pbase + ["crash", "pull", "--mobdev2-host", ip, args[-1]]
        if tool == "idevicebackup2" and args:
            return _pbase + ["backup2"] + list(args) + ["--mobdev2-host", ip]
        if tool == "idevicename" and args:
            return _pbase + ["lockdown", "set-value", "DeviceName", args[0], "--mobdev2-host", ip]
        if tool == "ideviceprovision" and args:
            return _pbase + ["provision", "list", "--mobdev2-host", ip]
        return None

    @staticmethod
    def map_tool_to_pymobiledevice3(tool, args, udid=None):
        import sys
        if getattr(sys, "frozen", False):
            base = [sys.executable, "-m", "pymobiledevice3"]
        elif os.name == "nt":
            win_pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "Scripts", "pymobiledevice3.exe")
            base = [win_pym] if os.path.exists(win_pym) else [sys.executable, "-m", "pymobiledevice3"]
        else:
            nix_pym = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "pymobiledevice3")
            base = [nix_pym] if os.path.exists(nix_pym) else ([shutil.which("pymobiledevice3")] if shutil.which("pymobiledevice3") else [sys.executable, "-m", "pymobiledevice3"])

        u_flag = ["--udid", udid] if (udid and udid != "No iOS devices found") else []
        if tool == "idevicepair":
            sub = args[0] if args else "pair"
            if sub == "wifi" and len(args) >= 2:
                return base + ["lockdown", "wifi-connections", args[1]] + u_flag
            return base + ["lockdown", sub] + u_flag
        if tool == "ideviceinfo":
            if "-q" in args:
                dom = args[args.index("-q") + 1] if args.index("-q") + 1 < len(args) else ""
                return base + ["lockdown", "get", dom] + u_flag if dom else base + ["lockdown", "info"] + u_flag
            if "-k" in args:
                key = args[args.index("-k") + 1] if args.index("-k") + 1 < len(args) else ""
                return base + ["lockdown", "get", "--key", key] + u_flag if key else base + ["lockdown", "info"] + u_flag
            return base + ["lockdown", "info"] + u_flag
        if tool == "ideviceinstaller":
            if args and args[0] == "list":
                return base + ["apps", "list"] + u_flag
            if len(args) >= 2 and args[0] == "install":
                return base + ["apps", "install"] + u_flag + [args[1]]
            if len(args) >= 2 and args[0] == "uninstall":
                return base + ["apps", "uninstall"] + u_flag + [args[1]]
        if tool == "idevicediagnostics" and args:
            if args[0] == "diagnostics":
                return base + ["diagnostics", "battery", "single"] + u_flag
            return base + ["diagnostics", args[0]] + u_flag
        if tool == "idevicescreenshot" and args:
            return base + ["developer", "dvt", "screenshot"] + u_flag + [args[-1]]
        if tool == "idevicecrashreport" and args:
            return base + ["crash", "pull"] + u_flag + [args[-1]]
        if tool == "idevicebackup2" and args:
            return base + ["backup2"] + args + u_flag
        if tool == "idevicename" and args:
            return base + ["lockdown", "set-value", "DeviceName", args[0]] + u_flag
        if tool == "ideviceprovision" and args:
            return base + ["provision", "list"] + u_flag
        return None

    _INPROC_LOCK = None

    @staticmethod
    def run_pymobiledevice3_inproc(pym_args):
        import io, sys, contextlib, threading, asyncio, inspect
        if IOSCore._INPROC_LOCK is None:
            IOSCore._INPROC_LOCK = threading.Lock()
        with IOSCore._INPROC_LOCK:
            args = list(pym_args)
            # Fast-path direct AfcService for `afc ls/pull/push/rm` without typer/rich CLI recursion
            if len(args) >= 2 and args[0] == "afc" and args[1] in ("ls", "pull", "push", "rm"):
                try:
                    from pymobiledevice3.lockdown import create_using_usbmux, create_using_tcp
                    from pymobiledevice3.services.afc import AfcService
                    sub = args[1]
                    udid = None
                    wifi_ip = None
                    pos = []
                    i = 2
                    while i < len(args):
                        a = args[i]
                        if a in ("--udid", "-u") and i + 1 < len(args):
                            udid = args[i + 1]; i += 2; continue
                        if a == "--mobdev2-host" and i + 1 < len(args):
                            wifi_ip = args[i + 1]; i += 2; continue
                        if a in ("-r", "--recursive", "--no-color"):
                            i += 1; continue
                        pos.append(a); i += 1
                    rec = ("-r" in args or "--recursive" in args)
                    async def _afc_direct():
                        if wifi_ip:
                            from pymobiledevice3.lockdown import create_using_mobdev2
                            ld = create_using_mobdev2(wifi_ip)
                        else:
                            ld = create_using_usbmux(serial=udid or None)
                        if inspect.isawaitable(ld):
                            ld = await ld
                        afc = await AfcService.create(lockdown=ld) if hasattr(AfcService, "create") else AfcService(ld)
                        async def _run_s(s):
                            if sub == "ls":
                                target_p = pos[0] if pos else "/"
                                if rec and hasattr(s, "walk"):
                                    out_lines = []
                                    wres = s.walk(target_p)
                                    if inspect.isasyncgen(wres):
                                        async for root_d, dirs, files in wres:
                                            for fn in list(dirs) + list(files):
                                                out_lines.append((root_d.rstrip("/") + "/" + fn).replace("//", "/"))
                                    else:
                                        for root_d, dirs, files in wres:
                                            for fn in list(dirs) + list(files):
                                                out_lines.append((root_d.rstrip("/") + "/" + fn).replace("//", "/"))
                                    return chr(10).join(out_lines)
                                items = s.listdir(target_p)
                                if inspect.isawaitable(items):
                                    items = await items
                                return chr(10).join(str(x) for x in items if str(x) not in (".", ".."))
                            if sub == "pull" and len(pos) >= 2:
                                r_src, l_dst = pos[0], pos[1]
                                if os.path.isdir(l_dst):
                                    l_dst = os.path.join(l_dst, os.path.basename(r_src.rstrip("/")))
                                res_p = s.pull(r_src, l_dst)
                                if inspect.isawaitable(res_p):
                                    await res_p
                                return f"Pulled {r_src}"
                            if sub == "push" and len(pos) >= 2:
                                res_u = s.push(pos[0], pos[1])
                                if inspect.isawaitable(res_u):
                                    await res_u
                                return f"Pushed {pos[1]}"
                            if sub == "rm" and pos:
                                res_d = s.rm(pos[0])
                                if inspect.isawaitable(res_d):
                                    await res_d
                                return f"Removed {pos[0]}"
                            return ""
                        if hasattr(afc, "__aenter__"):
                            async with afc as s:
                                return await _run_s(s)
                        return await _run_s(afc)
                    return 0, asyncio.run(_afc_direct())
                except Exception as afc_exc:
                    return 1, str(afc_exc)

            os.environ["NO_COLOR"] = "1"
            os.environ["TERM"] = "dumb"
            buf_out, buf_err = io.StringIO(), io.StringIO()
            old_argv = list(sys.argv)
            rc = 0
            try:
                asyncio.set_event_loop(None)
                sys.argv = ["pymobiledevice3"] + args
                from pymobiledevice3.__main__ import main as _pym_main
                with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
                    try:
                        _pym_main()
                    except SystemExit as se:
                        rc = int(se.code) if isinstance(se.code, int) else (0 if se.code is None else 1)
            except Exception as exc:
                rc = 1
                buf_err.write(str(exc))
            finally:
                sys.argv = old_argv
            out_s = buf_out.getvalue().strip()
            err_s = buf_err.getvalue().strip()
            return rc, (out_s or err_s)

    @staticmethod
    def run_sync(tool, args, udid=None, use_network=True, timeout=10):
        if shutil.which(tool) is None:
            pym_cmd = IOSCore.map_tool_to_pymobiledevice3(tool, args, udid=udid)
            if pym_cmd and use_network and "--mobdev2-host" not in pym_cmd and "-n" not in pym_cmd:
                pym_cmd = pym_cmd + ["--network"]
            if pym_cmd:
                import sys
                if getattr(sys, "frozen", False) and "-m" in pym_cmd and "pymobiledevice3" in pym_cmd:
                    idx = pym_cmd.index("pymobiledevice3") + 1
                    return IOSCore.run_pymobiledevice3_inproc(pym_cmd[idx:])
                res = subprocess.run(pym_cmd, capture_output=True, text=True, timeout=timeout)
                return res.returncode, (res.stdout.strip() or res.stderr.strip())
        cmd = IOSCore.build_cmd(tool, args, udid=udid, use_network=use_network)
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return res.returncode, (res.stdout.strip() or res.stderr.strip())
import shutil
import socket
from pathlib import Path

VENV_PYMOBILEDEVICE3 = str(Path(__file__).resolve().parent / ".venv" / "bin" / "pymobiledevice3")
TUNNELD_HOST = "127.0.0.1"
TUNNELD_PORT = 49151


class TunnelHelper:
    """Stateless helpers for RemoteXPC tunneld availability and launch commands."""

    @staticmethod
    def is_tunnel_listening(
        host: str = TUNNELD_HOST,
        port: int = TUNNELD_PORT,
        timeout: float = 0.5,
    ) -> bool:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            return False

    @staticmethod
    def resolve_pymobiledevice3_bin(
        venv_bin: str = VENV_PYMOBILEDEVICE3,
    ) -> str:
        if Path(venv_bin).is_file():
            return venv_bin
        found = shutil.which("pymobiledevice3")
        return found or venv_bin

    @classmethod
    def build_tunneld_command(
        cls,
        venv_bin: str = VENV_PYMOBILEDEVICE3,
        use_pkexec: bool = True,
    ) -> list[str]:
        bin_path = cls.resolve_pymobiledevice3_bin(venv_bin)
        cmd = [bin_path, "remote", "tunneld"]
        if use_pkexec:
            pkexec_bin = shutil.which("pkexec") or "pkexec"
            return [pkexec_bin, *cmd]
        return cmd

class WifiSyncHelper:
    """Stateless helpers for enabling wireless pairing/sync over USB."""

    @staticmethod
    def resolve_pymobiledevice3_bin(venv_bin: str = VENV_PYMOBILEDEVICE3) -> str:
        from pathlib import Path
        import shutil
        if Path(venv_bin).is_file():
            return venv_bin
        return shutil.which("pymobiledevice3") or venv_bin

    @classmethod
    def build_wifi_toggle_command(
        cls,
        enabled: bool,
        udid: str | None = None,
        prefer_pymobiledevice3: bool = True,
        venv_bin: str = VENV_PYMOBILEDEVICE3,
    ) -> list[str]:
        import shutil
        state_flag = "on" if enabled else "off"
        if prefer_pymobiledevice3:
            bin_path = cls.resolve_pymobiledevice3_bin(venv_bin)
            cmd = [bin_path, "lockdown", "wifi-connections", state_flag]
            if udid:
                cmd.extend(["--udid", udid])
            return cmd
        idevicepair_bin = shutil.which("idevicepair") or "idevicepair"
        cmd = [idevicepair_bin]
        if udid:
            cmd.extend(["-u", udid])
        cmd.extend(["wifi", state_flag])
        return cmd

    @staticmethod
    def parse_wifi_toggle_output(returncode: int, stdout: str, stderr: str) -> tuple[bool, str]:
        combined = "\n".join(part.strip() for part in (stdout, stderr) if part and part.strip())
        if returncode == 0:
            return True, combined or "Wireless pairing updated."
        return False, combined or f"Command failed with exit code {returncode}"

class DeviceNameInfoHelper:
    """Stateless helpers for renaming iOS devices and inspecting activation/MDM supervision."""

    @staticmethod
    def build_rename_command(new_name: str, udid: str | None = None) -> list[str]:
        import shutil
        idevicename_bin = shutil.which("idevicename") or "idevicename"
        cmd = [idevicename_bin]
        if udid:
            cmd.extend(["-u", udid])
        cmd.append(new_name)
        return cmd

    @staticmethod
    def build_info_command(udid: str | None = None) -> list[str]:
        import shutil
        ideviceinfo_bin = shutil.which("ideviceinfo") or "ideviceinfo"
        cmd = [ideviceinfo_bin]
        if udid:
            cmd.extend(["-u", udid])
        return cmd

    @staticmethod
    def parse_device_status(raw_info: str) -> dict[str, str]:
        kv: dict[str, str] = {}
        for line in raw_info.splitlines():
            if ":" in line:
                key, val = line.split(":", 1)
                kv[key.strip()] = val.strip()
        return {
            "device_name": kv.get("DeviceName", ""),
            "activation_state": kv.get("ActivationState", "Unknown"),
            "is_supervised": kv.get("IsSupervised", "false"),
        }

class IfuseBrowserHelper:
    """Stateless helpers for mounting iOS media or app Documents sandboxes via ifuse."""

    @staticmethod
    def build_mount_command(
        mountpoint: str,
        udid: str | None = None,
        bundle_id: str | None = None,
    ) -> list[str]:
        import shutil
        ifuse_bin = shutil.which("ifuse") or "ifuse"
        cmd = [ifuse_bin]
        if udid:
            cmd.extend(["-u", udid])
        if bundle_id:
            cmd.extend(["--documents", bundle_id])
        cmd.append(mountpoint)
        return cmd

    @staticmethod
    def build_unmount_command(mountpoint: str) -> list[str]:
        import shutil
        if shutil.which("fusermount"):
            return ["fusermount", "-u", mountpoint]
        umount_bin = shutil.which("umount") or "umount"
        return [umount_bin, mountpoint]

    @staticmethod
    def build_open_folder_command(mountpoint: str) -> list[str]:
        import shutil
        opener = shutil.which("xdg-open") or "xdg-open"
        return [opener, mountpoint]

class IpaSideloadHelper:
    """Stateless helpers for validating .ipa paths and building ideviceinstaller commands."""

    @staticmethod
    def is_valid_ipa_path(path: str) -> bool:
        from pathlib import Path
        p = Path(path.strip().strip("{}"))
        return p.suffix.lower() == ".ipa" and p.is_file()

    @staticmethod
    def build_install_command(ipa_path: str, udid: str | None = None) -> list[str]:
        import shutil
        cleaned = ipa_path.strip().strip("{}")
        installer_bin = shutil.which("ideviceinstaller") or "ideviceinstaller"
        cmd = [installer_bin]
        if udid:
            cmd.extend(["-u", udid])
        cmd.extend(["install", cleaned])
        return cmd

class BackupManagerHelper:
    """Stateless helpers for iOS device backups via idevicebackup2."""

    @staticmethod
    def build_backup_command(
        backup_dir: str,
        udid: str | None = None,
        full_backup: bool = False,
    ) -> list[str]:
        import shutil
        bin_path = shutil.which("idevicebackup2") or "idevicebackup2"
        cmd = [bin_path]
        if udid:
            cmd.extend(["-u", udid])
        cmd.append("backup")
        if full_backup:
            cmd.append("--full")
        cmd.append(backup_dir)
        return cmd

    @staticmethod
    def build_info_command(backup_dir: str, udid: str | None = None) -> list[str]:
        import shutil
        bin_path = shutil.which("idevicebackup2") or "idevicebackup2"
        cmd = [bin_path]
        if udid:
            cmd.extend(["-u", udid])
        cmd.extend(["info", backup_dir])
        return cmd

class SyslogDiagnosticsHelper:
    """Stateless helpers for streaming and filtering iOS device syslogs via idevicesyslog."""

    @staticmethod
    def build_syslog_command(
        udid: str | None = None,
        process_filter: str | None = None,
    ) -> list[str]:
        import shutil
        bin_path = shutil.which("idevicesyslog") or "idevicesyslog"
        cmd = [bin_path]
        if udid:
            cmd.extend(["-u", udid])
        if process_filter and process_filter.strip():
            cmd.extend(["-p", process_filter.strip()])
        return cmd

    @staticmethod
    def matches_filter(line: str, keyword: str | None = None) -> bool:
        if not keyword or not keyword.strip():
            return True
        return keyword.strip().lower() in line.lower()

class BackupRestoreHelper:
    """Stateless helpers for restoring iOS backups via idevicebackup2 restore."""

    @staticmethod
    def build_restore_command(
        backup_dir: str,
        udid: str | None = None,
        reboot: bool = True,
        system_domains: bool = False,
    ) -> list[str]:
        import shutil
        bin_path = shutil.which("idevicebackup2") or "idevicebackup2"
        cmd = [bin_path]
        if udid:
            cmd.extend(["-u", udid])
        cmd.append("restore")
        if reboot:
            cmd.append("--reboot")
        if system_domains:
            cmd.append("--system")
        cmd.append(backup_dir)
        return cmd

class UserManualHelper:
    """Stateless helper for loading in-app user manual text from USER_MANUAL.md."""

    @staticmethod
    def load_manual_text(manual_path: str | None = None) -> str:
        if not manual_path:
            manual_path = str(Path(__file__).resolve().parent / "USER_MANUAL.md")
        from pathlib import Path
        p = Path(manual_path)
        if not p.exists():
            return f"User manual not found at: {manual_path}"
        return p.read_text(encoding="utf-8", errors="replace")

class ManualViewerHelper:
    """Stateless helpers for filtering and reloading manual text."""

    @staticmethod
    def filter_manual_text(text: str, query: str | None = None) -> str:
        if not query or not query.strip():
            return text
        needle = query.strip().lower()
        lines = text.splitlines()
        matched = [line for line in lines if needle in line.lower()]
        return "\n".join(matched) if matched else f"No matching lines for: {query.strip()}"

class DeviceToolsHelper:
    """Stateless helpers for iOS app list/uninstall, screenshot capture, and reboot commands."""

    @staticmethod
    def build_app_list_cmd(udid: str | None = None, user_only: bool = True) -> list[str]:
        import shutil
        exe = shutil.which("ideviceinstaller")
        if not exe:
            raise FileNotFoundError("ideviceinstaller not found in PATH")
        cmd = [exe]
        if udid and udid.strip():
            cmd.extend(["-u", udid.strip()])
        cmd.extend(["-l", "-o", "list_user" if user_only else "list_all"])
        return cmd

    @staticmethod
    def build_app_uninstall_cmd(bundle_id: str, udid: str | None = None) -> list[str]:
        import shutil
        if not bundle_id or not bundle_id.strip():
            raise ValueError("Bundle ID is required")
        exe = shutil.which("ideviceinstaller")
        if not exe:
            raise FileNotFoundError("ideviceinstaller not found in PATH")
        cmd = [exe]
        if udid and udid.strip():
            cmd.extend(["-u", udid.strip()])
        cmd.extend(["-U", bundle_id.strip()])
        return cmd

    @staticmethod
    def build_screenshot_cmd(output_path: str, udid: str | None = None) -> list[str]:
        import shutil
        if not output_path or not output_path.strip():
            raise ValueError("Screenshot output path is required")
        exe = shutil.which("idevicescreenshot")
        if not exe:
            raise FileNotFoundError("idevicescreenshot not found in PATH")
        cmd = [exe]
        if udid and udid.strip():
            cmd.extend(["-u", udid.strip()])
        cmd.append(output_path.strip())
        return cmd

    @staticmethod
    def build_reboot_cmd(udid: str | None = None) -> list[str]:
        import shutil
        exe = shutil.which("idevicediagnostics")
        if not exe:
            raise FileNotFoundError("idevicediagnostics not found in PATH")
        cmd = [exe]
        if udid and udid.strip():
            cmd.extend(["-u", udid.strip()])
        cmd.append("restart")
        return cmd



class DeviceTargetRouter:
    """Authoritative device-selection and USB vs. Wi-Fi command router."""

    USB_ONLY_TOOLS = frozenset({"idevicepair", "ifuse", "iproxy"})

    @staticmethod
    def parse_target(selected_udid: str, use_wifi: bool = False) -> tuple[str, str]:
        raw = (selected_udid or "").strip()
        if not raw or raw == "No iOS devices found":
            return ("none", "")
        if IOSCore.is_wifi_ip_target(raw):
            return ("wifi_ip", raw.split()[0])
        return ("wifi_usbmux" if use_wifi else "usb", raw)

    @classmethod
    def route_tool(cls, tool: str, args: list[str], selected_udid: str = "", use_wifi: bool = False) -> tuple[list[str] | None, str | None]:
        mode, target = cls.parse_target(selected_udid, use_wifi=use_wifi)
        if mode == "wifi_ip":
            if tool in cls.USB_ONLY_TOOLS:
                return None, f"{tool} requires a USB cable connection."
            pym_cmd = IOSCore.map_tool_to_wifi_pymobiledevice3(IOSCore.resolve_pymobiledevice3_cmd(), tool, args, target)
            if pym_cmd is None:
                return None, f"{tool} is not supported over direct Wi-Fi IP ({target})."
            return pym_cmd, None
        u_flag = ["-u", target] if target else []
        n_flag = ["-n"] if mode == "wifi_usbmux" else []
        if tool == "pymobiledevice3":
            pym = IOSCore.resolve_pymobiledevice3_cmd()
            tail = (["--udid", target] if target else []) + (["--network"] if mode == "wifi_usbmux" else [])
            return pym + list(args) + tail, None
        if shutil.which(tool):
            return [tool] + u_flag + n_flag + list(args), None
        pym_fallback = IOSCore.map_tool_to_pymobiledevice3(tool, args, udid=target or None)
        if pym_fallback:
            if mode == "wifi_usbmux" and "--network" not in pym_fallback:
                pym_fallback = pym_fallback + ["--network"]
            return pym_fallback, None
        return None, f"Tool '{tool}' not found and has no pymobiledevice3 mapping."


class IOSCommandRunner:
    """Centralized subprocess and in-process pymobiledevice3 execution service."""

    def __init__(self, run_fn=None, popen_fn=None):
        self._run_fn = run_fn or subprocess.run
        self._popen_fn = popen_fn or subprocess.Popen

    def run(self, cmd: list[str], timeout: int = 12) -> tuple[int, str]:
        if not cmd:
            return 1, "Empty command."
        kw = {"capture_output": True, "text": True, "timeout": timeout}
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        try:
            res = self._run_fn(cmd, **kw)
            out = (getattr(res, "stdout", "") or "").strip()
            err = (getattr(res, "stderr", "") or "").strip()
            return getattr(res, "returncode", 1), (out or err)
        except subprocess.TimeoutExpired:
            return 124, f"Command timed out after {timeout}s."
        except FileNotFoundError:
            return 127, f"Executable not found: {cmd[0]}"
        except Exception as exc:
            return 1, str(exc)

    def popen(self, cmd: list[str], **kwargs):
        if os.name == "nt":
            kwargs.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
        return self._popen_fn(cmd, **kwargs)
