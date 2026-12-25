# Standalone CSI camera. Other experiments have their own Makefiles.
.DEFAULT_GOAL := help
PYTHON ?= python3
FPS ?= 2
COUNT ?= 0
.PHONY: help setup run test check
help:
	@echo "make setup / check / test / run   Standalone camera"
	@echo "comm_exps/WIFI and comm_exps/PLOTO   Communication experiments"
	@echo "illu_exps   Four LED illumination experiments"
setup:
	sudo apt update
	sudo apt install -y python3-picamera2
check:
	rpicam-hello --list-cameras
test: COUNT = 5
run test:
	$(PYTHON) -B capture_images.py --fps "$(FPS)" --count "$(COUNT)"
