.DEFAULT_GOAL := help
PYTHON ?= python3
IP ?=
PORT ?= 5010
ADDR ?= 0x40
CHANNELS ?= 0,1,2,3
ANGLE ?= -135
MAX ?= 60
INTERVAL ?= 0.5
FLAGS = --addr "$(ADDR)" --channels "$(CHANNELS)" --angle "$(ANGLE)" --maximum "$(MAX)" --interval "$(INTERVAL)" --ip "$(IP)" --port "$(PORT)" $(if $(COUNT),--count "$(COUNT)") $(if $(filter 1,$(SAVE)),--save) $(if $(filter 1,$(AUTO)),--auto)
.PHONY: help setup pins check-pwm check identify demo dry test run off
help:
	@echo "make pins prints the wiring. make check-pwm reads MODE1 without using the camera."
	@echo "$(MODE) | Pi | make setup, check, identify, demo, dry, test, run, off"
	@echo "demo uses synthetic frames. dry uses a camera. Neither writes PWM."
	@echo "test drives LEDs for five frames. run drives LEDs until Ctrl+C."
	@echo "Options IP=... CHANNELS=0,1,2,3 ANGLE=-135 MAX=60 COUNT=5 INTERVAL=0.5 SAVE=1 AUTO=1"
setup:
	sudo apt update
	sudo apt install -y python3-picamera2 python3-smbus python3-opencv python3-numpy python3-pil i2c-tools
pins check-pwm check identify demo dry test run off:
	@$(PYTHON) -B -u ../../shared/experiment.py $(MODE) $@ $(FLAGS)
