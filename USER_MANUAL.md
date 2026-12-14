# iOS iPhone Controller — User Manual

## 1. Prerequisites & Pairing
1. Connect your iPhone via USB, unlock the screen, and tap **Trust** on the iOS prompt (or click **Trust/Pair** in the top bar).
2. On **iOS 16+**, enable **Settings → Privacy & Security → Developer Mode** (required for live screenshots and launching/killing apps).
3. Keep **Wi-Fi (-n)** checked to discover and communicate with Wi-Fi-paired iPhones over your local network.

## 2. Top Bar & Live iPhone Screen
- **Refresh:** Scans USB and Wi-Fi devices via `idevice_id`.
- **Specs:** Displays device name, model, iOS version, UDID, serial number, CPU architecture, and free/total storage.
- **Theme:** Cycles between **Dark**, **Light**, and native **Default** themes (saved to `~/.ios_remote_cfg.json`).
- **Live iPhone Screen (Right Pane):** Click **Refresh Screen** for a snapshot, **Save PNG** to export `./iphone_screen_<timestamp>.png`, or toggle **Auto (1.5s)** for continuous updates. Drag the center divider to resize the split view.

## 3. Apps, Tunnels, Diagnostics & Syslog
- **Ports (iproxy):** Forward a local Kali TCP port (e.g., `2222`) to an iPhone TCP port (e.g., `22`) over USB.
- **Crash Logs:** Pulls iOS crash reports into `./ios_crash_logs/`.
- **Reboot / Shutdown:** Cleanly restarts or powers off the device via `idevicediagnostics`.
- **iOS App & .IPA Manager:** Click **Load** (`+Sys` includes system bundle IDs), type to filter, and **Launch**, **Kill**, **Install .IPA**, or **Uninstall**.
- **iOS Syslog:** Stream real-time device logs (`idevicesyslog`) with live keyword filtering.

## 4. GPS Location Spoofer & Full Backup
- **GPS Spoof:** Opens the GPS Location Spoofer (`pymobiledevice3 developer dvt simulate-location`). Enter Latitude and Longitude (defaults to Al Khobar `26.2172, 50.1971`) and click **Set Location**, or click **Reset Real GPS** to restore hardware location.
- **Backup:** Prompts for a local destination folder and runs a full unencrypted device backup (`idevicebackup2 backup --full <folder>`).
- **Manual Tab:** Displays this complete User Manual directly inside the application (including inside the standalone `./dist/ios-remote` binary).

## 5. iOS 17+ RemoteXPC Tunnel Note
- On **iOS 17 or newer**, if screenshots or app launch/kill report a service error, start the RemoteXPC tunnel daemon in a terminal once:
  `sudo ~/pyProjects/iosCtrl/.venv/bin/pymobiledevice3 remote tunneld`

### Wi-Fi Sync Enabler
- Connect the iPhone over USB first, then toggle **Wi-Fi Sync** in the connection bar.
- **iosCtrl** runs `.venv/bin/pymobiledevice3 lockdown wifi-connections on` (with `idevicepair wifi on/off` fallback) so the device can stay reachable over Wi-Fi after unplugging the cable.

### Device Name & Supervision/Activation Inspector
- Enter a new name and click **Rename** to run `idevicename` on the connected device.
- Click **Inspect Status** to read `DeviceName`, `ActivationState`, and `IsSupervised` via `ideviceinfo`.

### iOS Media & App Sandbox File Browser (`ifuse`)
- Leave **Bundle ID** blank to mount iOS Media (DCIM/Downloads/Recordings), or enter a bundle ID to mount that app's `Documents` sandbox, then click **Mount & Open** to open it in the file manager.
- Click **Unmount** (or unmount on close) to cleanly detach the filesystem.

### Drag-and-Drop `.ipa` Sideloading
- Drag an `.ipa` file onto the application window (when `tkinterdnd2` drop support is active) to install it via `ideviceinstaller install`.

### Coverage & Headless Verification
- Run headless tests and coverage with `/home/abbas/pyProjects/iosCtrl/.venv/bin/coverage run -m unittest discover -s /home/abbas/pyProjects/iosCtrl -p "test_*.py"` and `/home/abbas/pyProjects/iosCtrl/.venv/bin/coverage report -m`.

### Mixin & Worker Unit Tests
- Headless tests cover `WifiSyncMixin`, `DeviceNameInfoMixin`, `IfuseBrowserMixin`, and `IpaSideloadMixin` callbacks and worker paths without launching a GUI loop.

### Backup Manager (`idevicebackup2`)
- Choose a target **Backup Dir**, optionally check **Full**, and click **Start Backup** to run `idevicebackup2 backup` in the background.

### Live Syslog Diagnostics (`idevicesyslog`)
- Optionally enter a process or keyword filter, click **Start Syslog** to stream device logs in a background thread, and click **Stop Syslog** to terminate the stream cleanly.

### Backup Restore (`idevicebackup2 restore`)
- Select a valid **Restore Dir**, toggle **Reboot** as needed, and click **Restore Backup** to restore a snapshot in the background.

### Headless UI & Worker Test Coverage
- Headless tests mock `tkinter`/`ttk` widget builders in `ios_ui.py` and verify background worker paths for backup and restore mixins without requiring an X11 display.

### Syslog Filter & IPA Sideload Tests
- Unit tests verify `SyslogDiagnosticsMixin._syslog_reader_worker` line filtering, log dispatch, and process cleanup, as well as `IpaSideloadMixin` drop handling and worker error reporting.

### In-App User Manual Viewer
- Click **User Manual** to open a read-only viewer window inside `iosCtrl` populated directly from `USER_MANUAL.md`.

### Manual Search & Reload
- Filter lines inside the User Manual view by keyword or reload the latest `USER_MANUAL.md` contents from disk without restarting `iosCtrl`.

### App Management, Screenshot & Reboot
- **List Apps**: Queries installed user apps via `ideviceinstaller -l -o list_user`.
- **Uninstall App**: Removes the specified bundle ID via `ideviceinstaller -U <bundle_id>`.
- **Screenshot**: Captures a PNG screenshot directly from the connected iOS device via `idevicescreenshot`.
- **Reboot Device**: Restarts the connected iOS device via `idevicediagnostics restart`.

### Controller Mixin Wiring & UI Builder Tests
- `UserManualMixin`, `ManualViewerSearchMixin`, and `DeviceToolsMixin` are wired into the main controller class, with headless tests covering `attach_manual_controls`, `attach_manual_viewer_controls`, and `attach_device_tools_controls`.
