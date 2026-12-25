"""Run one or all held-out manual PWM test cases from the command line."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT.parents[2]))
from project_data_paths import image_path

from pwm_ai.inference import PwmPredictor  # noqa: E402


def evaluate_case(predictor: PwmPredictor, test_root: Path, row: dict[str, str]) -> dict[str, object]:
    prediction = predictor.predict(test_root / row["image"])
    expected_pwm = float(row["expected_pwm_percent"])
    pwm_error = prediction["target_pwm_percent"] - expected_pwm
    predicted_overexposed = int(prediction["overexposure_probability"] >= 0.5)
    predicted_invalid = int(prediction["invalid_frame_probability"] >= 0.5)
    overexposure_match = predicted_overexposed == int(row["expected_overexposed"])
    invalid_match = predicted_invalid == int(row["expected_invalid_frame"])
    automatic_pass = abs(pwm_error) <= 5.0 and overexposure_match and invalid_match
    return {
        "case_id": int(row["case_id"]),
        "condition": row["condition"],
        "resolution_tier": row["resolution_tier"],
        "image": row["image"],
        "expected_pwm_percent": expected_pwm,
        "predicted_pwm_percent": round(prediction["target_pwm_percent"], 4),
        "pwm_error_percent": round(pwm_error, 4),
        "expected_overexposed": int(row["expected_overexposed"]),
        "predicted_overexposed": predicted_overexposed,
        "overexposure_probability": round(prediction["overexposure_probability"], 6),
        "expected_invalid_frame": int(row["expected_invalid_frame"]),
        "predicted_invalid_frame": predicted_invalid,
        "invalid_frame_probability": round(prediction["invalid_frame_probability"], 6),
        "predicted_confidence": round(prediction["confidence"], 6),
        "automatic_pass": automatic_pass,
    }


def main(case_number: int | None, run_all: bool, test_root: Path, artifact_dir: Path) -> None:
    with (test_root / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = list(csv.DictReader(handle))
    predictor = PwmPredictor(artifact_dir)
    if run_all:
        results = [evaluate_case(predictor, test_root, row) for row in cases]
        output = test_root / "automatic_results.csv"
        with output.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(results[0]))
            writer.writeheader()
            writer.writerows(results)
        passed = sum(bool(result["automatic_pass"]) for result in results)
        print(json.dumps({"cases": len(results), "passed": passed, "failed": len(results) - passed, "results": str(output)}, indent=2))
        return

    selected = 1 if case_number is None else case_number
    if selected < 1 or selected > len(cases):
        raise SystemExit(f"--case must be between 1 and {len(cases)}")
    print(json.dumps(evaluate_case(predictor, test_root, cases[selected - 1]), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--case", type=int)
    group.add_argument("--all", action="store_true")
    parser.add_argument("--test-root", type=Path, default=image_path("PWM_AI_Model/trained_model/manual_test"))
    parser.add_argument("--artifacts", type=Path, default=PROJECT_ROOT / "artifacts" / "tiny_mlp_v1")
    args = parser.parse_args()
    main(args.case, args.all, args.test_root.resolve(), args.artifacts.resolve())

