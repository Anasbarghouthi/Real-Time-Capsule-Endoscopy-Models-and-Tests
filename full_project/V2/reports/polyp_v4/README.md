# polyp_v4 • first build

The shared dataset is at `Data/images/project_files/full_project/datasets/polyp_v4`.
The original V3 dataset, V1 application selection and weights were left in place.
No Pi recordings or model-generated labels have been added. No training was run.

| Split | V3 retained | Capsule positives added | Capsule backgrounds added | V4 total |
| --- | ---: | ---: | ---: | ---: |
| Training | 4,507 | 47 | 275 | 4,829 |
| Validation | 966 | 0 | 57 | 1,023 |
| Test | 961 | 0 | 60 | 1,021 |
| **Total** | **6,434** | **47** | **392** | **6,873** |

[Full dataset audit](dataset_audit.md) · [Pi capture plan](../../pi_capture/README.md)

## Sources and limitations

- [Kvasir-Capsule](https://datasets.simula.no/kvasir-capsule/) supplied the
  original JPEGs. The publisher identifies the images in Normal clean mucosa.
  Only this category supplied backgrounds. Empty labels mean no annotated
  target polyp. The review fields identify the published source of the labels.
  Cite [Smedsrud et al., Scientific Data (2021)](https://doi.org/10.1038/s41597-021-00920-z).
  Follow the publisher's research and educational use terms.
- [KvasirCapsule-SEG](https://datasets.simula.no/kvasir-capsule-seg/) supplied
  masks and boxes for the same 55 positive frames. Cite [Jha et al.,
  NanoNet (2021)](https://arxiv.org/abs/2104.11138).
  Count each original frame once. The mask at threshold 128 defines the box,
  checked against published coordinates within one pixel. Retain the original
  JPEG from the larger archive for both classes to avoid an encoding shortcut.
- [PolypGen](https://www.synapse.org/Synapse:syn26376615/wiki/613312) was
  excluded. The original download required additional access. No unofficial
  copies were used.

All 55 positive frames shared one video ID. That whole recording, including
its selected backgrounds, stays in training. This version can test background
triggers on unseen capsule videos. **Capsule polyp recall remains unverified.**
Acquire independent positive videos before assessing it. The previous V3 source
imbalance and missing patient IDs remain limitations. This is a polyp dataset,
with no verified malignancy labels.

## Selection and verification

The two ZIPs are in the shared `full_project/raw/kvasir_capsule` data folder.
The importer samples 400 frames across the 34,338 clean-mucosa frames in 37
videos, with 40 from the positive recording and 10 per other recording. It
assigns 25 whole videos to training, six to validation and six to testing.
The V3 similarity check found 23 close pairs involving new frames. It excluded
16 redundant examples, eight positives and eight backgrounds. No checked pairs
crossed splits. Exact file and decoded-pixel duplicates are rejected.

Every V3 image digest, split and original label digest matched the new copy.
All retained capsule masks are present. The dataset's `reports/provenance.json`
records the archive SHA-256 values, close pairs and excluded filenames.
The `manifest.csv` links each new ID to its original frame and video.

From full_project, preview the original selection with
`python -m V2.capsule.build` using the project environment. The optional
`--build` flag refuses an existing V4 directory. Audit the installed version
with `make audit DATASET=../../Data/images/project_files/full_project/datasets/polyp_v4`.

## Adding reviewed Pi data later

Use a new destination and explicitly select V4 as the base to preserve its
capsule examples. Example PowerShell commands from full_project follow.

```powershell
$data = '../../Data/images/project_files/full_project/datasets'
$reviews = '../../Data/images/project_files/full_project/intake/pi/reviews.csv'
& .\.venv\Scripts\python.exe -B -m V2.prepare_dataset --base "$data/polyp_v4" --reviews $reviews --output "$data/polyp_v4_pi01"
```

Inspect the preview first. Add `--build` to the same command for an approved
review list, then audit that version. Keep the original full clips for replay.
