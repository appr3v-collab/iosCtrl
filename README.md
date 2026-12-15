[![CI — Unit Tests & Coverage](https://github.com)](https://github.com)

# iOS iPhone Controller

Desktop GUI for managing iOS devices on Linux using `libimobiledevice` and `pymobiledevice3`.

## Quick Start
```bash
make run      # Run from .venv
make coverage # Run unit tests & coverage
make all      # Test, build dist/ios-remote, and install desktop shortcut
```

## Architecture & Testing Notes
- `IOSPhoneController` combines `UserManualMixin`, `ManualViewerSearchMixin`, and `DeviceToolsMixin` alongside business logic in `ios_core.py` and widget builders in `ios_ui.py`.
- Unit tests in `test_iphone_remote.py` mock `subprocess`, `threading`, `shutil.which`, and `tkinter` widgets to run headlessly and track coverage across `ios_core.py`, `ios_ui.py`, `iphone_remote.py`, and `test_iphone_remote.py`.
