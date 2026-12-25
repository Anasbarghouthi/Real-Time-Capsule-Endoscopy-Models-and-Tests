# V1 performance on the expanded validation split

The original V1 checkpoint was scored on 1,023 validation frames, including
57 new backgrounds from six capsule videos. Training and test frames were
excluded. All 741 labeled positive validation images come from conventional
endoscopy. Capsule sensitivity cannot be estimated from this split.

| Threshold | Capsule backgrounds flagged | Old backgrounds flagged | Positive images missed | Box recall |
| ---: | ---: | ---: | ---: | ---: |
| 0.25 | 56 / 57 | 0 / 225 | 6 / 741 | 89.77% |
| 0.50 | 46 / 57 | 0 / 225 | 33 / 741 | 85.13% |
| 0.65 | 38 / 57 | 0 / 225 | 78 / 741 | 80.88% |

These numbers count frames from a small set of related recordings. They do
not establish performance on patients or on the Raspberry Pi camera.
The original deployment stays at 0.25. For the next candidate, compare
capsule background errors separately from conventional-image localization,
using this exact validation manifest. Keep Pi sessions 4 and 5 independent.

[Scores by source](sources.csv) · [Confidence sweep](thresholds.csv) ·
[Frame-level predictions](cases.csv) · [Checkpoint and manifest identity](summary.json)

The capsule frames come from [Kvasir-Capsule, Smedsrud et al. (2021)](https://doi.org/10.1038/s41597-021-00920-z).
