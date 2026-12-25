# Run from full_project. The default target never changes the deployment.
.DEFAULT_GOAL := help
ifeq ($(OS),Windows_NT)
PY := .venv/Scripts/python.exe
else
PY := .venv/bin/python
endif
RUN := $(PY) -B -u
REVIEW_ARGS = $(if $(REVIEWS),--reviews "$(REVIEWS)")
DATA_ARGS = $(if $(DATASET),--dataset "$(DATASET)")
MODEL_ARGS = $(if $(WEIGHTS),--weights "$(WEIGHTS)")
.PHONY: help check app test test-model audit audit-v4 pi-plan baseline evaluate threshold report \
        test-real replay prepare build-data train-plan train-v2 retrain-v2 compare status sweep-report

help:
	@echo make check        - Verify the active V1 weights and run regression tests
	@echo make app          - Start web inference using the selected model
	@echo make test-model   - Compare V1 direct, web, and Wi-Fi inference
	@echo make audit        - Inspect data integrity and label sources
	@echo make audit-v4     - Verify the capsule extension in the shared Data folder
	@echo make pi-plan      - List the eight Raspberry Pi capture conditions
	@echo make baseline     - Score V1 on validation and sweep 19 thresholds
	@echo make report       - Render the recorded V1 illumination and threshold checks
	@echo make test-real    - Score INPUT=video_or_folder or use the project trials
	@echo make replay       - Replay SCORES=scores.csv with optional CONFIRM=2
	@echo make prepare      - Preview optional REVIEWS=reviews.csv
	@echo make build-data   - Build a new dataset using REVIEWS=reviews.csv
	@echo make train-plan   - Preview both V2 training commands
	@echo make train-v2     - Fine-tune V1 on prepared V4 data
	@echo make status       - Show the latest recorded V2 epoch and checkpoints
	@echo make sweep-report - Compare validated versions from the ten V2 trials
	@echo make retrain-v2   - Train from pretrained YOLO26s on V4 data
	@echo make evaluate     - Score WEIGHTS=best.pt on validation, optional DATASET=folder
	@echo make compare      - Compare experiment folders BASE=path CANDIDATE=path

check: test
	@$(RUN) -m V1.verify --active

test:
	@$(RUN) scripts/test_preparation.py
	@$(RUN) -m unittest discover -s V2/tests -v

app:
	@$(RUN) model_web_app.py

test-model:
	@$(RUN) -m V1.check_pipeline

audit:
	@$(RUN) -m V2.audit_dataset $(DATA_ARGS)

audit-v4:
	@$(RUN) -m V2.audit_dataset --v4

pi-plan:
	@$(RUN) V2/pi_capture/collect.py --plan

baseline threshold:
	@$(RUN) -m V2.baseline $(DATA_ARGS)

evaluate:
	@$(RUN) -m V2.baseline --weights "$(WEIGHTS)" $(DATA_ARGS)

report:
	@$(RUN) -m V2.analysis

test-real:
	@$(RUN) -m V2.score_session $(if $(INPUT),"$(INPUT)") $(MODEL_ARGS)

CONFIRM ?= 1
replay:
	@$(RUN) -m V2.replay "$(SCORES)" --confirm $(CONFIRM)

prepare:
	@$(RUN) -m V2.prepare_dataset $(REVIEW_ARGS)

build-data:
	@$(RUN) -m V2.prepare_dataset $(REVIEW_ARGS) --build

train-plan:
	@$(RUN) -m V2.train fine_tune $(DATA_ARGS)
	@$(RUN) -m V2.train retrain $(DATA_ARGS)

train-v2:
	@$(RUN) -m V2.train fine_tune $(DATA_ARGS) --execute

status:
	@$(RUN) -m V2.status

sweep-report:
	@$(RUN) -m V2.sweep.report

retrain-v2:
	@$(RUN) -m V2.train retrain $(DATA_ARGS) --execute

BASE ?= V2/experiments/EXP_01_V1_baseline
compare:
	@$(RUN) -m V2.compare "$(BASE)" "$(CANDIDATE)"
