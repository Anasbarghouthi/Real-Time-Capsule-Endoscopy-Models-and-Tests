# V1 baseline and V2 development decision

**Keep V1 selected at 0.25 while collecting matched, reviewed data.** Raising
the confidence threshold reduces some false alarms but also loses correctly
localized targets. Start with lighting failures and verify the boxes on actual
Pi recordings before training.

![V1 confidence and lighting comparison](../experiments/EXP_02_threshold_analysis/diagnostics.png)

## 1. Was the viewer drawing boxes incorrectly?

Direct GPU inference, the web app's local `/predict` endpoint and the Wi-Fi
detector process produced identical predictions on four JPEGs. The black
control and one negative validation image produced no boxes. The orange control
produced a nearly full-frame box at 52.45%, and the positive example had a box
at 66.70%. The orange false positive was present in the detector output before
the viewer drew anything. These checks cover the prediction paths. The original
Pi test session was unavailable in the default Wi-Fi save folder.

## 2. Dataset integrity and bias

The [audit](dataset_audit.md) decoded 6,434 images. It found no invalid boxes,
unmatched files, identical decoded images or preparation groups spanning splits.
Every recorded source supplied only one outcome. All 1,500 negatives came from
Kvasir. All 4,934 positives came from PolypDB or base_segmented_images. Without
patient or video IDs, independence is unverified. A model could exploit source
cues. This audit cannot establish what features it actually learned.

## 3. Localization on the validation split

The 966 images contain 741 positives, 225 background images and 753 labeled
boxes. The held-out test split was excluded from prediction and threshold
selection. Each detection can match one unused target at intersection over
union of at least 0.50. A predicted box anywhere on a positive image counts
toward image recall. Localization requires an overlap match.

| Threshold | Positive images flagged | Images with a matched box | Box precision | Box recall | Solid colors flagged |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.25 | 735 / 741 | 673 / 741 | 82.04% | 89.77% | 4 / 8 |
| 0.40 | 726 / 741 | 655 / 741 | 86.81% | 87.38% | 2 / 8 |
| 0.50 | 708 / 741 | 638 / 741 | 88.54% | 85.13% | 2 / 8 |
| 0.65 | 663 / 741 | 608 / 741 | 91.03% | 80.88% | 0 / 8 |

At 0.25, **62 positive images had detections but no correctly matched box**.
Six more positive images had no detection. A total of 676 boxes matched, 148
predictions were unmatched and 77 targets were missed. The 225 validation
background images produced zero flags at this threshold. This limited negative
sample does not represent a diverse camera environment.

The threshold sweep used the same predictions collected at a confidence floor
of 0.01. Median per-image prediction time was 20.98 ms and the 95th percentile
was 29.36 ms on the laptop GPU. This excludes file decoding, Wi-Fi and camera
timing. The original test metrics and this validation sweep use different
splits and operating points. Neither measures the performance of a trained V2.

[Thresholds](../experiments/EXP_01_V1_baseline/thresholds.csv) ·
[Per-image cases](../experiments/EXP_01_V1_baseline/cases.csv) ·
[Per-source results](../experiments/EXP_01_V1_baseline/sources.csv) ·
[Model identity and raw controls](../experiments/EXP_01_V1_baseline/summary.json)

## 4. Matched lighting trials

The project's rendered 336-second video repeats three clips under 28 conditions.
At 10 sampled frames per second, V1 flagged 2,345 of 3,360 frames. Compare each
eight-second effect window to the same time span in its source reference.
The clean scene B window produced zero flags. Moving glare produced 62 of 80.
Combined shadow and glare produced 80 of 80. The frames are correlated and
unlabeled. These are trigger counts, so correctness remains unknown.

Across the full track, idealized replay sampled 3,212 frames with immediate
boosting and 3,128 when two consecutive hits were required to start a boost.
The two-hit policy saved only 84 captures here. Test it on reviewed short
events before considering a live change.

[All 28 comparisons](../experiments/EXP_02_threshold_analysis/illumination_trials.csv) ·
[Frame scores](../experiments/EXP_08_illumination_replay/scores.csv) ·
[Replay results](../experiments/EXP_08_illumination_replay/summary.json)

## 5. Next decision

Collect a fixed-rate reference session and repeat it with shadows, glare,
mixed lighting and motion. Keep complete sessions together. Review target
presence and location, especially large boxes on low-detail backgrounds.
Use independently reviewed medical labels for polyp training. Keep artificial
bench targets labeled separately. Do not infer cancer status from polyp boxes.

The V4 intake preview found no reviewed additions. The training commands
are prepared, and V1 remains unchanged. See the [workflow](../README.md).
