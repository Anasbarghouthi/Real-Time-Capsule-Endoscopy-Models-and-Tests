"""Build a reproducible image-to-PWM control dataset.

The source images are never modified.  Each source image is assigned one controlled
optical condition and one resolution tier.  Labels contain measured image-quality
features and a conservative, rule-based PWM target that can later be replaced by
hardware-calibrated targets.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import shutil
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from project_data_paths import image_path

import cv2
import numpy as np


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
BASE_PWM_PERCENT = 50.0
PWM_MIN_PERCENT = 10.0
PWM_MAX_PERCENT = 90.0
TARGET_LUMA = 0.43
SEED = 20261031


@dataclass(frozen=True)
class Condition:
    name: str
    category: str


CONDITIONS = (
    Condition("black_frame", "extreme_dark"),
    Condition("very_dark", "underexposed"),
    Condition("dark", "underexposed"),
    Condition("slightly_dark", "underexposed"),
    Condition("nominal", "nominal"),
    Condition("slightly_bright", "overexposed"),
    Condition("bright", "overexposed"),
    Condition("severely_overexposed", "overexposed"),
    Condition("low_contrast_dark", "underexposed_low_contrast"),
    Condition("low_contrast_bright", "overexposed_low_contrast"),
    Condition("defocus_blur", "quality_degradation"),
    Condition("motion_blur", "quality_degradation"),
    Condition("sensor_noise", "quality_degradation"),
    Condition("compression_artifacts", "quality_degradation"),
    Condition("uneven_dark_edges", "nonuniform_illumination"),
    Condition("uneven_dark_center", "nonuniform_illumination"),
    Condition("specular_glare", "localized_overexposure"),
    Condition("red_color_cast", "color_degradation"),
)

RESOLUTION_TIERS = (
    ("very_low", 128),
    ("low", 224),
    ("medium", 384),
    ("high", 640),
)


def stable_seed(*parts: str) -> int:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def read_image(path: Path) -> np.ndarray | None:
    data = np.fromfile(path, dtype=np.uint8)
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def write_jpeg(path: Path, image: np.ndarray, quality: int = 92) -> None:
    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError(f"Could not encode {path}")
    encoded.tofile(path)


def adjust_exposure(image: np.ndarray, gain: float, offset: float = 0.0, gamma: float = 1.0) -> np.ndarray:
    work = image.astype(np.float32) / 255.0
    work = np.power(np.clip(work, 0.0, 1.0), gamma)
    return np.clip(work * gain + offset, 0.0, 1.0).astype(np.float32)


def apply_condition(image: np.ndarray, condition: str, rng: np.random.Generator) -> tuple[np.ndarray, dict[str, float]]:
    source = image.astype(np.float32) / 255.0
    params: dict[str, float] = {}

    if condition == "black_frame":
        output = adjust_exposure(image, 0.025, gamma=1.25)
        params = {"gain": 0.025, "gamma": 1.25}
    elif condition == "very_dark":
        output = adjust_exposure(image, 0.16, gamma=1.20)
        params = {"gain": 0.16, "gamma": 1.20}
    elif condition == "dark":
        output = adjust_exposure(image, 0.38, gamma=1.12)
        params = {"gain": 0.38, "gamma": 1.12}
    elif condition == "slightly_dark":
        output = adjust_exposure(image, 0.67, gamma=1.05)
        params = {"gain": 0.67, "gamma": 1.05}
    elif condition == "nominal":
        output = source
    elif condition == "slightly_bright":
        output = adjust_exposure(image, 1.20, offset=0.03, gamma=0.96)
        params = {"gain": 1.20, "offset": 0.03, "gamma": 0.96}
    elif condition == "bright":
        output = adjust_exposure(image, 1.65, offset=0.06, gamma=0.90)
        params = {"gain": 1.65, "offset": 0.06, "gamma": 0.90}
    elif condition == "severely_overexposed":
        output = adjust_exposure(image, 2.50, offset=0.14, gamma=0.80)
        params = {"gain": 2.50, "offset": 0.14, "gamma": 0.80}
    elif condition == "low_contrast_dark":
        gray_level = np.full_like(source, 0.16)
        output = np.clip(0.34 * source + 0.66 * gray_level, 0.0, 1.0)
        params = {"source_mix": 0.34, "gray_level": 0.16}
    elif condition == "low_contrast_bright":
        gray_level = np.full_like(source, 0.78)
        output = np.clip(0.30 * source + 0.70 * gray_level, 0.0, 1.0)
        params = {"source_mix": 0.30, "gray_level": 0.78}
    elif condition == "defocus_blur":
        output = cv2.GaussianBlur(source, (0, 0), sigmaX=4.0, sigmaY=4.0)
        params = {"sigma": 4.0}
    elif condition == "motion_blur":
        length = 17
        kernel = np.zeros((length, length), dtype=np.float32)
        kernel[length // 2, :] = 1.0 / length
        output = cv2.filter2D(source, -1, kernel)
        params = {"kernel_length": float(length)}
    elif condition == "sensor_noise":
        sigma = 0.085
        noise = rng.normal(0.0, sigma, source.shape).astype(np.float32)
        output = np.clip(source + noise, 0.0, 1.0)
        params = {"noise_sigma": sigma}
    elif condition == "compression_artifacts":
        small = cv2.resize(source, None, fx=0.45, fy=0.45, interpolation=cv2.INTER_AREA)
        ok, encoded = cv2.imencode(".jpg", (small * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 18])
        if not ok:
            raise RuntimeError("Could not create compression scenario")
        decoded = cv2.imdecode(encoded, cv2.IMREAD_COLOR).astype(np.float32) / 255.0
        output = cv2.resize(decoded, (image.shape[1], image.shape[0]), interpolation=cv2.INTER_LINEAR)
        params = {"jpeg_quality": 18.0, "pre_encode_scale": 0.45}
    elif condition in {"uneven_dark_edges", "uneven_dark_center"}:
        height, width = source.shape[:2]
        yy, xx = np.mgrid[-1:1:complex(height), -1:1:complex(width)]
        radius = np.sqrt(xx * xx + yy * yy)
        if condition == "uneven_dark_edges":
            mask = np.clip(1.0 - 0.72 * radius, 0.20, 1.0)
        else:
            mask = 0.30 + 0.70 * np.clip(radius, 0.0, 1.0)
        output = np.clip(source * mask[..., None], 0.0, 1.0)
        params = {"minimum_gain": float(mask.min())}
    elif condition == "specular_glare":
        height, width = source.shape[:2]
        yy, xx = np.mgrid[0:height, 0:width]
        cx = int(rng.uniform(0.30, 0.70) * width)
        cy = int(rng.uniform(0.30, 0.70) * height)
        sigma = 0.10 * min(width, height)
        spot = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2.0 * sigma * sigma))
        output = np.clip(source + 1.15 * spot[..., None], 0.0, 1.0)
        params = {"glare_x_fraction": cx / width, "glare_y_fraction": cy / height, "sigma_pixels": sigma}
    elif condition == "red_color_cast":
        output = source.copy()
        output[..., 2] = np.clip(output[..., 2] * 1.35 + 0.04, 0.0, 1.0)
        output[..., 0] *= 0.72
        params = {"red_gain": 1.35, "blue_gain": 0.72}
    else:
        raise ValueError(f"Unknown condition: {condition}")

    return (np.clip(output, 0.0, 1.0) * 255.0).astype(np.uint8), params


def resize_to_long_edge(image: np.ndarray, long_edge: int) -> np.ndarray:
    height, width = image.shape[:2]
    scale = long_edge / max(height, width)
    new_width = max(16, int(round(width * scale)))
    new_height = max(16, int(round(height * scale)))
    interpolation = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
    return cv2.resize(image, (new_width, new_height), interpolation=interpolation)


def sigmoid(value: float) -> float:
    return 1.0 / (1.0 + math.exp(-value))


def measure_and_label(image: np.ndarray, resolution_tier: str) -> dict[str, float | str | int]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    mean_luma = float(gray.mean())
    p05, p95 = (float(v) for v in np.percentile(gray, [5, 95]))
    contrast = float(gray.std())
    shadow_fraction = float(np.mean(gray <= 0.04))
    highlight_fraction = float(np.mean(gray >= 0.96))
    laplacian_variance = float(cv2.Laplacian((gray * 255).astype(np.uint8), cv2.CV_64F).var())

    exposure_score = math.exp(-((mean_luma - TARGET_LUMA) / 0.28) ** 2)
    clipping_penalty = min(1.0, 2.2 * (shadow_fraction + highlight_fraction))
    contrast_score = min(1.0, contrast / 0.20)
    sharpness_score = sigmoid((math.log1p(laplacian_variance) - 4.2) * 1.15)
    resolution_score = {"very_low": 0.55, "low": 0.72, "medium": 0.88, "high": 1.0}[resolution_tier]
    clearness = 100.0 * (
        0.34 * exposure_score * (1.0 - clipping_penalty)
        + 0.24 * contrast_score
        + 0.27 * sharpness_score
        + 0.15 * resolution_score
    )

    # PWM responds to exposure only. Resolution and blur affect confidence, not power.
    target_pwm = BASE_PWM_PERCENT + 92.0 * (TARGET_LUMA - mean_luma)
    guard_reason = "none"
    if highlight_fraction >= 0.12 or p95 >= 0.985:
        target_pwm = min(target_pwm, BASE_PWM_PERCENT - 22.0 - 35.0 * highlight_fraction)
        guard_reason = "strong_highlight_clipping"
    elif highlight_fraction >= 0.025 or p95 >= 0.94:
        target_pwm = min(target_pwm, BASE_PWM_PERCENT - 7.0)
        guard_reason = "highlight_protection"

    if mean_luma <= 0.035 and contrast <= 0.025:
        # A nearly black frame may be obstruction or sensor failure. Avoid commanding 100%.
        target_pwm = min(PWM_MAX_PERCENT, max(72.0, target_pwm))
        guard_reason = "black_frame_power_cap"

    target_pwm = float(np.clip(target_pwm, PWM_MIN_PERCENT, PWM_MAX_PERCENT))
    delta = target_pwm - BASE_PWM_PERCENT
    if delta >= 4.0:
        action = "increase"
    elif delta <= -4.0:
        action = "decrease"
    else:
        action = "hold"

    quality_confidence = 0.55 * sharpness_score + 0.25 * resolution_score + 0.20 * contrast_score
    if mean_luma <= 0.035 and contrast <= 0.025:
        quality_confidence *= 0.45

    height, width = image.shape[:2]
    return {
        "width": width,
        "height": height,
        "mean_luma": round(mean_luma, 6),
        "p05_luma": round(p05, 6),
        "p95_luma": round(p95, 6),
        "contrast_std": round(contrast, 6),
        "shadow_fraction": round(shadow_fraction, 6),
        "highlight_fraction": round(highlight_fraction, 6),
        "laplacian_variance": round(laplacian_variance, 4),
        "exposure_score": round(exposure_score, 6),
        "contrast_score": round(contrast_score, 6),
        "sharpness_score": round(sharpness_score, 6),
        "resolution_score": round(resolution_score, 6),
        "clearness_score_percent": round(float(np.clip(clearness, 0.0, 100.0)), 3),
        "base_pwm_percent": BASE_PWM_PERCENT,
        "target_pwm_percent": round(target_pwm, 3),
        "pwm_delta_percent": round(delta, 3),
        "pwm_action": action,
        "overexposure_guard": guard_reason,
        "label_confidence": round(float(np.clip(quality_confidence, 0.0, 1.0)), 6),
    }


def collect_source_images(source_root: Path) -> dict[str, list[Path]]:
    result: dict[str, list[Path]] = {}
    for split in ("train", "val", "test"):
        split_dir = source_root / split
        if not split_dir.is_dir():
            raise FileNotFoundError(f"Missing source split: {split_dir}")
        result[split] = sorted(path for path in split_dir.iterdir() if path.suffix.lower() in IMAGE_SUFFIXES)
        if not result[split]:
            raise RuntimeError(f"No source images found in {split_dir}")
    return result


def balanced_assignments(count: int, values: list[str], seed: int) -> list[str]:
    assignments = [values[index % len(values)] for index in range(count)]
    random.Random(seed).shuffle(assignments)
    return assignments


def create_contact_sheet(samples: dict[str, Path], output: Path) -> None:
    tile_width, tile_height = 240, 190
    preview_width, preview_height = 210, 142
    columns = 3
    rows = math.ceil(len(CONDITIONS) / columns)
    sheet = np.full((rows * tile_height, columns * tile_width, 3), 245, dtype=np.uint8)
    for index, condition in enumerate(CONDITIONS):
        path = samples.get(condition.name)
        if path is None:
            continue
        image = read_image(path)
        if image is None:
            continue
        height, width = image.shape[:2]
        scale = min(preview_width / width, preview_height / height)
        preview = cv2.resize(
            image,
            (max(1, int(round(width * scale))), max(1, int(round(height * scale)))),
            interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC,
        )
        y0 = (index // columns) * tile_height
        x0 = (index % columns) * tile_width
        py = y0 + 8 + (preview_height - preview.shape[0]) // 2
        px = x0 + (tile_width - preview.shape[1]) // 2
        sheet[py : py + preview.shape[0], px : px + preview.shape[1]] = preview
        cv2.putText(sheet, condition.name, (x0 + 8, y0 + 172), cv2.FONT_HERSHEY_SIMPLEX, 0.47, (20, 20, 20), 1, cv2.LINE_AA)
    write_jpeg(output, sheet, quality=94)


def write_readme(output_root: Path, source_root: Path, total: int, skipped: int) -> None:
    condition_lines = "\n".join(f"- `{item.name}` ({item.category})" for item in CONDITIONS)
    text = f"""# PWM image-quality control dataset v1

This generated dataset contains **{total:,} images** derived from the images in
`{source_root.as_posix()}`. Source images were not modified. {skipped} unreadable source images were skipped.

## Purpose

Train an image model to estimate exposure/quality and recommend an LED PWM duty cycle. The
current label policy assumes a nominal 50% duty cycle, a permitted range of 10-90%, and a
target mean luminance of {TARGET_LUMA:.2f}. These targets are synthetic engineering labels;
they must be calibrated with the real capsule camera, LED driver, thermal limits, tissue
phantom, and clinician-reviewed image-quality measurements before deployment.

## Layout

- `images/{{train,val,test}}`: generated JPEG images; source split membership is preserved.
- `manifest.csv`: one row per generated image, including features and PWM labels.
- `summary.json`: counts and label distributions.
- `contact_sheet.jpg`: one visual example of every condition.
- `generation_config.json`: exact settings needed to reproduce this version.

## Scenarios

{condition_lines}

Every condition is combined across four resolution tiers: 128, 224, 384, and 640 pixels on
the long edge. Assignment is deterministic and balanced separately inside train/val/test.

## Main labels

- `clearness_score_percent`: combined exposure, clipping, contrast, sharpness, and resolution score.
- `target_pwm_percent`: absolute recommended duty cycle.
- `pwm_delta_percent`: change relative to the 50% nominal setting.
- `pwm_action`: increase, decrease, or hold.
- `overexposure_guard`: reason an increase was limited or PWM was reduced.
- `label_confidence`: reduced for low-resolution, blurred, low-contrast, and black frames.

PWM is intentionally not inferred from clearness alone. Blur and low resolution cannot be
repaired by stronger LEDs, while excessive illumination can destroy detail through clipping.
The target therefore responds primarily to exposure, with explicit highlight protection.

## Leakage control

All variants inherit the existing source split. There is exactly one generated variant per
source image, so no transformed copy crosses from training into validation or test.
"""
    (output_root / "README.md").write_text(text, encoding="utf-8")


def build_dataset(source_root: Path, output_root: Path, seed: int, overwrite: bool) -> None:
    if output_root.exists():
        if not overwrite:
            raise FileExistsError(f"Output already exists: {output_root}. Pass --overwrite to rebuild.")
        shutil.rmtree(output_root)
    output_root.mkdir(parents=True)
    for split in ("train", "val", "test"):
        (output_root / "images" / split).mkdir(parents=True)

    sources = collect_source_images(source_root)
    rows: list[dict[str, object]] = []
    skipped: list[str] = []
    preview_samples: dict[str, Path] = {}
    condition_counts: Counter[str] = Counter()
    resolution_counts: Counter[str] = Counter()
    split_counts: Counter[str] = Counter()
    action_counts: Counter[str] = Counter()
    guard_counts: Counter[str] = Counter()
    metric_values: defaultdict[str, list[float]] = defaultdict(list)
    global_index = 0

    for split, paths in sources.items():
        condition_names = [item.name for item in CONDITIONS]
        condition_assignments = balanced_assignments(len(paths), condition_names, seed + stable_seed(split, "conditions"))
        resolution_names = [item[0] for item in RESOLUTION_TIERS]
        resolution_assignments = balanced_assignments(len(paths), resolution_names, seed + stable_seed(split, "resolutions"))
        resolution_edges = dict(RESOLUTION_TIERS)

        for source_path, condition, resolution_tier in zip(paths, condition_assignments, resolution_assignments):
            image = read_image(source_path)
            if image is None:
                skipped.append(str(source_path))
                continue
            original_height, original_width = image.shape[:2]
            rng = np.random.default_rng(seed + stable_seed(split, source_path.name, condition))
            transformed, transform_params = apply_condition(image, condition, rng)
            transformed = resize_to_long_edge(transformed, resolution_edges[resolution_tier])
            labels = measure_and_label(transformed, resolution_tier)

            image_id = f"pwm_{global_index:06d}"
            relative_image = Path("images") / split / f"{image_id}_{condition}_{resolution_tier}.jpg"
            output_path = output_root / relative_image
            write_jpeg(output_path, transformed)

            row: dict[str, object] = {
                "id": image_id,
                "split": split,
                "image": relative_image.as_posix(),
                "source_image": source_path.relative_to(source_root.parent).as_posix(),
                "source_filename": source_path.name,
                "condition": condition,
                "condition_category": next(item.category for item in CONDITIONS if item.name == condition),
                "resolution_tier": resolution_tier,
                "original_width": original_width,
                "original_height": original_height,
                "transform_parameters": json.dumps(transform_params, sort_keys=True, separators=(",", ":")),
                **labels,
            }
            rows.append(row)
            global_index += 1
            condition_counts[condition] += 1
            resolution_counts[resolution_tier] += 1
            split_counts[split] += 1
            action_counts[str(labels["pwm_action"])] += 1
            guard_counts[str(labels["overexposure_guard"])] += 1
            for key in ("clearness_score_percent", "target_pwm_percent", "mean_luma", "label_confidence"):
                metric_values[key].append(float(labels[key]))
            if split == "test" and condition not in preview_samples:
                preview_samples[condition] = output_path

    if not rows:
        raise RuntimeError("No dataset rows were generated")
    with (output_root / "manifest.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    config = {
        "dataset_version": "pwm_control_v1",
        "seed": seed,
        "source_root": source_root.as_posix(),
        "one_variant_per_source": True,
        "base_pwm_percent": BASE_PWM_PERCENT,
        "pwm_min_percent": PWM_MIN_PERCENT,
        "pwm_max_percent": PWM_MAX_PERCENT,
        "target_luma": TARGET_LUMA,
        "conditions": [item.__dict__ for item in CONDITIONS],
        "resolution_tiers_long_edge_pixels": dict(RESOLUTION_TIERS),
    }
    (output_root / "generation_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")

    summary = {
        "total_generated": len(rows),
        "skipped_unreadable": len(skipped),
        "split_counts": dict(sorted(split_counts.items())),
        "condition_counts": dict(sorted(condition_counts.items())),
        "resolution_counts": dict(sorted(resolution_counts.items())),
        "pwm_action_counts": dict(sorted(action_counts.items())),
        "overexposure_guard_counts": dict(sorted(guard_counts.items())),
        "metrics": {
            key: {
                "minimum": round(min(values), 6),
                "mean": round(float(np.mean(values)), 6),
                "maximum": round(max(values), 6),
            }
            for key, values in metric_values.items()
        },
        "skipped_files": skipped,
    }
    (output_root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    create_contact_sheet(preview_samples, output_root / "contact_sheet.jpg")
    write_readme(output_root, source_root, len(rows), len(skipped))

    print(json.dumps(summary, indent=2))


def parse_args() -> argparse.Namespace:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=image_path("PWM_AI_Model/trained_model/source_images"),
        help="Folder containing train/val/test image directories.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=image_path("PWM_AI_Model/trained_model/dataset"),
        help="Destination dataset directory.",
    )
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    build_dataset(arguments.source.resolve(), arguments.output.resolve(), arguments.seed, arguments.overwrite)
