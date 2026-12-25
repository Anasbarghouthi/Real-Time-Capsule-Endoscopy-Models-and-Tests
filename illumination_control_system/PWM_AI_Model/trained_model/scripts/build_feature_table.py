"""Extract MCU-computable features from every generated dataset image."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT.parents[2]))
from project_data_paths import image_path

from pwm_ai.features import FEATURE_NAMES, extract_features, read_image  # noqa: E402


def build_feature_table(dataset_root: Path, output: Path) -> None:
    manifest_path = dataset_root / "manifest.csv"
    with manifest_path.open(encoding="utf-8", newline="") as handle:
        manifest_rows = list(csv.DictReader(handle))

    output.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "id",
        "split",
        "image",
        *FEATURE_NAMES,
        "target_pwm_percent",
        "overexposed",
        "invalid_black_frame",
        "label_confidence",
    ]
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for index, row in enumerate(manifest_rows, start=1):
            image = read_image(dataset_root / row["image"])
            values = extract_features(image)
            guard = row["overexposure_guard"]
            output_row: dict[str, str | int | float] = {
                "id": row["id"],
                "split": row["split"],
                "image": row["image"],
                "target_pwm_percent": row["target_pwm_percent"],
                "overexposed": int(guard in {"highlight_protection", "strong_highlight_clipping"}),
                "invalid_black_frame": int(guard == "black_frame_power_cap"),
                "label_confidence": row["label_confidence"],
            }
            output_row.update({name: float(value) for name, value in zip(FEATURE_NAMES, values)})
            writer.writerow(output_row)
            if index % 1000 == 0:
                print(f"Extracted {index}/{len(manifest_rows)} images")
    print(f"Wrote {len(manifest_rows)} rows to {output}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=image_path("PWM_AI_Model/trained_model/dataset"))
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "features" / "features.csv")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    build_feature_table(args.dataset.resolve(), args.output.resolve())

