# Run from Respberry_code on Raspberry Pi OS.
.DEFAULT_GOAL := run
.PHONY: run setup check test image help

PYTHON ?= python3
IP ?=
PORT ?= 5001
FPS ?= 2
COUNT ?= 0
WIDTH ?= 640
HEIGHT ?= 480
QUALITY ?= 85
FILE ?=
export IP PORT FPS COUNT WIDTH HEIGHT QUALITY FILE

setup:
	sudo apt update
	sudo apt install -y python3-picamera2

check:
	@$(PYTHON) -c "from picamera2 import Picamera2; print('Picamera2 available')"
	@rpicam-hello --list-cameras

test: COUNT = 5
run test image:
	@if [ "$@" = image ] && [ -z "$$FILE" ]; then \
		echo "Usage: make image FILE=/path/to/photo.jpg" >&2; exit 2; \
	fi; \
	if [ -z "$$IP" ]; then printf 'Laptop Wi-Fi IPv4 address: '; read -r IP; fi; \
	if [ -z "$$IP" ]; then echo "A laptop IP address is required." >&2; exit 2; fi; \
	if [ "$@" = image ]; then \
		exec $(PYTHON) pi_sender.py "$$IP" --port "$$PORT" --image "$$FILE"; \
	else \
		exec $(PYTHON) pi_sender.py "$$IP" --port "$$PORT" --fps "$$FPS" \
			--count "$$COUNT" --width "$$WIDTH" --height "$$HEIGHT" --quality "$$QUALITY"; \
	fi

help:
	@echo "make                              Start continuous capture and prompt for the laptop IP"
	@echo "make setup                        Install Picamera2 once"
	@echo "make check                        List connected cameras"
	@echo "make test IP=192.168.1.50         Send five images"
	@echo "make IP=192.168.1.50 FPS=2        Start at 2 fps with automatic boost up to 10"
	@echo "make image FILE=/home/pi/test.jpg Send one existing JPEG"
	@echo "Options: PORT=5001 COUNT=0 WIDTH=640 HEIGHT=480 QUALITY=85"
