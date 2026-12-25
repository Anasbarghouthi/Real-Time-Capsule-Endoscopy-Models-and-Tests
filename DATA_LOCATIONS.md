# Data locations

The project reads its common data root from `data_paths.json`. Its current
value, `../Data`, points to the `Data` folder next to the project folder.

- `Data/images/project_files/` contains project images, with their former
  project-relative directories retained.
- `Data/Videos/SubVideos/` contains the three endoscopy source videos.
- `Data/Videos/Tests/` contains the illumination test video.
- `Data/Videos/project_files/` contains any other videos migrated from the
  project, preserving their former project-relative directories.

The detector datasets live under `Data/images/project_files/full_project/datasets/`.
V1 uses `polyp_v3` and the V2 experiments use `polyp_v4`. Each dataset's
`images/train`, `images/val`, `images/test`, corresponding labels, masks,
and manifest remain together. Its `data.yaml` uses paths relative to its own
folder and can be used directly with YOLO.

Change `data_root` in `data_paths.json` if the whole Data folder is moved.
Run `python full_project/scripts/train_yolo_model.py --check-only` to check
V1 data and its labels. Run `make -C full_project audit-v4` for V2.

## Checkpoints

- The web app selects `full_project/runs/training/polyp_yolo26s_v1/weights/best.pt`
  inside this repository.
- Wi-Fi defaults to `Data/images/project_files/full_project/runs/training/polyp_yolo26s_v2_s09_brightness/weights/best.pt`
  in the sibling directory. Select V1 in the receiver to use the original file.
- The [experiment records](full_project/V2/experiments/) retain the hashes
  and settings. Keep these with the project when moving to another machine.

New YOLO training and evaluation runs default to
`Data/images/project_files/full_project/runs/`. Ultralytics stores plots,
weights and other run files together in those folders. The evaluation script
looks for weights in both the new and previous run folders. Explicit command
line paths and files selected in a file dialog continue to be honored.
The `full_project/run_all.ps1` launcher also uses these Data folders. Uploaded
web-app images are processed in memory and are not saved as temporary files.

CapCut stores its own video paths inside project 1211. If the Data folder moves
again, close CapCut, update `data_paths.json`, and run
`python repair_capcut_paths.py` to update that project's video links. The
repair saves a backup before changing the project.

## Previous migration

The [migration archive](migration_archive/README.md) holds both scripts,
`media_migration_manifest.json`, `media_migration_removed.jsonl` and
`capcut_backups/`. These records describe the move at the time it ran.
