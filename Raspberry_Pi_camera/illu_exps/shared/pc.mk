.DEFAULT_GOAL := run
PORT ?= 5010
IP ?= 0.0.0.0
ifeq ($(OS),Windows_NT)
BASE := python
ENV_PY := ../../.venv/Scripts/python.exe
else
BASE := python3
ENV_PY := ../../.venv/bin/python
endif
PYTHON ?= $(if $(wildcard $(ENV_PY)),$(ENV_PY),$(BASE))
.PHONY: setup run headless check help
help:
	@echo "make setup / check / run / headless. Use IP=... to bind one laptop interface, SAVE=1 for JPEGs"
setup:
	$(BASE) -m venv ../../.venv
	$(ENV_PY) -m pip install -r ../../shared/requirements.txt
check:
	$(PYTHON) -B -c "import numpy, cv2, PIL, cryptography; print('Laptop dependencies OK')"
run headless:
	@$(PYTHON) -B -u ../../shared/experiment.py $(MODE) listen --ip "$(IP)" --port "$(PORT)" $(if $(filter headless,$@),--headless) $(if $(filter 1,$(SAVE)),--save)
