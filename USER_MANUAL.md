# iosCtrl User Manual

`iosCtrl` is a desktop management utility for connected iOS devices on Linux, built with Python, `tkinter`, and `libimobiledevice`.

## 1. Prerequisites & Setup

### System Packages (Kali / Debian-based Linux)
Install the required `libimobiledevice` utilities, FUSE mount support, and `tkinter`:

    sudo apt update && sudo apt install -y usbmuxd libimobiledevice-utils ideviceinstaller ifuse python3-tk xclip

### Python Environment
Run the application and test suite using the project virtual environment:

    cd /home/abbas/pyProjects/iosCtrl
    source .venv/bin/activate
    python iphone_remote.py

### USB Connection & Trust Prompt
1. Connect the iOS device via a reliable data USB cable.
2. Unlock the iOS device and tap **Trust This Computer** when prompted.
3. Confirm `usbmuxd` is active (`systemctl status usbmuxd` or `idevice_id -l`).

## 2. GUI Workflows

### Device Pairing & Selection
- Select the target connected device UDID in the controller interface.
- Pair/trust the device if prompted so `lockdownd` services can communicate over USB.

### Filesystem Mounting & Sideloading
- **Mount / Unmount**: Mounts or unmounts accessible iOS device directories using `ifuse` for file transfer and inspection.
- **IPA Sideloading**: Installs `.ipa` application packages onto the connected device via `ideviceinstaller` (with automatic fallback to `pymobiledevice3 apps list`).

### Live Syslog Streaming
- Streams real-time iOS system logs into the log panel so you can observe app behavior, crashes, and system messages while testing.

### App Management, Screenshot & Reboot
- **List Apps**: Queries installed user apps via `ideviceinstaller -l -o list_user` and prints output to the log view.
- **Uninstall App**: Enter a target app bundle ID (for example `com.example.app`) and click **Uninstall App** to remove it via `ideviceinstaller -U <bundle_id>`.
- **Screenshot**: Captures a PNG screenshot from the connected iOS device via `idevicescreenshot` and saves it to `/tmp/ios_screenshot.png`.
- **Reboot Device**: Restarts the connected iOS device via `idevicediagnostics restart`.

### In-App Manual Viewer
- **Open Manual**: Opens `USER_MANUAL.md` inside a dedicated viewer window from the GUI.
- **Search / Filter**: Filter manual lines in the viewer by keyword to jump to relevant sections quickly.
- **Reload Manual**: Reloads `USER_MANUAL.md` from disk if you edit the file while the app is open.

## 3. Troubleshooting

- **No device detected (`idevice_id -l` is empty)**: Reconnect the USB cable, try a different port/cable, unlock the iOS screen, and re-accept the **Trust** prompt.
- **`usbmuxd` connection refused or stalled**: Restart the daemon (`sudo systemctl restart usbmuxd`) and verify USB permissions.
- **Binary not found (`FileNotFoundError` in logs)**: Ensure `ideviceinstaller`, `idevicescreenshot`, `idevicediagnostics`, or `ifuse` is installed and present in `PATH`.
- **Sideload or uninstall fails**: Confirm the device is unlocked, developer/provisioning settings allow installation, and the bundle ID or `.ipa` path is valid.
- **Screenshot fails**: Unlock the iOS device and ensure `idevicescreenshot` has an active pairing record for the selected UDID.

## 6. Screen Recording, Push Simulator & MDM Audit
- **[Record] / [Stop Rec]:** Records the iPhone screen directly to `./iphone_rec_<timestamp>.mp4` via `pymobiledevice3 developer dvt screen-recording`.
- **[App Icon] (SpringBoard Icon Extractor):** Extracts the high-resolution PNG icon (`pymobiledevice3 springboard icon`) for the selected bundle ID into `./<bundle_id>_icon.png`.
- **[Send Push]:** Sends a simulated APNs push notification payload (`simulate-push`) to the selected bundle ID for testing notification behavior.
- **[MDM / Activation]:** Audits ActivationState, `IsSupervised`, `HasCloudConfiguration`, and `BrickState` directly in the diagnostics output console.

## 7. Battery Health, Sleep Screen & Network Link Conditioner
- **[Sleep]:** Immediately locks and puts the iPhone screen to sleep over USB/Wi-Fi (`idevicediagnostics sleep`).
- **[Battery Health]:** Queries battery cycle count, design capacity vs. nominal full-charge capacity (mAh), and calculated battery health percentage (`pymobiledevice3 diagnostics battery single`).
- **[Access / UI] (Accessibility & Appearance Overrides):** Remotely toggles iOS Dark/Light Appearance, Bold Text, Reduce Motion, and Increase Contrast (`pymobiledevice3 developer dvt accessibility`).
- **[Net Cond] (Network Link Conditioner):** Simulates 3G, Edge, LTE, High Latency DNS, or 100% Packet Loss directly on the iPhone (`pymobiledevice3 developer dvt network-conditioner`) to test app resilience under weak connections.

## 8. Live Tunnel Badge, Encrypted Backup/Restore, Crash Viewer & Full Audit ZIP
- **Live `Tunnel: ON / OFF` Badge:** Automatically checks `127.0.0.1:49151` during telemetry polling so you can verify at a glance whether iOS 17+ RemoteXPC services are active.
- **[Backup] (Backup, Encryption & Restore Manager):** Run full backups (`idevicebackup2 backup --full`), enable/disable backup password encryption (`idevicebackup2 encryption on/off`, required to include Keychain & Health data), or restore an existing backup archive.
- **[Crash Logs] (In-App Crash Viewer):** Pulls `.ips` / `.crash` files into `./ios_crash_logs/` and opens an interactive split-pane viewer highlighting the crashed process, bug type, and exception details.
- **[Media Browser]:** Opens an interactive split-pane Universal iOS File & Media Browser (`pymobiledevice3 afc ls` / `afc pull`) starting at `/` with quick-jump buttons (`/`, `/DCIM`, `/Downloads`, `/Recordings`, `/Books`, `/PhotoData`), file-type tags (`[DIR]`, `[IMG]`, `[VID]`, `[AUD]`, `[DOC]`, `[FILE]`), live **photo thumbnail previews** (`Pillow` + `pillow-heif` for native Apple `.HEIC`/`.HEIF`, ProRAW `.DNG`, `.JPG`, and `.PNG` decoding), text snippet previews, live **File Info metadata** (`pymobiledevice3 afc stat` showing exact file size, kind, and created/modified timestamps), decoded `.plist` dictionaries, SQLite table/row counts, `.zip`/`.ipa` archive contents, `.pdf` first-page text, live `.MOV`/`.MP4` video frame thumbnails with resolution & duration metadata (`ffmpeg`/`ffprobe` or OpenCV), hex+ASCII dumps for binary files, **Open File** (`xdg-open`), a **Search All** recursive search bar (`pymobiledevice3 afc ls -r`) with instant file-type filtering (`Images`, `Videos`, `Audio`, `Documents`, `Databases`, `Archives`), a **Sort dropdown** (`Folders First`, `Name A-Z`, `Name Z-A`, `File Type`), a **Gallery** 4-column visual photo thumbnail contact sheet, a **Backup PDFs / Domain Explorer** (`Manifest.db` domain dropdown, **All Files** reset, keyword filter, and multi-file extraction for all backed-up domains and 'On My iPhone' files), an **All Apps** global container search across every installed user app's `HouseArrest` sandbox, **Multi-Select Batch Download** (`Shift+Click` / `Ctrl+Click` multiple files), **Upload** (`pymobiledevice3 afc push`), and **Delete** (`pymobiledevice3 afc rm`) over Wi-Fi (`--mobdev2-host`) or USB.
- **[Export Audit ZIP]:** Collects `device_info.txt`, `mdm_activation.txt`, `battery_health.txt`, `installed_apps.txt`, and `provisioning_profiles.txt` over both USB and Wi-Fi (`--mobdev2-host`) into a single timestamped `./ios_audit_<timestamp>.zip`.

> **Wi-Fi vs. USB Capabilities & Color Coding (iOS 17+):** When connected over Wi-Fi (`192.168.x.x`), all **USB-only buttons** (`Refresh Screen`, `Record`, `Launch`, `Kill`, `GPS Spoof`, `Mount Files`, `Processes`, `Capture PCAP`, `Web Inspect`, `Net Cond`, `Access / UI`, etc.) automatically highlight in **amber/gold** (`USBOnly.TButton`) so you can tell at a glance which tools require a USB cable. When connected over USB with **Tunnel: OFF**, iOS 17+ RemoteXPC Developer DVT buttons (`Refresh Screen`, `Record`, `Launch`, `Kill`, `GPS Spoof`, `Processes`, `Net Cond`, `Access / UI`, `Send Push`, `App Icon`) highlight in **coral/red** (`TunnelReq.TButton`) until you toggle **Tunnel: ON**. **Specs**, **Battery**, **Load Apps**, **Install/Uninstall .IPA**, **Backup/Restore**, **Crash Logs**, and **Export Audit ZIP** stay standard color and work completely cable-free. Over Wi-Fi (`192.168.x.x`), **Specs**, **Battery**, **Load Apps**, **Install/Uninstall .IPA**, **Backup/Restore**, and **Crash Logs** work completely cable-free. Apple restricts **iOS 17+ Developer DVT** tools (**Screen Preview/Record**, **Launch/Kill App**, **GPS Spoof**, **Processes**, **Net Cond**, **Access/UI**) to USB RemoteServiceDiscovery.

## 8. Windows Portable Executable (`ios-remote.exe`), Scrollable `.AAE` Preview & Scoped Search
- **Windows Setup:** Install **Apple Devices** (Microsoft Store) or **iTunes for Windows** so `Apple Mobile Device Service` (`usbmuxd`) runs in the background. Right-click `ios-remote.exe` -> **Run as administrator** when starting the iOS 17+ `Tunnel` (`wintun.dll`).
- **Full Scrollable `.AAE` Sidecar Preview:** Selecting any `.AAE` file in `/DCIM` opens a scrollable text preview decoding the Apple Photos adjustment format, editor bundle ID, timestamp, and full zlib-compressed edit stack (`CIPhotoEffect*`, crops, lighting) without truncation.
- **Scoped Folder Search (`Find Here` + `Stop`):** Searches inside the currently selected folder and its subfolders; click **Stop** at any time to cancel a running scan cleanly without freezing or crashing.

## Automated vs. Hardware-Dependent Verification
- **Automated (`make coverage`):** Validates core parsers, USB/Wi-Fi routing, thread-safe UI queuing, `.AAE`/media previewers, and RTL Arabic shaping across all 7 Python modules.
- **Hardware-Dependent Manual Checks:** Live USB/Wi-Fi pairing, RemoteXPC tunnel elevation, live screen capture, and physical AFC transfers require an attached iOS device.
