from pathlib import Path

from V2.train import HERE, image_path

HOME = Path(__file__).resolve().parent
EXPERIMENTS = HERE / "experiments"
TRAINING = image_path("full_project/runs/training")
DATA = image_path("full_project/datasets/polyp_v4")
PARENT = "polyp_yolo26s_v2_fine_tune_20261220_054645_888555"
INITIAL = TRAINING / PARENT / "weights/best.pt"
V1_REPORT = EXPERIMENTS / "EXP_03_V1_on_polyp_v4"
V2_REPORT = EXPERIMENTS / PARENT / "validation"
BASE = dict(epochs=3, patience=0, imgsz=640, batch=8, device="0", workers=4,
            seed=42, deterministic=True, optimizer="AdamW", momentum=0.9,
            lr0=0.0001, lrf=0.1, warmup_epochs=0.25, warmup_bias_lr=0.0,
            weight_decay=0.0005, mosaic=0.5, close_mosaic=0, plots=False,
            save=True, val=True, split="val", exist_ok=False)
TRIALS = {
    "01_lr100": {},
    "02_lr025": {"lr0": 0.000025},
    "03_lr050": {"lr0": 0.00005},
    "04_lr200": {"lr0": 0.0002},
    "05_lr400": {"lr0": 0.0004},
    "06_freeze": {"freeze": 10},
    "07_no_mosaic": {"mosaic": 0.0},
    "08_rotate": {"degrees": 30.0},
    "09_brightness": {"hsv_v": 0.6},
    "10_box": {"box": 10.0},
}


def run_id(key):
    return "polyp_yolo26s_v2_s" + key
