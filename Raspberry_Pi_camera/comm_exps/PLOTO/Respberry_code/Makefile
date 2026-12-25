.DEFAULT_GOAL := help
PYTHON ?= .venv/bin/python
FREQ_HZ ?=
COUNT ?= 0
.PHONY: help setup check test run
help:
	@echo "See the bench wiring guide, then make setup / check / test FREQ_HZ=... / run FREQ_HZ=..."
setup:
	sudo apt update
	sudo apt install -y python3-venv python3-picamera2 python3-numpy python3-pil libiio-utils libiio-dev
	python3 -m venv --system-site-packages .venv
	$(PYTHON) -m pip install -r requirements.txt
check:
	rpicam-hello --list-cameras
	iio_info -s
test: COUNT = 5
run test:
	$(PYTHON) -B pi_transmitter.py --frequency "$(FREQ_HZ)" --count "$(COUNT)"
