"""Evaluate one explicit checkpoint on validation only. Never deploy or train."""
import argparse
import csv
import gzip
import io
import json
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from src.inference import CONFIDENCE, IMGSZ, load_detector, predict_image
from project_data_paths import image_path
from V1.verify import checkpoint, sha256
from V2.audit_dataset import read_boxes
from V2.metrics import match, measure

ROOT = Path(__file__).resolve().parent
COLORS = ("orange", "black", "white", "gray", "red", "pink", "blue", "green")


def validation(dataset):
    """Use the audited manifest instead of relying on filenames to infer ground truth."""
    with (dataset / "manifest.csv").open(encoding="utf-8-sig", newline="") as file:
        for item in csv.DictReader(file):
            if item["split"] != "val" or item["status"] != "accepted":
                continue
            image = Path(item["image"].replace("\\", "/"))
            label = Path(item["label"].replace("\\", "/"))
            if image.parent != Path("images/val") or label.parent != Path("labels/val"):
                raise ValueError(f"Unexpected validation path in {item['id']}")
            boxes = read_boxes(dataset / label)
            if image.stem != label.stem or len(boxes) != int(item["box_count"]):
                raise ValueError(f"Manifest mismatch in {item['id']}")
            yield item["id"], item["source"], dataset / image, boxes


def infer(model, image, device):
    start = time.perf_counter()
    result = predict_image(model, image, conf=0.01, device=device)
    boxes = result.boxes
    # Moving values to the CPU also waits for GPU prediction to complete.
    predictions = list(zip(boxes.conf.tolist(), boxes.xywhn.tolist(), strict=True))
    return predictions, (time.perf_counter() - start) * 1000


def score(model, dataset, device):
    predict_image(model, Image.new("RGB", (640, 480)), conf=0.01, device=device)
    rows = []
    for sample_id, source, path, truth in validation(dataset):
        with Image.open(path) as image:
            image.load()
            predictions, ms = infer(model, image, device)
        rows.append(dict(id=sample_id, source=source, file=path.name, truth=truth,
                         predictions=predictions, elapsed_ms=round(ms, 3)))
        if len(rows) % 200 == 0:
            print(f"Scored {len(rows)} validation images", flush=True)
    if not rows or len(rows) != sum(1 for p in (dataset / "images/val").iterdir()
                                    if p.suffix.lower() in {".jpg", ".png", ".jpeg", ".bmp", ".webp"}):
        raise ValueError("Manifest and validation folder sizes differ. Audit the dataset first.")
    controls = []
    for color in COLORS:
        buf = io.BytesIO()
        Image.new("RGB", (640, 480), color).save(buf, format="JPEG", quality=85)
        with Image.open(buf) as image:
            predictions, _ = infer(model, image, device)
        controls.append(dict(id=color, truth=[], predictions=predictions))
    return rows, controls


def write_csv(path, rows):
    with path.open("x", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def examples(rows):
    for row in rows:
        hits, extra, missed = match(row["truth"], row["predictions"], CONFIDENCE)
        yield dict(id=row["id"], source=row["source"], file=row["file"],
                   confidence=round(max((p[0] for p in row["predictions"]), default=0.0), 6),
                   targets=len(row["truth"]), matched=hits, extra=extra, missed=missed)


def save_results(folder, metadata, rows, controls):
    folder.mkdir(parents=True, exist_ok=False)
    with gzip.open(folder / "predictions.jsonl.gz", "wt", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row) + "\n")
    write_csv(folder / "cases.csv", list(examples(rows)))
    sweep = []
    for step in range(5, 100, 5):
        threshold = step / 100
        sweep.append(dict(**measure(rows, threshold),
                          controls_flagged=measure(controls, threshold)["fp"]))
    write_csv(folder / "thresholds.csv", sweep)
    sources = [dict(source=name, **measure([r for r in rows if r["source"] == name], CONFIDENCE))
               for name in sorted({r["source"] for r in rows})]
    write_csv(folder / "sources.csv", sources)
    delays = sorted(row["elapsed_ms"] for row in rows)
    report = dict(**metadata, operating_point=measure(rows, CONFIDENCE),
                  latency_ms=dict(median=round(statistics.median(delays), 2),
                                  p95=delays[math.ceil(.95 * len(delays))-1]),
                  controls=controls)
    (folder / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "controls"}, indent=2))
    print("Control positives:", [c["id"] for c in controls if measure([c], CONFIDENCE)["fp"]])
    print("Saved", folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=image_path("full_project/datasets/polyp_v3"))
    parser.add_argument("--weights", type=Path, help="Candidate checkpoint. Defaults to verified V1.")
    parser.add_argument("--output", type=Path, help="New experiment directory")
    parser.add_argument("--device", help="0 for GPU, cpu for CPU")
    args = parser.parse_args()
    created = datetime.now(timezone.utc)
    tag = "candidate" if args.weights else "v1_baseline"
    folder = args.output or ROOT / "experiments" / f"{tag}_{created:%Y%m%d_%H%M%S_%f}"
    if folder.exists():
        parser.error("Choose a new output directory to preserve existing results.")
    weights = args.weights or checkpoint()
    if not weights.is_file():
        parser.error("Missing checkpoint")
    import torch
    import ultralytics
    device = args.device or ("0" if torch.cuda.is_available() else "cpu")
    model = load_detector(weights)
    metadata = dict(created_utc=created.isoformat(), split="val", dataset=args.dataset.name,
                    manifest_sha256=sha256(args.dataset / "manifest.csv"), weights_sha256=sha256(weights),
                    model=weights.parents[1].name if weights.parent.name == "weights" else weights.name,
                    imgsz=IMGSZ, score_floor=0.01, iou_match=0.5, device=device,
                    torch=torch.__version__, ultralytics=ultralytics.__version__)
    rows, controls = score(model, args.dataset, device)
    save_results(folder, metadata, rows, controls)


if __name__ == "__main__":
    main()
