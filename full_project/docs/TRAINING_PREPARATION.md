# Training preparation

Training was authorized on 2026-09-26 for an exploratory conventional-endoscopy
polyp detector. The selected run uses pretrained YOLO26s weights, 100 maximum
epochs, 640-pixel images, batch size 8, seed 42, early stopping patience 20, and
the RTX 3060 GPU. This does not change the medical limitations below.

## Model selection

This document records V1 preparation. The web app reads `configs/application_model.json`.
Run `make test-model` from `full_project` to check V1 inference.
See the [V2 workflow](../V2/README.md) for the separate Wi-Fi model.

## Prepared local data

The prepared V1 dataset remains in `Data/images/project_files/full_project/datasets/polyp_v3/`.
The old combined source folder was removed. Rebuilding V3 from scratch requires
a separate copy of that source. Existing V3 and V4 data can be used directly.

Measured result: 6,434 accepted images, including 4,934 positive and 1,500
negative images. The provisional grouped split contains 4,507 training, 966
validation, and 961 test images. The corrected similarity audit found 16 candidate
pairs, produced 6,418 groups, and limited the largest group to two images.
Its `manifest.csv` records original paths/splits, source, dimensions, hashes,
annotations, status, similarity group and new split. Rejected samples are copied
to `quarantine/` with reasons. Masks are retained alongside accepted images.

Checks include decoding every image, finite and nonzero bounding boxes, image
boundaries, annotation counts, mask dimensions, foreground coverage by boxes,
decoded-pixel duplicates, conflicting duplicate labels and orphan labels.
Mask coverage is a geometric check, not verification of medical correctness.

Perceptual candidates use a 64-bit horizontal difference hash with Hamming
distance at most four, followed by a 32x32 luminance mean-absolute-error limit of
eight. Complete-linkage grouping requires every cross-pair in a merged group to
pass both tests, preventing broad transitive chains. Candidate pairs are listed
for review and groups cannot cross the new splits. This can still miss related
frames or group unrelated images. It is not patient identification.
Exact duplicate copies with consistent labels are excluded from the prepared set;
all copies with conflicting labels are quarantined. Difficult/low-detail images
are not automatically removed; a contact sheet supports review.

Groups are allocated deterministically with seed 42 and approximate 70/15/15
targets, stratified by source group and positive/negative status. Group sizes and
small strata can prevent exact proportions. Patient/video identifiers have not
been recovered, so these are PROVISIONAL splits. Freeze final splits only after
the domain and grouping strategy are agreed. The old models have seen portions
of this reshuffled data: the new test split is not an independent benchmark for
those models.

## Domain decision required

Available local data is conventional endoscopy with a single `polyp` target.
Negative means no annotated target polyp, not proven healthy or cancer-free.
No verified cancer classification labels are present in this prepared dataset.

The intended capsule target is provisional. Keep conventional data separately
identified; whether it should be used for pretraining is a training decision.
Capsule acquisition, medical annotation review and patient-independent validation
remain requirements before claiming capsule readiness.

Candidate source references (not downloaded or merged in this preparation):

- https://datasets.simula.no/kvasir-capsule-seg/ — 55 annotated polyp images;
  this is a subset of Kvasir-Capsule, so deduplicate across both if acquired.
- https://datasets.simula.no/kvasir-capsule/ — capsule images/videos; check
  actual labels, localization annotations, patient/video mapping and license
  before selecting positives or negatives. Unlabeled does not mean negative.

## Environment

The project uses `.venv/`, created from Python 3.11. The shared radioconda
environment remains unchanged. Exact installed versions and CUDA verification are
recorded by `reports/environment.json` before training. GPU: RTX 3060 Laptop,
6 GB VRAM.

## Commands that do not train

Run from the project root:

```powershell
& ./.venv/Scripts/python.exe scripts/check_training_readiness.py
& ./.venv/Scripts/python.exe scripts/test_preparation.py
```

To reproduce the original V3 preparation from a restored combined source,
supply its location and choose an unused output folder. This example assumes
you restored the original source to `D:\combined_source`.

```powershell
& ./.venv/Scripts/python.exe scripts/prepare_training_dataset.py --source "D:\combined_source" --output "../../Data/images/project_files/full_project/datasets/polyp_v3_rebuild"
```

The readiness checker currently checks the v3 dataset and reports unresolved
training blockers separately from technical file integrity. Consult
`datasets/polyp_v3/reports/summary.json` and `readiness.json` for measured results.

## Remaining medical limitations

1. This run targets conventional-endoscopy polyps; capsule or cancer claims need
   different, medically appropriate target-domain data.
2. Patient/video identifiers are still needed for a patient-independent split.
3. The 16 near-duplicate candidate pairs and medical labels still need expert review.
4. An independent external test set is needed before generalization claims.

Final evaluation must use thresholds selected on validation data and a sealed
test set. Report detection recall, precision, localization metrics, negative-image
false positives, small-lesion performance and latency. Select a new app model
only after evaluation; update the explicit configuration while retaining rollback.
