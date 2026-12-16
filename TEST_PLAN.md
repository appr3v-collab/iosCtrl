# iOS iPhone Controller (`iosCtrl`) — User Acceptance & Manual Test Plan

## 1. Pre-Test Setup & Environment Checklist
Before starting manual verification on your Kali Linux workstation:
1. **iPhone Preparation:**
   - Unlock the iPhone using Face ID, Touch ID, or Passcode.
   - Connect via USB cable and tap **Trust** if prompted.
   - *(iOS 16+)* Verify **Settings → Privacy & Security → Developer Mode** is **ON**.
   - *(For Web Inspector tests)* Verify **Settings → Safari → Advanced → Web Inspector** is **ON**.
2. **Launch Standalone Binary:**
   ```bash
   cd ~/pyProjects/iosCtrl && ./dist/ios-remote
   ```
3. **Passcode Lock Security Verification (Negative Test):**
   - Lock the iPhone screen and reboot it (or test before unlocking).
   - Click **Refresh Screen** or **Trust/Pair**.
   - **Expected Result:** Status bar turns red and displays `"Error: iPhone is passcode-locked — unlock screen & tap Trust."` without crashing or spawning duplicate windows.

---

## 2. Top Bar, Connectivity & UI Controls

| Test ID | Feature / Button | Action to Perform | Expected Result | Pass / Fail |
| :--- | :--- | :--- | :--- | :--- |
| **TC-01** | **Device Scan (`Refresh`)** | Unlock iPhone, connect USB, and click **Refresh**. | Device UDID populates in the top dropdown; battery % and temperature appear in the top-right telemetry label. | [ ] |
| **TC-02** | **Hover Tooltips** | Hover mouse cursor for ~0.5s over **Refresh**, **Tunnel**, **Record**, **Capture PCAP**, and console panels. | A floating tooltip appears describing the exact function and underlying CLI tool from `USER_MANUAL.md`. | [ ] |
| **TC-03** | **Theme Switcher (`Theme`)** | Click **Theme** three times, then close and reopen `./dist/ios-remote`. | Cycles **Dark → Light → Default** and persists the chosen theme across app restarts (`~/.ios_remote_cfg.json`). | [ ] |
| **TC-04** | **Device Specs (`Specs`)** | Click **Specs**, then test **Export JSON** and **Export Markdown**. | Modal displays model, iOS version, UDID, serial, CPU, and storage; export saves valid `.json` and `.md` files. | [ ] |
| **TC-05** | **Device Rename (`Rename`)** | Click **Rename**, enter a test name (e.g., `Abbas-Test-iPhone`), and click OK. | Status bar confirms rename (`idevicename`); clicking **Specs** shows the updated device name. | [ ] |
| **TC-06** | **Wi-Fi Sync (`Wi-Fi Sync` & `Wi-Fi (-n)`)** | Click **Wi-Fi Sync** while connected via USB, unplug USB, keep **Wi-Fi (-n)** checked, and click **Refresh**. | Enables wireless pairing (`idevicepair wifi on`) and rediscovers the iPhone via Bonjour (`192.168.x.x (Hostname)`) and executes Specs/Apps/Screenshot directly over Wi-Fi (`--hostname`) without USB. | [ ] |
| **TC-07** | **iOS 17+ RemoteXPC (`Tunnel`)** | Click **Tunnel** in the top bar and complete the graphical `pkexec` prompt. | Starts `pymobiledevice3 remote tunneld` on `127.0.0.1:49151`; clicking **Tunnel** again reports `"already running"`. | [ ] |

---

## 3. Live Screen Preview & Screen Recording (Right Pane)

| Test ID | Feature / Button | Action to Perform | Expected Result | Pass / Fail |
| :--- | :--- | :--- | :--- | :--- |
| **TC-08** | **Live Screenshot (`Refresh Screen`)** | Unlock iPhone and click **Refresh Screen**. | Sharp preview of the current iPhone display renders inside the right pane without spawning any extra window. | [ ] |
| **TC-09** | **Auto-Refresh (`Auto (1.5s)`)** | Enable **Auto (1.5s)**, swipe between Home Screen pages on the iPhone, then uncheck it. | Preview updates smoothly every 1.5 seconds and stops immediately when unchecked. | [ ] |
| **TC-10** | **Save Full PNG (`Save PNG`)** | Click **Save PNG**. | Saves a full-resolution `./iphone_screen_<timestamp>.png` in `~/pyProjects/iosCtrl` and shows filename in status bar. | [ ] |
| **TC-11** | **Screen Recording (`Record` / `Stop Rec`)** | Click **Record**, interact with the iPhone for 5 seconds, then click **Stop Rec**. | Button toggles to **Stop Rec** while recording and saves a playable `./iphone_rec_<timestamp>.mp4` upon stopping. | [ ] |

---

## 4. Device Power, Tunnels, File System & Forensics

| Test ID | Feature / Button | Action to Perform | Expected Result | Pass / Fail |
| :--- | :--- | :--- | :--- | :--- |
| **TC-12** | **USB Port Forward (`Ports (iproxy)`)** | Click **Ports (iproxy)**, enter Local `2222` → iPhone `22`, and click **Forward**. | Active tunnel appears in the listbox with its PID (`127.0.0.1:2222 -> iPhone:22`) and terminates cleanly on app exit. | [ ] |
| **TC-13** | **GPS Spoofing (`GPS Spoof`)** | Open **GPS Spoof**, enter `26.2172` / `50.1971`, click **Set Location**, open Apple/Google Maps on iPhone, then click **Reset Real GPS**. | iPhone map jumps to Al Khobar coordinates immediately, then snaps back to real hardware GPS on reset. | [ ] |
| **TC-14** | **GPX Route Playback (`Play GPX`)** | Inside **GPS Spoof**, click **Play GPX**, select a `.gpx` track file, observe movement on iPhone Maps, then click **Reset Real GPS**. | Simulated blue dot moves continuously along the GPX waypoints until reset. | [ ] |
| **TC-15** | **Full Backup (`Backup`)** | Click **Backup** and select an empty destination folder (e.g., `/tmp/ios_backup_test`). | Runs `idevicebackup2 backup --full` and populates backup snapshot files in the chosen directory. | [ ] |
| **TC-16** | **Media & Sandbox Mount (`Mount Files` / `Unmount`)** | Click **Mount Files**, choose **No** (for shared Media/DCIM), verify folder opens, then click **Unmount**. | Mounts `/var/mobile/Media` at `~/ios_mount`, opens in Kali file manager, and unmounts cleanly without busy errors. | [ ] |
| **TC-17** | **Crash Logs (`Crash Logs`)** | Click **Crash Logs**. | Pulls `.ips` / `.crash` logs into `./ios_crash_logs/` and reports completion in the status bar. | [ ] |
| **TC-18** | **Process Monitor (`Processes`)** | Click **Processes**, sort or inspect running apps, select a non-critical app, and click **Kill Selected**. | Displays live PID, Process Name, CPU %, and RAM (MB) from `dvt sysmon` and terminates the selected process. | [ ] |
| **TC-19** | **USB Packet Capture (`Capture PCAP`)** | Click **Capture PCAP**, browse a webpage on the iPhone, click **Stop PCAP**, and choose **Yes** when prompted for Wireshark. | Saves `./ios_capture_<timestamp>.pcap` and opens captured USB packets directly in Wireshark. | [ ] |
| **TC-20** | **Profiles & SSL Audit (`Profiles`)** | Click **Profiles**, verify installed `.mobileprovision` list, then click **Audit SSL / MDM**. | Lists provisioning profiles and outputs installed MDM / custom SSL root certificates to the diagnostics console. | [ ] |
| **TC-21** | **Web Inspector (`Web Inspect`)** | Open a webpage in Safari on the iPhone, click **Web Inspect**, and click **Launch Debug Bridge**. | Lists open Safari/WKWebView tab URLs and starts the local Web Inspector debugging bridge. | [ ] |
| **TC-22** | **Sleep & Battery Health (`Sleep` / `Battery`)** | Click **Battery**, inspect console output, then click **Sleep**. | **Battery** prints Cycle Count, Design vs. Nominal Capacity (mAh), and Health %; **Sleep** locks the iPhone screen immediately. | [ ] |
| **TC-23** | **Network Conditioner (`Net Cond`)** | Click **Net Cond**, select `3G` or `100% Loss`, click **Apply Profile**, verify network speed on iPhone, then click **Clear / Normal**. | Throttles or blocks iPhone connectivity according to the selected profile and restores full speed when cleared. | [ ] |
| **TC-24** | **Accessibility Overrides (`Access / UI`)** | Click **Access / UI**, toggle **Dark Appearance** and **Bold Text ON**, then revert to **Light Appearance** and **Bold Text OFF**. | iPhone display switches immediately between Dark/Light mode and toggles system-wide Bold Text. | [ ] |

---

## 5. App Manager, Push Simulator, Diagnostics & Syslog

| Test ID | Feature / Button | Action to Perform | Expected Result | Pass / Fail |
| :--- | :--- | :--- | :--- | :--- |
| **TC-25** | **App List & Filter (`Load` / `+Sys`)** | Click **Load**, type `safari` in the dropdown, then check `+Sys` and click **Load** again. | Populates user apps first, filters live as you type, and includes `com.apple.*` system apps when `+Sys` is checked. | [ ] |
| **TC-26** | **Launch & Kill App (`Launch` / `Kill`)** | Select `com.apple.mobilesafari`, click **Launch**, then click **Kill**. | Opens Safari on the iPhone screen and then terminates it cleanly. | [ ] |
| **TC-27** | **App Icon Extraction (`App Icon`)** | Select any app bundle ID and click **App Icon**. | Saves `./<bundle_id>_icon.png` in `~/pyProjects/iosCtrl` and confirms in the status bar. | [ ] |
| **TC-28** | **Simulated Push (`Send Push`)** | Select an app bundle ID, click **Send Push**, enter `"Hello from iosCtrl"`, and submit. | Dispatches simulated APNs push payload (`simulate-push`) without errors. | [ ] |
| **TC-29** | **MDM / Activation Audit (`MDM / Activation`)** | Click **MDM / Activation**. | Displays `ActivationState`, `IsSupervised`, `HasCloudConfiguration`, and `BrickState` in the CLI console. | [ ] |
| **TC-30** | **Drag-and-Drop `.ipa` Sideload** | Drag a signed `.ipa` file from your file manager onto the `iosCtrl` window (or use **Install .IPA**). | Triggers `ideviceinstaller install` and installs the `.ipa` onto the iPhone. | [ ] |
| **TC-31** | **Custom CLI Macros (`+ Macro`)** | Type `ideviceinfo -k ProductVersion`, click **+ Macro**, name it `iOS Ver`, click the new button, then right-click it. | Saves button to `~/.ios_remote_cfg.json`, runs the command on left-click, and removes the button on right-click. | [ ] |
| **TC-32** | **Live Syslog (`iOS Syslog` Tab)** | Switch to **iOS Syslog**, type `SpringBoard` in the filter box, click **Start**, then click **Stop** and **Clear**. | Streams matching real-time iOS logs in green monospace text, stops cleanly, and clears on demand. | [ ] |
| TC-33 | Clean Exit Lifecycle | Close the iosCtrl window via the title-bar X while syslog/preview are active. | Window closes once without reopening, unmounts ~/ios_mount, terminates child processes, and exits with code 0. | [ ] |

---

## 6. Advanced Audit, Encrypted Backup & Crash Viewer Verification

| Test ID | Feature / Button | Action to Perform | Expected Result | Pass / Fail |
| :--- | :--- | :--- | :--- | :--- |
| **TC-34** | **Live `Tunnel: ON/OFF` Badge** | Observe the top-right status badge before and after clicking **Tunnel**. | Displays **Tunnel: OFF** (red) when `tunneld` is stopped and switches to **Tunnel: ON** (green) once `127.0.0.1:49151` is active. | [ ] |
| **TC-35** | **Encrypted Backup & Restore (`Backup`)** | Click **Backup**, test **Enable Encryption** (enter password), **Run Full Backup**, and verify **Restore Backup** confirmation prompt. | Executes `idevicebackup2 encryption on <pw>` and creates an encrypted backup archive containing Keychain & Health data. | [ ] |
| **TC-36** | **In-App Crash Viewer (`Crash Logs`)** | Click **Crash Logs** and select a `.ips` or `.crash` entry in the left listbox of the viewer modal. | Displays parsed process name, iOS version, bug type, and exception stack trace in the right pane. | [ ] |
| **TC-37** | **1-Click Audit Bundle (`Export Audit ZIP`)** | Click **Export Audit ZIP** and inspect the generated `./ios_audit_<timestamp>.zip`. | Creates a valid ZIP archive containing `device_info.txt`, `mdm_activation.txt`, `battery_health.txt`, `installed_apps.txt`, and `provisioning_profiles.txt`. | [ ] |
| **TC-38** | **Status Bar History (`History`)** | Trigger multiple actions/errors and click **History** at the bottom-right corner of the window. | Opens a scrollable modal with complete untruncated timestamped messages, **Copy All**, and **Clear History**. | [ ] |
| **TC-39** | **USB-Only Color Coding** | Switch device dropdown between a Wi-Fi IP (`192.168.x.x`) and a USB UDID. | USB-only buttons highlight in amber/gold in Wi-Fi mode; DVT buttons highlight in coral/red when Tunnel is OFF in USB mode and revert to normal colors once Tunnel is ON. | [ ] |
| **TC-40** | **Live Wi-Fi Syslog (`iOS Syslog` Tab)** | Select a Wi-Fi IP target (`192.168.x.x`), open **iOS Syslog**, and click **Start**. | Streams real-time iOS console logs over Wi-Fi (`pymobiledevice3 syslog live --mobdev2-host`) without a USB cable. | [ ] |
| **TC-41** | **Wireless Device Rename (`Rename`)** | Select a Wi-Fi IP (`192.168.x.x`), click **Rename**, enter a new device name, and verify via **Specs**. | Updates `DeviceName` wirelessly over Wi-Fi (`lockdown set-value DeviceName --mobdev2-host`) without a USB cable. | [ ] |
| **TC-42** | **Wireless Full Audit ZIP (`Export Audit ZIP`)** | Select a Wi-Fi IP (`192.168.x.x`) and click **Export Audit ZIP**. | Generates `./ios_audit_<timestamp>.zip` wirelessly with full specs, calculated battery health, MDM status, apps, and profiles. | [ ] |
| **TC-43** | **Wireless Media Browser (`Media Browser`)** | Select a Wi-Fi IP (`192.168.x.x`), click **Media Browser**, browse `/` and `/DCIM`, click an Apple `.HEIC`, ProRAW `.DNG`, or `.JPG` photo (`[IMG]`) or `.MOV`/`.MP4` video (`[VID]`) or `.sqlitedb` / text file (`[DB]` / `[DOC]`), and click **Download**. | Lists all file types (`[DIR]`, `[IMG]`, `[VID]`, `[DOC]`, `[FILE]`), renders a live photo thumbnail plus File Info metadata (size, kind, created/modified dates) in the right preview pane, and downloads wirelessly over Wi-Fi (`--mobdev2-host`). | [ ] |
| **TC-44** | **Universal File Preview & Open (`Media Browser`)** | Select `.plist`, `.sqlite`/`.db`, `.zip`/`.ipa`, `.pdf`, or binary files in **Media Browser** (or switch **Scope** to `Files App`), and click **Open File**. | Decodes `.plist` JSON, SQLite table row counts, ZIP/IPA entries, PDF text, or hex dump in the preview pane and opens locally via `xdg-open`. | [ ] |
| **TC-45** | **Recursive Search All Folders (`Media Browser`)** | Enter a filename query and select a type filter (`Images`, `Databases`, `Documents`, etc.) in **Search All**, then click **Find All**. | Recursively searches all folders (`afc ls -r`) and lists matching files with parent paths, live preview, and 1-click download. | [ ] |
| **TC-46** | **Batch Download, Upload & Delete (`Media Browser`)** | Select multiple files (`Shift+Click`) and click **Download**; click **Upload** to push a file; click **Delete** to remove a test file. | Downloads all selected items with progress counter, uploads local files via `afc push`, and deletes confirmed items via `afc rm`. | [ ] |
| **TC-47** | **Sort Controls (`Media Browser`)** | Change the sort dropdown between `Folders First`, `Name A-Z`, `Name Z-A`, and `File Type`. | Re-orders the active directory listing immediately according to the selected sort mode. | [ ] |
| **TC-48** | **Photo Thumbnail Gallery (`Media Browser`)** | Open `/DCIM/100APPLE` (or search `Images`) and click **Gallery**. | Opens a scrollable 4-column contact sheet of image thumbnails (`.JPG`, `.PNG`, `.HEIC`, `.DNG`); clicking any card selects and previews it. | [ ] |
| **TC-49** | **Backup PDF & File Extractor (`Media Browser -> Backup PDFs`)** | Click **Backup PDFs**, select a local iPhone backup folder containing `Manifest.db`, filter by **Domain** or click **All Files** to browse all backup domains/paths, select matches, and click **Extract**. | Searches `Manifest.db` across Safari and Files app domains and extracts original filenames cleanly to the chosen destination folder. | [ ] |
| **TC-50** | **Search All App Containers (`Media Browser -> All Apps`)** | Enter a filename/wildcard (e.g. `*.pdf`) or pick a file type in **Media Browser** and click **All Apps**. | Loops across all installed user apps' `HouseArrest` containers, lists matching files prefixed with `[bundle_id]`, and switches `Scope` automatically when selected. | [ ] |

### Negative, Scale, Security & Edge-Case Scenarios (`TC-52` – `TC-60`)

| ID | Scenario | Steps | Expected Result | Status |
| :--- | :--- | :--- | :--- | :---: |
| **TC-52** | **Mid-Transfer Disconnect & Timeout Recovery** | Toggle Wi-Fi off (or unplug USB) during a multi-file **Download**, **Upload**, or `run_ios_tool` call. | Surfaces a clear timeout/connection error in the status bar without freezing or crashing the UI. | [ ] |
| **TC-53** | **Corrupted Media & Malformed File Preview** | Select a truncated/corrupted `.HEIC`, `.DNG`, `.MOV`, `.plist`, or `.sqlite` file in **Media Browser**. | Gracefully falls back to raw hex+ASCII preview or a safe status note without raising an unhandled exception. | [ ] |
| **TC-54** | **Locked App Sandbox Handling (`HouseArrest`)** | Select a third-party App Store app without `UIFileSharingEnabled` in **Scope** or run **All Apps**. | Skips locked containers cleanly (`PyMobileDevice3Exception`) and reports accessible app counts without hanging. | [ ] |
| **TC-55** | **Encrypted Backup Password & Missing `Manifest.db`** | Open **Backup PDFs** on an empty folder, then on an encrypted backup folder (`Manifest.db` encrypted). | Displays `"No Manifest.db found"` for empty folders and a clear decryption-required notice for encrypted backups. | [ ] |
| **TC-56** | **Large-Scale Directory & Search (`1,000+` Files)** | Click **Find All** with `All Types` on `/DCIM` containing `1,000+` photos/videos and scroll the results list. | Renders all matching results without truncation and scrolls smoothly via vertical and horizontal scrollbars. | [ ] |
| **TC-57** | **Unicode & Special Characters in Device/File Names** | Connect a device with curly apostrophes/spaces (e.g., `Abbas’s iPhone`) and preview/download files with spaces in names. | Parses device name, routes Wi-Fi/USB commands, and pulls/saves filenames cleanly without shell-splitting errors. | [ ] |
| **TC-58** | **Missing Optional Host Tools (`ffmpeg`, `pkexec`, `wireshark`)** | Preview a `.MOV` video or click **Start Tunneld** / **Stop PCAP** on a system missing optional external binaries. | Falls back to OpenCV/hex preview for video and shows an actionable missing-tool message instead of crashing. | [ ] |
| **TC-59** | **Destructive Action Confirmation Guards** | Click **Delete** (`afc rm`), **Uninstall**, **Restore Backup**, **Reboot**, or **Shutdown** and choose **Cancel** in the prompt. | Aborts the destructive operation immediately with zero changes made to the iPhone. | [ ] |
| **TC-60** | **Invalid Package / Profile Rejection** | Attempt to sideload a non-`.ipa` file via drag-and-drop or install a malformed `.mobileprovision` profile. | Ignores invalid dropped extensions and displays CLI validation error output cleanly in the status bar. | [ ] |
| **TC-61** | **Bilingual UI Language Toggle (`English <-> العربية`)** | Click **العربية** in the top-right toolbar, inspect tabs/buttons/frames, restart app, and click **English**. | Translates all toolbar buttons, frames, popup dialogs, and notebook tabs between English (LTR) and Arabic (full RTL mirrored layout & right-aligned text) and persists the chosen language across restarts. | [ ] |

### Modular Media Browser, Full `.AAE` Preview & Windows CI (`TC-62` – `TC-66`)
- **TC-62 (`IOSCore.decode_aae_preview` & Scrollable Text Preview):** Verifies `.AAE` plist parsing, full untruncated zlib-compressed adjustment JSON decoding, and scrollable `tk.Text` rendering inside `ios_media.py`.
- **TC-63 (`IOSCore.map_tool_to_pymobiledevice3`):** Verifies automatic in-process fallback from `idevicepair`/`idevice*` to bundled `pymobiledevice3` on frozen Windows/Linux binaries.
- **TC-64 (`Find Here` Scoped Search + `Stop`):** Verifies search is scoped to the active directory and subfolders and cancels cleanly via `Stop` (`win._cancel_search_ev`).
- **TC-65 (`MediaBrowserMixin` Extraction in `ios_media.py`):** Verifies `IOSPhoneController` inherits `MediaBrowserMixin` and passes all 102 unit tests with coverage across `ios_media.py`.
- **TC-66 (Windows & Linux CI Builds):** `.github/workflows/windows-build.yml` runs all 102 unit tests on `windows-latest`, builds `dist/ios-remote.exe` with Publisher metadata, and verifies frozen CLI/DLL imports.

## Automated vs. Hardware-Dependent Verification
- **Automated (`make coverage`):** Validates core parsers, USB/Wi-Fi routing, thread-safe UI queuing, `.AAE`/media previewers, and RTL Arabic shaping across all 7 Python modules.
- **Hardware-Dependent Manual Checks:** Live USB/Wi-Fi pairing, RemoteXPC tunnel elevation, live screen capture, and physical AFC transfers require an attached iOS device.
