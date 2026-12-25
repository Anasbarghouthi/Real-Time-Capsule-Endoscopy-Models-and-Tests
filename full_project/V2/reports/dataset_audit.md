# Dataset audit for polyp_v3

Read 6,434 accepted manifest rows and decoded 6,434 images. Found 0 integrity issues.

| Split | Polyp images | Background images | Boxes |
|---|---:|---:|---:|
| train | 3,457 | 1,050 | 3,509 |
| val | 741 | 225 | 753 |
| test | 736 | 225 | 743 |

## Sources and image quality

The last two columns report the 5th, 50th and 95th percentiles of each image's mean grayscale intensity and grayscale standard deviation on a 0–255 scale.

| Source | Polyp images | Background images | Brightness | Contrast |
|---|---:|---:|---|---|
| Kvasir | 0 | 1,500 | 78.32 / 104.34 / 147.98 | 43.8 / 57.41 / 69.55 |
| PolypDB | 3,934 | 0 | 54.8 / 87.35 / 123.05 | 48.42 / 61.64 / 75.79 |
| base_segmented_images | 1,000 | 0 | 74.41 / 97.6 / 117.54 | 44.84 / 60.02 / 72.03 |

Each source contributes only one label outcome. A detector could exploit source-specific cues. Collect both outcomes under matched acquisition conditions and evaluate them on separate recording sessions.

## Split integrity

- Repeated decoded images beyond the first copy — 0
- Similarity groups from the preparation manifest — 6,418
- Similarity groups observed in multiple splits — 0
- Patient IDs observed in multiple splits — 0
- Video IDs observed in multiple splits — 0
- Identical decoded images observed in multiple splits — 0
- Accepted rows missing patient IDs — 6,434
- Accepted rows missing video IDs — 6,434

Missing patient or video IDs prevent verification of independence. Similarity groups come from the existing manifest. Empty labels indicate absence of an annotated polyp. This audit checks file and annotation integrity only.
