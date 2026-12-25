"""Create one held-out manual case for every condition/resolution combination."""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT.parents[2]))
from project_data_paths import image_path


def build(dataset_root: Path, output_root: Path, overwrite: bool) -> None:
    if output_root.exists():
        if not overwrite:
            raise FileExistsError(f"{output_root} already exists; pass --overwrite to rebuild")
        shutil.rmtree(output_root)
    images_dir = output_root / "images"
    images_dir.mkdir(parents=True)

    with (dataset_root / "manifest.csv").open(encoding="utf-8", newline="") as handle:
        test_rows = [row for row in csv.DictReader(handle) if row["split"] == "test"]

    selected: dict[tuple[str, str], dict[str, str]] = {}
    for row in test_rows:
        selected.setdefault((row["condition"], row["resolution_tier"]), row)
    if len(selected) != 72:
        raise RuntimeError(f"Expected 72 condition/resolution pairs, found {len(selected)}")

    output_rows: list[dict[str, str | int]] = []
    for index, key in enumerate(sorted(selected), start=1):
        row = selected[key]
        suffix = Path(row["image"]).suffix.lower()
        filename = f"case_{index:03d}_{row['condition']}_{row['resolution_tier']}{suffix}"
        shutil.copy2(dataset_root / row["image"], images_dir / filename)
        guard = row["overexposure_guard"]
        output_rows.append(
            {
                "case_id": index,
                "condition": row["condition"],
                "resolution_tier": row["resolution_tier"],
                "image": f"images/{filename}",
                "source_dataset_image": row["image"],
                "expected_pwm_percent": row["target_pwm_percent"],
                "expected_action": row["pwm_action"],
                "expected_overexposed": int(guard in {"highlight_protection", "strong_highlight_clipping"}),
                "expected_invalid_frame": int(guard == "black_frame_power_cap"),
                "expected_confidence": row["label_confidence"],
                "clearness_score_percent": row["clearness_score_percent"],
                "mean_luma": row["mean_luma"],
                "overexposure_guard": guard,
            }
        )

    with (output_root / "cases.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output_rows[0]))
        writer.writeheader()
        writer.writerows(output_rows)

    readme = """# Manual PWM model test pack

This pack contains 72 images selected only from the held-out test split: one image for each of
18 optical conditions at each of four resolution tiers. None of these images were used to fit
the model weights.

## One-by-one graphical test

From `PWM_AI_Model` run:

```powershell
..\\..\\full_project\\.venv\\Scripts\\python.exe trained_model\\scripts\\manual_test_gui.py
```

Click **Run Model**, compare the expected and predicted results, then mark the case correct or
incorrect. Reviews are saved to `review_results.csv`.

## Command-line test

```powershell
..\\..\\full_project\\.venv\\Scripts\\python.exe trained_model\\scripts\\manual_test_runner.py --case 1
..\\..\\full_project\\.venv\\Scripts\\python.exe trained_model\\scripts\\manual_test_runner.py --all
```

An automatic pass means PWM error is at most 5 percentage points and both safety flags match.
It is only a software check against synthetic labels—not proof of safe capsule operation.
"""
    (output_root / "README.md").write_text(readme, encoding="utf-8")
    print(f"Created {len(output_rows)} manual cases in {output_root}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=image_path("PWM_AI_Model/trained_model/dataset"))
    parser.add_argument("--output", type=Path, default=image_path("PWM_AI_Model/trained_model/manual_test"))
    parser.add_argument("--overwrite", action="store_true")
    arguments = parser.parse_args()
    build(arguments.dataset.resolve(), arguments.output.resolve(), arguments.overwrite)

