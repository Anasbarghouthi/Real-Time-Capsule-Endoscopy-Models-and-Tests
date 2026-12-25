# YOLO V2 development

**Update — [polyp_v4 is built](reports/polyp_v4/README.md).** It has 6,873
images, including 439 new capsule examples. For camera collection, use the
[guided Pi checklist](pi_capture/README.md). For later additions use V4 as
the base and a fresh output directory. The generic preparation command still
defaults to V3 for reproducibility.

**V1 is still active.** [First milestone results](reports/first_milestone.md)
include the dataset audit, 19 threshold settings, the lighting experiment and
the next data collection step. The first V2 fine-tuning run on V4 uses V1
as its starting point. Use `make status` from `full_project` to read recorded
epochs and checkpoint sizes. A completed run has a `candidate.json` file.
The first two interrupted launches did not produce candidates.

## Run from full_project

For the [ten independent V2 trials](sweep/README.md), run `make sweep-report`
to compare the saved checkpoints. The default application still uses V1.

```powershell
make check
make test-model
make report
make audit-v4
make train-plan
```

These commands verify the application, regenerate the chart from recorded
experiments, audit V4 and preview training. Run `make` to list commands.
The Makefile uses the existing `.venv`. Keep using the separate laptop and Pi
Makefiles to run an actual transfer. The legacy `run_all.ps1` trains, uses the
test split and changes the active model. Keep it out of V2 development.

## What goes where

| Location | Purpose |
| --- | --- |
| `../V1/` | Metadata, integrity checks and parity tests for the original model |
| `../src/inference.py` | Shared RGB inference path for offline experiments, using the existing model loader |
| `../configs/application_model.json` | Existing deployment selection, unchanged |
| `../scripts/` | Existing tools, including the training entry point |
| `configs/` | Reproducible V2 training settings |
| `data/` | [Review instructions](data/README.md) and CSV template |
| `experiments/` | Scores, configurations and validation results by experiment |
| `reports/` | Human-readable findings and machine-readable audit |
| `tests/` | Integrity, model, dataset, metric and replay regression tests |

The dataset root remains the sibling Data folder defined by the project's
`data_paths.json`. The original weights stay under `full_project/runs/`.
New training outputs use `Data/images/project_files/full_project/runs/training/`.
V2 is a model development version. The corresponding dataset version will be
`polyp_v4`. No training command in this workflow selects a model for deployment.

## 1. Review Pi recordings

On the Pi, use the existing standalone camera script for a fixed-rate session.
Choose a fresh recording for each lighting setup. At 10 fps, 600 frames
correspond to about a minute if the camera keeps up.

```bash
python3 capture_images.py --fps 10 --count 600 --width 640 --height 480 --output captures
```

Keep the complete timestamped folder, including `timing.csv`. Score the
original frames on the laptop. Use a path to a session folder or a constant-rate video.

```powershell
make test-real "INPUT=D:\captures\session_01"
```

The command prints the new experiment directory. A folder without timing data
can still be scored. Its images have no inferred timestamps. The Wi-Fi system
alters capture rate in response to detections, so use fixed-rate source frames
for comparing policies. A blank `INPUT` selects the project's rendered video.

The output `scores.csv` records predictions, box area as a fraction of the image,
brightness and contrast. Keep a separate reviewed copy. Set its `label` column
to `positive`, `negative` or `unknown`. Only score false alarms on reviewed negatives.

```powershell
make replay "SCORES=D:\captures\reviewed_scores.csv" CONFIRM=1
make replay "SCORES=D:\captures\reviewed_scores.csv" CONFIRM=2
```

Replay models a three-second hold after the last detection. It assumes
instant feedback. Confirm actual timing on hardware. Unknown frames can trigger
the simulated controller but contribute no labeled negative exposure.

## 2. Prepare reviewed data

Follow [the intake guide](data/README.md). Use **reviews.csv** for training
data and **scores.csv** for replay. They serve different purposes. Keep
identifiable data out of this repository. The build refuses an existing output
folder or an empty review list.

```powershell
$dataset = '..\..\Data\images\project_files\full_project\datasets\polyp_v4'
make audit "DATASET=$dataset"
```

See [the versioned Pi import instructions](reports/polyp_v4/README.md#adding-reviewed-pi-data-later).
If the shared data root changes, use its configured location. Validate labels independently and inspect near duplicates across new
sessions. The checks cannot recover missing patient or video identity from V3.

## 3. Train and compare only after review

`make train-plan` previews candidate commands. `make train-v2` fine-tunes V1 for
up to 40 epochs. `make retrain-v2` starts from the original pretrained YOLO26s for
up to 100 epochs. Both use a fresh run name, validate the input, keep the original
test split out of model selection and write a candidate record on completion.
Run them sequentially on the laptop GPU.

Evaluate both models on the **same** validation dataset. Replace the example
paths with the folders printed by each command.

```powershell
make baseline "DATASET=$dataset"
make evaluate "DATASET=$dataset" "WEIGHTS=D:\runs\candidate\weights\best.pt"
make compare "BASE=V2\experiments\v1_baseline_RUN" "CANDIDATE=V2\experiments\candidate_RUN"
```

Both scoring commands sweep thresholds 0.05–0.95. The comparison uses 0.25
for both models and rejects mismatched manifests. Inspect the source-specific
results and original images before choosing a candidate. Reserve previously
unseen sessions for the final comparison. Record a deployment decision only
after an independent evaluation and a live Pi check.

## 4. Fine-tune the candidate after camera collection

First inspect the stage-one comparison and the per-source false positives.
V1 flagged 56 of 57 capsule backgrounds at confidence 0.25. Check whether
those triggers declined and whether localization and recall were retained.
There are no capsule positives in this validation set.

Use the [versioned import](reports/polyp_v4/README.md#adding-reviewed-pi-data-later)
to build `polyp_v4_pi01` from V4 plus reviewed Pi frames. Use diverse
backgrounds from setups 1–3 for training. Keep setup 4 for validation and
setup 5 for the final bench test. Keep artificial targets out of polyp labels.

From `full_project`, preview the second stage after the first run finishes.

```powershell
$parent = 'polyp_yolo26s_v2_fine_tune_20261220_054645_888555'
$pi = '../../Data/images/project_files/full_project/datasets/polyp_v4_pi01'
& .\.venv\Scripts\python.exe -B -m V2.train pi_tune --candidate $parent --dataset $pi
```

Add `--execute` after checking the preview. The command verifies the parent
checkpoint and base manifest hashes, then starts a fresh run from the best
weights for up to 15 epochs with patience 5. Rescore both stages on the same
validation data and replay the held-out development clips before choosing a model.
