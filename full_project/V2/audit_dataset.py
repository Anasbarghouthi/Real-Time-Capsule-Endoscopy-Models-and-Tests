"""Read-only audit of a prepared YOLO polyp dataset with a preparation manifest."""

import argparse
import csv
import hashlib
import io
import json
import math
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageStat

HERE = Path(__file__).resolve().parent
SPLITS = ("train", "val", "test")
IMAGES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def read_boxes(path):
    """Only an explicitly empty label file counts as a background image."""
    boxes = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        values = line.split()
        if len(values) != 5 or values[0] != "0":
            raise ValueError(f"invalid class or column count on line {number}")
        x, y, w, h = map(float, values[1:])
        if not (0 < w <= 1 and 0 < h <= 1 and
                w / 2 - 1e-5 <= x <= 1 - w / 2 + 1e-5 and
                h / 2 - 1e-5 <= y <= 1 - h / 2 + 1e-5):
            raise ValueError(f"invalid normalized coordinates on line {number}")
        boxes.append((x, y, w, h))
    if len(boxes) != len(set(boxes)):
        raise ValueError("duplicate boxes")
    return boxes


def inspect_sample(root, row):
    issues = []
    result = {"issues": issues}
    try:
        label = root / row["label"]
        boxes = read_boxes(label)
        if row.get("label_sha256") and hashlib.sha256(label.read_bytes()).hexdigest() != row["label_sha256"]:
            issues.append("label hash differs from manifest")
        if len(boxes) != int(row["box_count"]):
            issues.append("box count differs from manifest")
        result["boxes"] = len(boxes)
    except (ValueError, OSError) as exc:
        issues.append(f"label error ({exc})")
    try:
        raw = (root / row["image"]).read_bytes()
        file_hash = hashlib.sha256(raw).hexdigest()
        if row.get("file_sha256") and row["file_sha256"] != file_hash:
            issues.append("file hash differs from manifest")
        with Image.open(io.BytesIO(raw)) as original:
            rgb = original.convert("RGB")
        # Match the size-prefixed RGB hash in scripts/prepare_training_dataset.py.
        pixel_hash = hashlib.sha256(str(rgb.size).encode())
        pixel_hash.update(rgb.tobytes())
        result["pixels"] = pixel_hash.hexdigest()
        if row.get("pixel_sha256") and result["pixels"] != row["pixel_sha256"]:
            issues.append("pixel hash differs from manifest")
        if row.get("width") and row.get("height") and rgb.size != (int(row["width"]), int(row["height"])):
            issues.append("dimensions differ from manifest")
        stats = ImageStat.Stat(rgb.convert("L"))
        result.update(brightness=stats.mean[0], contrast=stats.stddev[0])
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        issues.append(f"image error ({exc})")
    return result


def distribution(values):
    """Nearest-rank percentiles of per-image values on the 0–255 scale."""
    data = sorted(values)
    return {f"p{p}": round(data[math.ceil(len(data) * p / 100) - 1], 2)
            for p in (5, 50, 95)} if data else {}


def audit(root):
    manifest = (root / "manifest.csv").read_bytes()
    reader = csv.DictReader(io.StringIO(manifest.decode("utf-8-sig")))
    required = {"id", "status", "source", "split", "image", "label", "group", "box_count"}
    missing = required.difference(reader.fieldnames or ())
    if missing:
        raise ValueError(f"missing manifest columns {sorted(missing)}")
    rows = []
    for line, row in enumerate(reader, 2):
        if None in row or None in row.values():
            raise ValueError(f"wrong number of fields on manifest line {line}")
        if row["status"] == "accepted":
            rows.append(row)
    issues = []
    expected = set()
    ids = set()
    valid = []
    identity_fields = ["group", "patient_id", "video_id"]
    if "session_id" in reader.fieldnames:
        identity_fields.append("session_id")
    groups = {field: defaultdict(set) for field in [*identity_fields, "pixels"]}
    for row in rows:
        key, split = row["id"], row["split"]
        if not key or key in ids:
            issues.append(f"{key} missing or repeated ID")
        ids.add(key)
        if not row["group"] or not row["source"]:
            issues.append(f"{key} missing group or source")
        image = Path(row["image"].replace("\\", "/"))
        label = Path(row["label"].replace("\\", "/"))
        if (split not in SPLITS or image.parent != Path("images") / split or
                image.suffix.lower() not in IMAGES or label != Path("labels") / split / (image.stem + ".txt")):
            issues.append(f"{key} invalid image/label path or split")
            continue
        if image in expected or label in expected:
            issues.append(f"{key} repeated image or label path")
        expected.update((image, label))
        row.update(image=image, label=label)
        valid.append(row)
        for field in identity_fields:
            if row.get(field):
                groups[field][row[field].casefold()].add(split)

    for split in SPLITS:
        for kind, extensions in (("images", IMAGES), ("labels", {".txt"})):
            directory = root / kind / split
            if not directory.is_dir():
                issues.append(f"missing {kind}/{split}")
                continue
            for path in sorted(directory.rglob("*")):
                if path.suffix.lower() in extensions and path.relative_to(root) not in expected:
                    issues.append(f"unlisted {path.relative_to(root).as_posix()}")

    splits = {s: dict(positive=0, negative=0, boxes=0) for s in SPLITS}
    sources = defaultdict(Counter)
    source_groups = defaultdict(Counter)
    metrics = defaultdict(lambda: defaultdict(list))
    pixels = Counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row, result in zip(valid, pool.map(lambda r: inspect_sample(root, r), valid)):
            source, split = row["source"], row["split"]
            issues.extend(f"{row['id']} {message}" for message in result["issues"])
            if "pixels" in result:
                pixels[result["pixels"]] += 1
                groups["pixels"][result["pixels"]].add(split)
            if "brightness" in result:
                for feature in ("brightness", "contrast"):
                    metrics[source][feature].append(result[feature])
            if "boxes" in result:
                outcome = "positive" if result["boxes"] else "negative"
                splits[split][outcome] += 1
                splits[split]["boxes"] += result["boxes"]
                sources[source][outcome] += 1
                sources[source][f"{split}_{outcome}"] += 1
                if row.get("source_group"):
                    source_groups[source][row["source_group"]] += 1
    for split, counts in splits.items():
        if counts["positive"] + counts["negative"] == 0:
            issues.append(f"{split} has no readable labels")
    duplicates = sum(n - 1 for n in pixels.values())
    if duplicates:
        issues.append(f"{duplicates} repeated decoded images")
    crossings = {field: sum(len(parts) > 1 for parts in mapping.values())
                 for field, mapping in groups.items()}
    issues.extend(f"{n} {field} values cross splits" for field, n in crossings.items() if n)
    return {
        "dataset": root.name,
        "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
        "accepted": len(rows),
        "decoded": sum(pixels.values()),
        "splits": splits,
        "sources": dict(sources),
        "source_groups": dict(source_groups),
        "source_predicts_label": bool(sources) and all(not c["positive"] or not c["negative"]
                                                       for c in sources.values()),
        "quality": {source: {k: distribution(v) for k, v in measures.items()}
                    for source, measures in metrics.items()},
        "missing_ids": {field: sum(not row.get(field) for row in rows)
                        for field in ("patient_id", "video_id")},
        "similarity_groups": len(groups["group"]),
        "duplicate_images": duplicates,
        "cross_split_groups": crossings,
        "issues": issues,
    }


def markdown(data):
    lines = [f"# Dataset audit for {data['dataset']}", "",
             f"Read {data['accepted']:,} accepted manifest rows and decoded {data['decoded']:,} images. "
             f"Found {len(data['issues']):,} integrity issues.", "",
             "| Split | Polyp images | Background images | Boxes |", "|---|---:|---:|---:|"]
    for split, c in data["splits"].items():
        lines.append(f"| {split} | {c['positive']:,} | {c['negative']:,} | {c['boxes']:,} |")
    lines += ["", "## Sources and image quality", "",
              "The last two columns report the 5th, 50th and 95th percentiles of each image's "
              "mean grayscale intensity and grayscale standard deviation on a 0–255 scale.", "",
              "| Source | Polyp images | Background images | Brightness | Contrast |",
              "|---|---:|---:|---|---|"]
    for source, c in sorted(data["sources"].items()):
        quality = data["quality"].get(source, {})
        scores = [" / ".join(map(str, quality.get(key, {}).values())) or "—"
                  for key in ("brightness", "contrast")]
        lines.append(f"| {source} | {c['positive']:,} | {c['negative']:,} | {scores[0]} | {scores[1]} |")
    if data["source_predicts_label"]:
        lines += ["", "Each source contributes only one label outcome. A detector could exploit "
                  "source-specific cues. Collect both outcomes under matched acquisition conditions "
                  "and evaluate them on separate recording sessions."]
    lines += ["", "## Split integrity", "",
              f"- Repeated decoded images beyond the first copy — {data['duplicate_images']:,}",
              f"- Similarity groups from the preparation manifest — {data['similarity_groups']:,}"]
    names = {"group": "Similarity groups", "patient_id": "Patient IDs", "video_id": "Video IDs",
             "session_id": "Session IDs", "pixels": "Identical decoded images"}
    for field, count in data["cross_split_groups"].items():
        lines.append(f"- {names[field]} observed in multiple splits — {count:,}")
    for field, count in data["missing_ids"].items():
        lines.append(f"- Accepted rows missing {field.split('_')[0]} IDs — {count:,}")
    lines += ["", "Missing patient or video IDs prevent verification of independence. Similarity "
              "groups come from the existing manifest. Empty labels indicate absence of an annotated "
              "polyp. This audit checks file and annotation integrity only."]
    if data["issues"]:
        lines += ["", "## First 20 integrity issues", ""] + [f"- {s}" for s in data["issues"][:20]]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--dataset", type=Path, help="Prepared dataset directory containing manifest.csv")
    source.add_argument("--v4", action="store_true", help="Audit the shared capsule dataset")
    args = parser.parse_args()
    if args.dataset is None:
        sys.path.insert(0, str(HERE.parents[1]))
        from project_data_paths import image_path
        args.dataset = image_path("full_project/datasets/" + ("polyp_v4" if args.v4 else "polyp_v3"))
    result = audit(args.dataset.resolve())
    reports = HERE / "reports"
    if result["dataset"] != "polyp_v3":
        reports = reports / result["dataset"]
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "dataset_audit.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (reports / "dataset_audit.md").write_text(markdown(result), encoding="utf-8")
    print(f"{result['decoded']} decoded, {len(result['issues'])} issues. Reports in {reports}")
    return int(bool(result["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
