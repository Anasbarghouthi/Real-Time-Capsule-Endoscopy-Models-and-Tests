PYTHON ?= python
ROWS ?= 2
COLUMNS ?= 4
MIN_DUTY ?= 0
MAX_DUTY ?= 100

.PHONY: all process pwm

all: pwm

pwm: process
	"$(PYTHON)" pwm_duty_prediction.py --rows $(ROWS) --columns $(COLUMNS) --min-duty $(MIN_DUTY) --max-duty $(MAX_DUTY)

process:
	"$(PYTHON)" main.py
