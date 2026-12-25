# YOLO V2 fine-tuning comparison

**Validation choice is 09_brightness**
The highest ranked new run is 09_brightness.
The selected checkpoint is `C:\Users\TUF\Desktop\5_1\Graduait Project\Data\images\project_files\full_project\runs\training\polyp_yolo26s_v2_s09_brightness\weights\best.pt`.
The app still uses V1.

07_no_mosaic had the fewest false alarms (1) and missed 11 positive images. The original V2 missed eight.

All versions use the same 1,023 validation images, confidence 0.25 and IoU 0.50.
A candidate must match or improve both original V2 image error counts.
The score averages specificity, box precision and localized recall with equal weight.
Ties favor higher localized recall, then fewer false alarms, then fewer misses.
Scores and recall are percentages. Capsule false alarms are included in overall false alarms.

| Version | Eligible | Score | False alarms / 282 | Capsule / 57 | Misses / 741 | Recall | Localized recall | Box precision | Box recall |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 09_brightness | True | 89.634 | 6 | 4 | 6 | 99.19 | 90.96 | 80.07 | 90.17 |
| 02_lr025 | True | 88.829 | 8 | 6 | 7 | 99.06 | 90.15 | 79.18 | 89.38 |
| 06_freeze | True | 88.287 | 8 | 7 | 6 | 99.19 | 89.61 | 78.09 | 88.98 |
| V2 | True | 87.675 | 9 | 7 | 8 | 98.92 | 89.88 | 76.34 | 89.11 |
| 07_no_mosaic | False | 90.179 | 1 | 0 | 11 | 98.52 | 89.47 | 81.42 | 88.45 |
| 05_lr400 | False | 89.807 | 5 | 4 | 10 | 98.65 | 90.28 | 80.91 | 89.51 |
| 01_lr100 | False | 89.726 | 5 | 4 | 10 | 98.65 | 90.69 | 80.26 | 89.64 |
| 10_box | False | 89.588 | 5 | 4 | 10 | 98.65 | 90.42 | 80.12 | 89.38 |
| 04_lr200 | False | 89.110 | 6 | 5 | 10 | 98.65 | 89.74 | 79.71 | 88.71 |
| 03_lr050 | False | 88.696 | 7 | 6 | 11 | 98.52 | 89.61 | 78.96 | 88.71 |
| 08_rotate | False | 88.299 | 13 | 7 | 13 | 98.25 | 89.74 | 79.76 | 88.98 |
| V1 | False | 82.392 | 56 | 56 | 6 | 99.19 | 90.82 | 76.21 | 89.77 |

## Interpretation

Image recall counts any detection on a positive frame, even a misplaced box. Localized recall requires a match to an annotated polyp. This split has no positive capsule frames. The ranking cannot establish sensitivity on capsule polyps or Raspberry Pi performance. Small differences on this validation set may reflect sampling variation. The test set was reserved for a later evaluation.

## Training settings

Each trial starts from the same V2 best checkpoint and runs three full epochs. Trial 01 uses AdamW at 0.0001 with mosaic probability 0.5. Each following entry gives the change from trial 01.

- 01_lr100 | reference settings
- 02_lr025 | lr0 = 2.5e-05
- 03_lr050 | lr0 = 5e-05
- 04_lr200 | lr0 = 0.0002
- 05_lr400 | lr0 = 0.0004
- 06_freeze | freeze = 10
- 07_no_mosaic | mosaic = 0.0
- 08_rotate | degrees = 30.0
- 09_brightness | hsv_v = 0.6
- 10_box | box = 10.0

## Image-level changes from V2

The [frame review list](changed_frames.csv) includes both corrected and new errors. A recovered positive means the selected model flagged a positive image. Check box placement separately.

- Recovered positive (5)
- New miss (3)
- Cleared false alarm (5)
- New false alarm (2)
