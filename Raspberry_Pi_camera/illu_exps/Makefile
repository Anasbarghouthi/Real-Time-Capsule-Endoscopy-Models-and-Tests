.DEFAULT_GOAL := help
ifeq ($(OS),Windows_NT)
PYTHON ?= $(if $(wildcard .venv/Scripts/python.exe),.venv/Scripts/python.exe,python)
else
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
endif
.PHONY: help test package
help:
	@echo "make test runs offline checks. make package creates the Pi transfer ZIP."
test:
	$(PYTHON) -B -m unittest discover -s tests -v
package:
	$(PYTHON) -B pack_pi.py
