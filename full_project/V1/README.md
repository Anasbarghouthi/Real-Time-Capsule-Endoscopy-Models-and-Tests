# V1 reference

V1 remains the deployed YOLO26s polyp detector. This directory records its
identity without moving or duplicating the checkpoint. [profile.json](profile.json)
contains the SHA-256, the relative checkpoint path and the inference settings.
The web app and Wi-Fi worker still read [the active selector](../configs/application_model.json).

Run these commands from **full_project** in PowerShell.

| Command | Result |
| --- | --- |
| `make check` | Check the original checkpoint, deployment selection and automated tests |
| `make test-model` | Compare direct inference, the local HTTP endpoint and the Wi-Fi model worker on four JPEGs |
| `make app` | Start the selected web model on http://127.0.0.1:8765 |
| `make baseline` | Score the original V1 on validation in a new experiment folder |

The [existing launcher](../app/README.md) also works. The direct command below
explicitly chooses V1 for a single run even if a future deployment changes the selector.

```powershell
& .\.venv\Scripts\python.exe -B -m V1.verify
& .\.venv\Scripts\python.exe -B model_web_app.py --weights runs/training/polyp_yolo26s_v1/weights/best.pt --imgsz 640 --conf 0.25
```

The checksum verifies the file and cannot restore a lost checkpoint. Keep your
backup of the original weights. Historical held-out metrics remain in the
[training report](../docs/TRAINING_RESULTS.md). Keep comparisons with the
[new validation report](../V2/reports/first_milestone.md) separate by split.
