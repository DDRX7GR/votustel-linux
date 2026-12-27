# VOTUSTEL Linux 1.1.0 "Global Roaming" - developer entry points.
# Run `make help` for the short list.

SHELL := /usr/bin/env bash
PYTHON ?= python3
ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

.PHONY: help prepare render overlay deb iso iso-dev test check-packages check clean distclean

help:
	@echo "VOTUSTEL Linux - make targets"
	@echo "  make render          Render original SVG artwork to PNG (needs Node/npm once)"
	@echo "  make overlay         Assemble build/overlay without root"
	@echo "  make prepare         Render + overlay + Python syntax check (no root)"
	@echo "  make deb             Build preview .deb packages into iso/ (no root)"
	@echo "  make check-packages  Validate package lists against the Ubuntu 24.04 archive"
	@echo "  make test            Run the Python test suite (core, CLI, assets, build scripts)"
	@echo "  make iso             Full ISO build; requires root and build tools"
	@echo "  make iso-dev         Full ISO build including optional dev/cyber tools"
	@echo "  make clean           Remove build/ intermediate files"

render:
	cd $(ROOT) && bash scripts/render-assets.sh

overlay:
	cd $(ROOT) && bash scripts/assemble-overlay.sh build/overlay --live

prepare:
	cd $(ROOT) && bash scripts/build-iso.sh --prepare

deb:
	cd $(ROOT) && bash scripts/build-deb.sh

check-packages:
	cd $(ROOT) && $(PYTHON) scripts/validate-package-lists.py

test:
	cd $(ROOT) && $(PYTHON) -m pytest -q tests

iso:
	cd $(ROOT) && sudo bash scripts/build-iso.sh

iso-dev:
	cd $(ROOT) && sudo bash scripts/build-iso.sh --with-dev-cyber

check: check-packages test

clean:
	cd $(ROOT) && bash scripts/build-iso.sh --clean

distclean: clean
	cd $(ROOT) && rm -rf iso/*.iso iso/*.deb iso/*.sha256 iso/SHA256SUMS.debs iso/*.manifest
