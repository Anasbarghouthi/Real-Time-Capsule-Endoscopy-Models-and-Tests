"""Reusable inference helpers for the tiny PWM model."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch

from pwm_ai.features import FEATURE_NAMES, extract_features, read_image
from pwm_ai.model import decode_outputs


class PwmPredictor:
    def __init__(self, artifact_dir: Path) -> None:
        artifact_dir = artifact_dir.resolve()
        scaler = json.loads((artifact_dir / "feature_scaler.json").read_text(encoding="utf-8"))
        if scaler["feature_names"] != list(FEATURE_NAMES):
            raise RuntimeError("Feature schema does not match the trained model")
        self.mean = np.asarray(scaler["mean"], dtype=np.float32)
        self.std = np.asarray(scaler["std"], dtype=np.float32)
        self.model = torch.jit.load(str(artifact_dir / "tiny_pwm_model_scripted.pt"))
        self.model.eval()

    def predict(self, image_path: Path) -> dict[str, float]:
        features = extract_features(read_image(image_path.resolve()))
        normalized = (features - self.mean) / self.std
        with torch.no_grad():
            raw = self.model(torch.from_numpy(normalized).unsqueeze(0))
            pwm, overexposure, invalid, confidence = decode_outputs(raw)
        return {
            "target_pwm_percent": float(pwm[0]),
            "overexposure_probability": float(overexposure[0]),
            "invalid_frame_probability": float(invalid[0]),
            "confidence": float(confidence[0]),
        }


