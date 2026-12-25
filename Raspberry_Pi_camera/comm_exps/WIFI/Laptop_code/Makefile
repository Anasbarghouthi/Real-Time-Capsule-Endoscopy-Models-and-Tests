# Run from Laptop_code using GNU Make.
.DEFAULT_GOAL := run
MODEL ?= V2.09
.PHONY: run setup ip test test-model help

ifeq ($(OS),Windows_NT)
PYTHON := .venv/Scripts/python.exe
CREATE_VENV := py -3 -m venv
else
PYTHON := .venv/bin/python
CREATE_VENV := python3 -m venv
endif

# Reuse the viewer environment. The detector uses full_project's own Python.
ifeq ($(wildcard $(PYTHON)),)
run test: setup
endif

run:
	@$(PYTHON) laptop_receiver.py --model "$(MODEL)"

setup:
ifeq ($(wildcard $(PYTHON)),)
	$(CREATE_VENV) .venv
endif
	$(PYTHON) -m pip install -r requirements.txt

ip:
	@$(if $(filter Windows_NT,$(OS)),ipconfig,hostname -I)

test: export TEST_WIFI_UI = 1
test:
	@$(PYTHON) -B -m unittest discover -s .. -p test_wifi.py -v

test-model: export TEST_WIFI_MODEL = 1
test-model: test

help:
	@echo make             - Open the laptop receiver with V2.09
	@echo make MODEL=V1    - Open the receiver with V1 selected
	@echo make setup       - Install or repair viewer dependencies
	@echo make ip          - Show network addresses
	@echo make test        - Run local Wi-Fi and viewer tests
	@echo make test-model  - Test both checkpoints with project images
