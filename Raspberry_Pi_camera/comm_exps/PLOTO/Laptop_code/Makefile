.DEFAULT_GOAL := help
PYTHON ?= .venv/Scripts/python.exe
.PHONY: help setup test demo run
help:
	@echo "make setup / demo / test / run"
setup:
	py -3 -m venv .venv
	$(PYTHON) -m pip install -r requirements.txt
run:
	$(PYTHON) -B laptop_receiver.py
demo:
	$(PYTHON) -B laptop_receiver.py --demo
test:
	$(PYTHON) -B -m unittest discover -s .. -p test_pluto_link.py
