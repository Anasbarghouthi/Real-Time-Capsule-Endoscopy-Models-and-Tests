"""Run the trained tiny PWM model on one image."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT.parents[2]))
from project_data_paths import resolve_image_input

from pwm_ai.features import FEATURE_NAMES, extract_features, read_image  # noqa: E402
from pwm_ai.model import decode_outputs  # noqa: E402


def main(image_path: Path, artifact_dir: Path) -> None:
    scaler = json.loads((artifact_dir / "feature_scaler.json").read_text(encoding="utf-8"))
    if scaler["feature_names"] != list(FEATURE_NAMES):
        raise RuntimeError("Feature schema does not match the trained model")
    features = extract_features(read_image(image_path))
    normalized = (features - np.asarray(scaler["mean"], dtype=np.float32)) / np.asarray(
        scaler["std"], dtype=np.float32
    )
    model = torch.jit.load(str(artifact_dir / "tiny_pwm_model_scripted.pt"))
    with torch.no_grad():
        raw = model(torch.from_numpy(normalized).unsqueeze(0))
        pwm, overexposure, invalid, confidence = decode_outputs(raw)
    result = {
        "image": str(image_path),
        "target_pwm_percent": round(float(pwm[0]), 3),
        "overexposure_probability": round(float(overexposure[0]), 6),
        "invalid_frame_probability": round(float(invalid[0]), 6),
        "confidence": round(float(confidence[0]), 6),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--artifacts", type=Path, default=PROJECT_ROOT / "artifacts" / "tiny_mlp_v1")
    arguments = parser.parse_args()
    main(resolve_image_input(arguments.image), arguments.artifacts.resolve())

