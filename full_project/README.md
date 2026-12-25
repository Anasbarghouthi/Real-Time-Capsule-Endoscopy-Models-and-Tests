# Polyp detection model

This folder contains the YOLO polyp detector, training tools and local web
interface. The web app uses V1. The [Wi-Fi receiver](../Raspberry_Pi_camera/comm_exps/WIFI/README.md)
defaults to V2.09. Both are research prototypes for polyp detection.

## Find a component

| Item | Purpose |
| --- | --- |
| [V1](V1/) | Verify the original checkpoint and inference pipeline |
| [V2](V2/README.md) | Dataset preparation, Pi capture and fine-tuning |
| [V2 comparison](V2/sweep/results/comparison.md) | Ten trials and both baselines |
| [`app/`](app/) | Start and stop the web interface on Windows |
| [`model_web_app.py`](model_web_app.py) | Loads the selected model and serves the interface |
| [`web_interface/`](web_interface/) | Browser pages for selecting images and viewing results |
| [`scripts/`](scripts/) | Prepare data, check it, train and evaluate the model |
| [`configs/`](configs/) | Training settings and the selected model path |
| [`docs/`](docs/) | Dataset sources, training results and other details |
| [`runs/`](runs/) | Existing model weights and run records |
| `datasets/` | Local dataset metadata; images are in the separate Data folder |
| `yolo26s.pt` | Pretrained starting model used for training |
| `run_all.ps1` | Run checks, train, evaluate and open the interface |
| `requirements.txt` | Python dependencies |
| `.venv/` | Local Python environment |

## Run the existing model

On Windows, open [`app/`](app/) and double-click **Start Model App.vbs**.
To stop it, double-click **Stop Model App.vbs**. The interface opens at
`http://127.0.0.1:8765`; its log is `runs/app.log`.

The selected model is
[`runs/training/polyp_yolo26s_v1/weights/best.pt`](runs/training/polyp_yolo26s_v1/weights/best.pt).
`best.pt` is the checkpoint selected during training; `last.pt` is the final
checkpoint. The app reads its choice from
[`configs/application_model.json`](configs/application_model.json).

## Data and training

V2 uses [polyp_v4](V2/reports/polyp_v4/README.md). Run `make audit-v4`
from this folder to verify its 6,873 images and labels.

The V1 dataset is in the sibling folder
`Data/images/project_files/full_project/datasets/polyp_v3/`. Its images remain
divided into `train`, `val` and `test`. New training and evaluation plots and
weights default to `Data/images/project_files/full_project/runs/`. The shared
location is controlled by [`../data_paths.json`](../data_paths.json); see
[`../DATA_LOCATIONS.md`](../DATA_LOCATIONS.md).

From PowerShell in `full_project`, check the dataset without training:

```powershell
& .\.venv\Scripts\python.exe scripts\train_yolo_model.py --check-only
```

For the individual preparation, training and evaluation commands, see
[`scripts/README.md`](scripts/README.md). The existing run's evaluation and
limitations are in [`docs/TRAINING_RESULTS.md`](docs/TRAINING_RESULTS.md).
