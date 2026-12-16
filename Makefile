PYTHON := .venv/bin/python
PYINSTALLER := .venv/bin/pyinstaller
APP_NAME := ios-remote
ENTRY := iphone_remote.py
DESKTOP_FILE := $(HOME)/.local/share/applications/ios-remote.desktop

.PHONY: help run test coverage build install-desktop clean all

help:
	@echo "Targets: run | test | coverage | build | install-desktop | clean | all"

run:
	$(PYTHON) $(ENTRY)

test:
	$(PYTHON) -W default -m unittest discover -v -p "test_*.py"

coverage:
	.venv/bin/coverage run --source=iphone_remote,ios_core,ios_ui,ios_specs,ios_syslog,ios_media,ios_developer -m unittest discover -p "test_*.py"
	.venv/bin/coverage report -m

build: test
	$(PYINSTALLER) --noconfirm --onefile --windowed \
		--name $(APP_NAME) \
		--collect-all sv_ttk \
		--collect-all tkinterdnd2 \
		--collect-all pillow_heif \
		--collect-all pymobiledevice3 \
		--collect-all zeroconf \
		--collect-all ipsw_parser \
		--collect-all pyimg4 \
		--collect-all developer_disk_image \
		--recursive-copy-metadata pymobiledevice3 \
		--hidden-import PIL._tkinter_finder \
		--hidden-import arabic_reshaper \
		--hidden-import bidi.algorithm \
		--add-data "USER_MANUAL.md:." \
		--add-data "USER_MANUAL_AR.md:." \
		$(ENTRY)

install-desktop:
	@mkdir -p $(HOME)/.local/share/applications
	@printf "[Desktop Entry]\nName=iOS iPhone Controller\nComment=Manage iPhone via libimobiledevice & pymobiledevice3\nExec=$(CURDIR)/dist/$(APP_NAME)\nPath=$(CURDIR)\nIcon=phone\nTerminal=false\nType=Application\nCategories=Utility;Development;\n" > $(DESKTOP_FILE)
	@chmod +x $(DESKTOP_FILE)

clean:
	rm -rf __pycache__

all: build install-desktop clean

fast:
	.venv/bin/python -m unittest discover -q -p "test_*.py"
	.venv/bin/python -m PyInstaller --noconfirm --onedir --windowed \
		--name ios-remote-fast \
		--collect-all sv_ttk \
		--collect-all tkinterdnd2 \
		--collect-all pillow_heif \
		--collect-all pymobiledevice3 \
		--collect-all zeroconf \
		--recursive-copy-metadata pymobiledevice3 \
		--hidden-import PIL._tkinter_finder \
		--hidden-import arabic_reshaper \
		--hidden-import bidi.algorithm \
		--add-data "USER_MANUAL.md:." \
		--add-data "USER_MANUAL_AR.md:." \
		iphone_remote.py
