PYTHON ?= python
PORT ?=
COUNT ?= 1

.DEFAULT_GOAL := help
.PHONY: help ports stream photo night ir-on ir-off require-port test usb-test

help:
	@echo USB camera commands:
	@echo   make ports               List available serial ports
	@echo   make stream PORT=COM5    Capture continuously at target 2 fps
	@echo   make photo PORT=COM5     Capture a normal photo
	@echo   make night PORT=COM5     Capture an infrared photo
	@echo   make ir-on PORT=COM5     Turn on the infrared LEDs
	@echo   make ir-off PORT=COM5    Turn off the infrared LEDs
	@echo   make test                Run offline USB tests
	@echo Add COUNT=3 to photo or night to capture three photos.

ports:
	"$(PYTHON)" -B capture_images.py --list-ports

require-port:
	$(if $(strip $(PORT)),,$(error Specify a port, for example PORT=COM5. Run make ports to list ports))

photo: require-port
	"$(PYTHON)" -B capture_images.py --port "$(PORT)" --count "$(COUNT)"

stream: require-port
	"$(PYTHON)" -B capture_images.py --port "$(PORT)" --continuous --fps 2

night: require-port
	"$(PYTHON)" -B capture_night_vision_images.py --port "$(PORT)" --count "$(COUNT)"

ir-on: require-port
	"$(PYTHON)" -B control_infrared_leds.py --port "$(PORT)" on

ir-off: require-port
	"$(PYTHON)" -B disable_night_vision.py --port "$(PORT)"

test usb-test:
	"$(PYTHON)" -B -m unittest discover -s . -p test_usb_transfer.py
