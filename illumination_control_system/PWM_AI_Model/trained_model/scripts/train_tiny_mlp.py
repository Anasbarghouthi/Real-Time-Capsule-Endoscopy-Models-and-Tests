"""Train, evaluate, and export the TinyML PWM controller."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from copy import deepcopy
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from pwm_ai.features import FEATURE_NAMES  # noqa: E402
from pwm_ai.model import PWM_MAX, PWM_MIN, TinyPwmMlp, decode_outputs  # noqa: E402


SEED = 20261031


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)


def load_table(path: Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    grouped: dict[str, list[tuple[np.ndarray, np.ndarray]]] = {"train": [], "val": [], "test": []}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            features = np.asarray([float(row[name]) for name in FEATURE_NAMES], dtype=np.float32)
            targets = np.asarray(
                [
                    (float(row["target_pwm_percent"]) - PWM_MIN) / (PWM_MAX - PWM_MIN),
                    float(row["overexposed"]),
                    float(row["invalid_black_frame"]),
                    float(row["label_confidence"]),
                ],
                dtype=np.float32,
            )
            grouped[row["split"]].append((features, targets))

    output: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for split, items in grouped.items():
        output[split] = (np.stack([item[0] for item in items]), np.stack([item[1] for item in items]))
    return output


def make_loader(features: np.ndarray, targets: np.ndarray, batch_size: int, shuffle: bool) -> DataLoader:
    dataset = TensorDataset(torch.from_numpy(features), torch.from_numpy(targets))
    generator = torch.Generator().manual_seed(SEED)
    return DataLoader(dataset, batch_size=batch_size, shuffle=shuffle, generator=generator)


def multitask_loss(raw: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
    probabilities = torch.sigmoid(raw)
    pwm_loss = nn.functional.smooth_l1_loss(probabilities[:, 0], targets[:, 0], beta=0.03)
    overexposure_loss = nn.functional.binary_cross_entropy_with_logits(raw[:, 1], targets[:, 1])
    invalid_loss = nn.functional.binary_cross_entropy_with_logits(raw[:, 2], targets[:, 2])
    confidence_loss = nn.functional.smooth_l1_loss(probabilities[:, 3], targets[:, 3], beta=0.05)
    return pwm_loss + 0.30 * overexposure_loss + 0.25 * invalid_loss + 0.20 * confidence_loss


def binary_metrics(actual: np.ndarray, probability: np.ndarray) -> dict[str, float]:
    predicted = probability >= 0.5
    actual_bool = actual >= 0.5
    tp = int(np.sum(predicted & actual_bool))
    tn = int(np.sum(~predicted & ~actual_bool))
    fp = int(np.sum(predicted & ~actual_bool))
    fn = int(np.sum(~predicted & actual_bool))
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    return {
        "accuracy": (tp + tn) / max(1, len(actual)),
        "precision": precision,
        "recall": recall,
        "f1": 2.0 * precision * recall / max(1e-12, precision + recall),
        "true_positive": tp,
        "true_negative": tn,
        "false_positive": fp,
        "false_negative": fn,
    }


@torch.no_grad()
def evaluate(model: TinyPwmMlp, features: np.ndarray, targets: np.ndarray) -> dict[str, object]:
    model.eval()
    raw = model(torch.from_numpy(features))
    pwm, overexposure, invalid, confidence = decode_outputs(raw)
    expected_pwm = PWM_MIN + (PWM_MAX - PWM_MIN) * targets[:, 0]
    predicted_pwm = pwm.numpy()
    error = predicted_pwm - expected_pwm
    return {
        "samples": len(features),
        "pwm_mae_percent": float(np.mean(np.abs(error))),
        "pwm_rmse_percent": float(np.sqrt(np.mean(error * error))),
        "pwm_max_absolute_error_percent": float(np.max(np.abs(error))),
        "pwm_within_2_percent": float(np.mean(np.abs(error) <= 2.0)),
        "pwm_within_5_percent": float(np.mean(np.abs(error) <= 5.0)),
        "overexposure": binary_metrics(targets[:, 1], overexposure.numpy()),
        "invalid_black_frame": binary_metrics(targets[:, 2], invalid.numpy()),
        "confidence_mae": float(np.mean(np.abs(confidence.numpy() - targets[:, 3]))),
    }


def format_c_array(name: str, values: np.ndarray) -> str:
    flattened = values.reshape(-1)
    rows = []
    for start in range(0, len(flattened), 8):
        rows.append("    " + ", ".join(f"{float(value):.9g}f" for value in flattened[start : start + 8]))
    return f"static const float {name}[{len(flattened)}] = {{\n" + ",\n".join(rows) + "\n};\n"


def export_c_header(model: TinyPwmMlp, mean: np.ndarray, std: np.ndarray, output: Path) -> None:
    linear_layers = [module for module in model.network if isinstance(module, nn.Linear)]
    arrays = [
        format_c_array("PWM_FEATURE_MEAN", mean),
        format_c_array("PWM_FEATURE_STD", std),
    ]
    for index, layer in enumerate(linear_layers, start=1):
        arrays.append(format_c_array(f"PWM_LAYER{index}_WEIGHTS", layer.weight.detach().numpy()))
        arrays.append(format_c_array(f"PWM_LAYER{index}_BIAS", layer.bias.detach().numpy()))

    header = """// Auto-generated by train_tiny_mlp.py. Do not edit manually.
#ifndef PWM_TINY_MODEL_H
#define PWM_TINY_MODEL_H

#include <math.h>
#include <stddef.h>

#define PWM_FEATURE_COUNT 25
#define PWM_HIDDEN1_COUNT 32
#define PWM_HIDDEN2_COUNT 16

typedef struct {
    float target_pwm_percent;
    float overexposure_probability;
    float invalid_frame_probability;
    float confidence;
} PwmAiOutput;

""" + "\n".join(arrays) + """
static inline float pwm_sigmoid(float value) {
    if (value >= 0.0f) return 1.0f / (1.0f + expf(-value));
    const float exponential = expf(value);
    return exponential / (1.0f + exponential);
}

static inline PwmAiOutput pwm_model_predict(const float features[PWM_FEATURE_COUNT]) {
    float normalized[PWM_FEATURE_COUNT];
    float hidden1[PWM_HIDDEN1_COUNT];
    float hidden2[PWM_HIDDEN2_COUNT];
    float output[4];
    for (size_t i = 0; i < PWM_FEATURE_COUNT; ++i)
        normalized[i] = (features[i] - PWM_FEATURE_MEAN[i]) / PWM_FEATURE_STD[i];
    for (size_t row = 0; row < PWM_HIDDEN1_COUNT; ++row) {
        float sum = PWM_LAYER1_BIAS[row];
        for (size_t col = 0; col < PWM_FEATURE_COUNT; ++col)
            sum += PWM_LAYER1_WEIGHTS[row * PWM_FEATURE_COUNT + col] * normalized[col];
        hidden1[row] = sum > 0.0f ? sum : 0.0f;
    }
    for (size_t row = 0; row < PWM_HIDDEN2_COUNT; ++row) {
        float sum = PWM_LAYER2_BIAS[row];
        for (size_t col = 0; col < PWM_HIDDEN1_COUNT; ++col)
            sum += PWM_LAYER2_WEIGHTS[row * PWM_HIDDEN1_COUNT + col] * hidden1[col];
        hidden2[row] = sum > 0.0f ? sum : 0.0f;
    }
    for (size_t row = 0; row < 4; ++row) {
        float sum = PWM_LAYER3_BIAS[row];
        for (size_t col = 0; col < PWM_HIDDEN2_COUNT; ++col)
            sum += PWM_LAYER3_WEIGHTS[row * PWM_HIDDEN2_COUNT + col] * hidden2[col];
        output[row] = pwm_sigmoid(sum);
    }
    PwmAiOutput result = {10.0f + 80.0f * output[0], output[1], output[2], output[3]};
    return result;
}

#endif
"""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(header, encoding="utf-8")


def train(feature_table: Path, output_dir: Path, epochs: int, patience: int) -> None:
    seed_everything(SEED)
    splits = load_table(feature_table)
    train_x, train_y = splits["train"]
    mean = train_x.mean(axis=0).astype(np.float32)
    std = train_x.std(axis=0).astype(np.float32)
    std[std < 1e-6] = 1.0
    normalized = {split: ((x - mean) / std, y) for split, (x, y) in splits.items()}

    model = TinyPwmMlp(len(FEATURE_NAMES))
    parameter_count = sum(parameter.numel() for parameter in model.parameters())
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.003, weight_decay=1e-5)
    train_loader = make_loader(*normalized["train"], batch_size=128, shuffle=True)
    val_x, val_y = normalized["val"]

    best_state = deepcopy(model.state_dict())
    best_val_loss = math.inf
    epochs_without_improvement = 0
    history: list[dict[str, float | int]] = []
    for epoch in range(1, epochs + 1):
        model.train()
        total_loss = 0.0
        for batch_x, batch_y in train_loader:
            optimizer.zero_grad(set_to_none=True)
            loss = multitask_loss(model(batch_x), batch_y)
            loss.backward()
            optimizer.step()
            total_loss += float(loss.detach()) * len(batch_x)
        model.eval()
        with torch.no_grad():
            val_loss = float(multitask_loss(model(torch.from_numpy(val_x)), torch.from_numpy(val_y)))
        train_loss = total_loss / len(train_x)
        history.append({"epoch": epoch, "train_loss": train_loss, "val_loss": val_loss})
        if val_loss < best_val_loss - 1e-6:
            best_val_loss = val_loss
            best_state = deepcopy(model.state_dict())
            epochs_without_improvement = 0
        else:
            epochs_without_improvement += 1
        if epoch == 1 or epoch % 20 == 0:
            print(f"epoch={epoch:03d} train_loss={train_loss:.6f} val_loss={val_loss:.6f}")
        if epochs_without_improvement >= patience:
            print(f"Early stopping at epoch {epoch}")
            break

    model.load_state_dict(best_state)
    model.eval()
    output_dir.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), output_dir / "tiny_pwm_model_state.pt")
    scripted = torch.jit.script(model)
    scripted.save(str(output_dir / "tiny_pwm_model_scripted.pt"))
    scaler = {"feature_names": list(FEATURE_NAMES), "mean": mean.tolist(), "std": std.tolist()}
    (output_dir / "feature_scaler.json").write_text(json.dumps(scaler, indent=2), encoding="utf-8")
    metrics = {
        "model": "TinyPwmMlp-25x32x16x4",
        "parameters": parameter_count,
        "float32_parameter_bytes": parameter_count * 4,
        "estimated_int8_parameter_bytes": parameter_count,
        "best_validation_loss": best_val_loss,
        "epochs_completed": len(history),
        "splits": {split: evaluate(model, x, y) for split, (x, y) in normalized.items()},
        "limitations": [
            "Targets are synthetic labels, not hardware-calibrated measurements.",
            "Current PWM and previous-frame state are not present in dataset v1.",
            "The source images are conventional endoscopy, not confirmed capsule-endoscopy frames.",
        ],
    }
    (output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (output_dir / "training_history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    export_c_header(model, mean, std, output_dir / "firmware" / "pwm_tiny_model.h")
    print(json.dumps(metrics, indent=2))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=PROJECT_ROOT / "features" / "features.csv")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "artifacts" / "tiny_mlp_v1")
    parser.add_argument("--epochs", type=int, default=300)
    parser.add_argument("--patience", type=int, default=40)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    train(args.features.resolve(), args.output.resolve(), args.epochs, args.patience)

