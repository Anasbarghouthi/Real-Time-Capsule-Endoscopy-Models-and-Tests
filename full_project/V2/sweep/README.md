# Ten V2 fine-tuning experiments

Run commands from `full_project` in PowerShell. Use `make status` to check
the latest recorded epoch. Use `make sweep-report` to compare all fully
validated trials so far. Both commands are read-only.

## Design

All ten trials start independently from the best weights of
`polyp_yolo26s_v2_fine_tune_20261220_054645_888555`. The original optimizer
selected AdamW at 0.002. These trials set AdamW and the learning rate explicitly.
Each trains for three full passes over the 4,829 polyp_v4 training images
with batch size 8, image size 640 and seed 42. This short comparison explores
early training behavior. It does not establish a globally optimal schedule.

Trial 01 is the reference. Trials 02 to 05 vary only the starting learning
rate. Trials 06 to 10 each change one other parameter from 01. They explore
freezing the first ten layers, disabling mosaic, rotating images, varying
brightness and increasing the box loss weight. The short schedule uses a
quarter epoch of warmup, zero initial bias learning rate and a linear decay.
See [plan.py](plan.py) for the exact settings.

## Files and selection

Each version has the same unique name in two project locations.

- `Data/images/project_files/full_project/runs/training/<name>/` contains
  the training configuration, epoch history, `weights/best.pt` and `weights/last.pt`.
- `full_project/V2/experiments/<name>/` contains the input hashes, logs,
  checkpoint identity and separate validation predictions and reports.

The training library chooses each run's best checkpoint. Each is scored
on the same 1,023 validation frames at confidence 0.25 and IoU 0.50 as V1
and the original V2. A model qualifies if it misses at most eight positive
frames and flags at most nine backgrounds. The ranking averages image
specificity, box precision and localized recall. The original V2 remains
eligible if no variant beats it. Small validation changes need independent
confirmation. The capsule validation subset has 57 background frames and
no positive frames. The held-out test split remains reserved.

After all ten trials succeed, see the [interactive comparison](results/comparison.html),
[comparison.md](results/comparison.md),
[comparison.csv](results/comparison.csv) and [selected.json](results/selected.json).
The interactive view reads the saved predictions at 19 confidence settings.
It works offline and leaves the original selection at confidence 0.25 intact.
The recommendation does not change the application's active weights.

## Queue and recovery

```powershell
& .\.venv\Scripts\python.exe -B -m V2.sweep.run
```

This previews the settings. Add `--execute` to run the Windows queue. It
uses a file lock, checks the input hashes, skips completed versions and
refuses to replace an incomplete training folder. If interrupted during
training, preserve the partial folder and inspect its log before recovery.
The selection can be generated separately with
`& .\.venv\Scripts\python.exe -B -m V2.sweep.report --final` after all ten
validation summaries are available.
