.DEFAULT_GOAL := help
.PHONY: help setup run check plan
SETUP ?= 1

help:
	@echo "make setup          Install camera dependencies and list cameras"
	@echo "make run SETUP=1    Capture one setup. Repeat for setups 2 through 5."
	@echo "make check          Verify all 2,200 images and measure the frame rate"
	@echo "make plan           Show the capture checklist"

setup:
	sudo apt update
	sudo apt install -y python3-picamera2 python3-pil
	rpicam-hello --list-cameras

run:
	python3 collect.py --setup "$(SETUP)"
	python3 collect.py --check --setup "$(SETUP)"

check:
	python3 collect.py --check

plan:
	python3 collect.py --plan
