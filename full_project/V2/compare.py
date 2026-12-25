"""Compare validation experiments only when their datasets and metrics match."""
import argparse
import json
from pathlib import Path

FIELDS = ("split", "manifest_sha256", "imgsz", "score_floor", "iou_match")
METRICS = ("box_precision", "box_recall", "localized_recall", "precision",
           "recall", "specificity", "fpr", "f1")


def compare(left, right):
    different = [k for k in FIELDS if left[k] != right[k]]
    if different or left["split"] != "val":
        raise ValueError(f"Rescore both models on the same validation data and settings. Check {different}")
    a, b = left["operating_point"], right["operating_point"]
    if (a["threshold"], a["images"]) != (b["threshold"], b["images"]):
        raise ValueError("Use the same operating threshold and image count")
    print("Validation percentages at confidence", a["threshold"])
    print(f"{'Measure':<22}{'Baseline':>11}{'Candidate':>12}{'Change (pp)':>15}")
    for key in METRICS:
        if a[key] is None or b[key] is None:
            print(f"{key:<22} Insufficient examples")
        else:
            print(f"{key:<22}{a[key]:>11.2f}{b[key]:>12.2f}{b[key]-a[key]:>+15.2f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        reports = [json.loads((folder / "summary.json").read_text(encoding="utf-8"))
                   for folder in (args.baseline, args.candidate)]
        compare(*reports)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
