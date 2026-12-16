# iosCtrl — Cross-Platform iOS Device Controller & Media Browser

Desktop GUI for managing iPhones and iPads on **Linux** and **Windows** using `pymobiledevice3` and `libimobiledevice`, featuring instant **English & Full RTL Arabic (`EN / العربية`)** switching.

## Downloads (`v1.3.0`)
- **Windows Portable EXE:** [`ios-remote.exe`](https://github.com) *(Install **Apple Devices** from the Microsoft Store or **iTunes for Windows** so `Apple Mobile Device Service` / `usbmuxd` is active.)*
- **Linux Portable Binary:** [`ios-remote`](https://github.com)

## Key Features
- **5-Tab Organized Workspace:** `Device & Media`, `Apps & Sideload`, `CLI & Diagnostics`, `iOS Syslog`, and `Manual` (`Ctrl+R` Refresh, `Ctrl+M` Media Browser, `Ctrl+P` Screen, `Ctrl+L` Syslog).
- **Bilingual English & Full RTL Arabic UI (`EN / العربية`):** Right-to-Left layout mirroring, connected Arabic letter shaping, translated dialogs/tooltips, and `USER_MANUAL_AR.md`.
- **Universal Media & File Browser (`ios_media.py, ios_developer.py`):**
  - Scrollable full-content previews for `.AAE` (Apple Photos edit sidecar decoder), `.HEIC`, `.DNG`, `.MOV`, `.MP4`, `.PLIST`, `.SQLite`, `.PDF`, and `.ZIP`/`.IPA`.
  - Scoped **Find Here** search (searches the active folder and its subfolders) with **Stop** cancellation, **All Apps** container search, 4-column **Gallery**, **Backup PDFs / Domain Explorer**, and batch Download/Upload/Delete.
- **USB & Wi-Fi Discovery:** Automatic USB (`usbmux`) + Bonjour/mDNS Wi-Fi discovery plus editable Wi-Fi IP entry (`192.168.x.x`).

## Architecture & Build Commands
- `iphone_remote.py` — Main controller (`IOSPhoneController`) combining `MediaBrowserMixin` (`ios_media.py`), `UserManualMixin`, `ManualViewerSearchMixin`, and `DeviceToolsMixin` with helpers in `ios_core.py`, `ios_ui.py`, `ios_specs.py`, and `ios_syslog.py`.
```bash
make run       # Launch from .venv
make fast      # Run tests & build fast incremental --onedir binary (dist/ios-remote-fast/)
make coverage  # Run the full automated unit test suite & coverage report
make all       # Run tests, build dist/ios-remote, and install desktop entry
```
