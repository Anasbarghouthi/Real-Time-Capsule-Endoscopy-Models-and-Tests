PYTHON ?= python

.DEFAULT_GOAL := continuous
.PHONY: help continuous test scan photo ble-test ble-scan ble-photo

continuous:
	"$(PYTHON)" -B receive_image.py --continuous $(if $(strip $(ADDRESS)),--address "$(ADDRESS)",)

help:
	@echo BLE camera commands:
	@echo   make         Receive images until Ctrl+C
	@echo   make test    Run offline transfer tests
	@echo   make scan    Find BLE cameras
	@echo   make photo   Receive one BLE image

test ble-test:
	"$(PYTHON)" -B -m unittest discover -s . -p test_ble_transfer.py

scan ble-scan:
	"$(PYTHON)" -B receive_image.py --scan

photo ble-photo:
	"$(PYTHON)" -B receive_image.py
