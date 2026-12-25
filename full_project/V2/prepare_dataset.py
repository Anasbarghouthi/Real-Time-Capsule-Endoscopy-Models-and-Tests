"""Audit reviewed additions to polyp_v3. Only --build creates a new dataset."""

import argparse
import csv
import hashlib
import json
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

from PIL import Image

from V2.audit_dataset import read_boxes

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from project_data_paths import image_path

BASE = image_path("full_project/datasets/polyp_v3")
OUTPUT = image_path("full_project/datasets/polyp_v4")
REVIEWS = Path(__file__).parent / "data" / "reviews.csv"
SPLITS = ("train", "val", "test")
GROUPS = ("session_id", "patient_id", "video_id")
REQUIRED = ("image", "label", "source", "modality", "session_id", "split", "review", "reviewer")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path, columns):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = set(columns) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path} missing columns: {sorted(missing)}")
        for line, row in enumerate(reader, 2):
            if None in row or None in row.values():
                raise ValueError(f"{path}:{line} wrong number of fields")
            yield {k: v.strip() for k, v in row.items()}


def checked_review(row, folder):
    missing = [key for key in REQUIRED if not row[key]]
    if missing:
        raise ValueError(f"missing review fields: {missing}")
    if row["review"] not in ("positive", "negative"):
        raise ValueError("Only reviewed positive or negative samples can enter the dataset")
    image, label = (folder / row[key] for key in ("image", "label"))
    if image.suffix.lower() not in {".jpg", ".jpeg", ".png"} or label.suffix.lower() != ".txt":
        raise ValueError("Expected a JPEG/PNG image and a YOLO .txt label")
    boxes = read_boxes(label)
    if bool(boxes) != (row["review"] == "positive"):
        raise ValueError("Review disagrees with label. Positives need boxes, negatives an empty file")
    with Image.open(image, formats=["JPEG", "PNG"]) as original:
        rgb = original.convert("RGB")
    # Match the decoded pixel hash used by the existing polyp_v3 audit.
    pixels = hashlib.sha256(str(rgb.size).encode() + rgb.tobytes()).hexdigest()
    key = "v4_" + pixels[:24]
    split = row["split"]
    sample = {field: row.get(field, "") for field in (*REQUIRED, *GROUPS)}
    sample.update(id=key, status="accepted", group="session:" + row["session_id"],
                  patient_independence="unverified", box_count=len(boxes),
                  width=rgb.width, height=rgb.height, pixel_sha256=pixels,
                  file_sha256=digest(image), label_sha256=digest(label),
                  original_image=image.name, original_label=label.name,
                  image=f"images/{split}/{key}{image.suffix.lower()}",
                  label=f"labels/{split}/{key}.txt")
    return sample, image, label


def audit(base, reviews):
    manifest = base / "manifest.csv"
    fields = ("status", "id", "group", "image", "label", "split", "source",
              "box_count", "file_sha256", "pixel_sha256")
    originals = []
    groups, hashes = {}, {}

    def register(row):
        split = row["split"]
        if split not in SPLITS:
            raise ValueError("Each row needs an explicit train, val or test split")
        for key in (*GROUPS, "group"):
            value = row.get(key, "").casefold()
            if value and groups.setdefault((key, value), split) != split:
                raise ValueError(f"{key} {value} crosses splits")
        for key in ("file_sha256", "pixel_sha256"):
            value = row[key].lower()
            if len(value) != 64 or (key, value) in hashes:
                raise ValueError(f"Invalid or duplicate {key} matching {hashes.get((key, value))}")
            hashes[key, value] = row["id"]

    for row in read_rows(manifest, fields):
        if row["status"] != "accepted":
            continue
        for kind, path_key in (("images", "image"), ("labels", "label")):
            path = Path(row[path_key].replace("\\", "/"))
            if path.parent != Path(kind, row["split"]) or path.name in ("", ".."):
                raise ValueError(f"Unexpected polyp_v3 path: {path}")
            row[path_key] = path.as_posix()
        register(row)
        originals.append(row)
    if {row["split"] for row in originals} != set(SPLITS):
        raise ValueError("The base manifest must include all three splits")
    additions = []
    for line, review in enumerate(read_rows(reviews, REQUIRED), 2):
        try:
            sample = checked_review(review, reviews.parent)
            register(sample[0])
            additions.append(sample)
        except (OSError, ValueError) as error:
            raise ValueError(f"{reviews}:{line} {error}") from error
    return originals, additions


def summary(originals, additions):
    new = [item[0] for item in additions]
    rows = originals + new
    positives = sum(int(row["box_count"]) > 0 for row in rows)
    return {
        "dataset": "polyp_v4", "input_images": len(rows),
        "base_images": len(originals), "added_images": len(new),
        "splits": Counter(row["split"] for row in rows),
        "added_splits": {s: sum(r["split"] == s for r in new) for s in SPLITS},
        "added_sessions": {s: len({r["session_id"].casefold() for r in new if r["split"] == s})
                           for s in SPLITS},
        "positive_images": positives, "negative_images": len(rows) - positives,
        "sources": Counter(row["source"] for row in rows),
        "patient_independence": False,
    }


def build(base, output, originals, additions, *, include_masks=False, provenance=None):
    if not additions:
        raise ValueError("No reviewed additions. Nothing to build.")
    if output.exists() or output.is_relative_to(base):
        raise ValueError("Use a fresh output directory outside polyp_v3")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".v4-") as temp:
        stage = Path(temp) / "dataset"
        for split in SPLITS:
            for kind in ("images", "labels", "masks"):
                (stage / kind / split).mkdir(parents=True)
        rows = []
        base_files = [(r, base / r["image"], base / r["label"]) for r in originals]
        for row, image, label in base_files + additions:
            image_out, label_out = stage / row["image"], stage / row["label"]
            if image_out.exists() or label_out.exists():
                raise ValueError(f"Output name collision for {row['id']}")
            shutil.copyfile(image, image_out)
            shutil.copyfile(label, label_out)
            label_hash = digest(label_out)
            if (digest(image_out) != row["file_sha256"]
                    or row.get("label_sha256", label_hash) != label_hash
                    or len(read_boxes(label_out)) != int(row["box_count"])):
                raise ValueError(f"Input changed since audit: {row['id']}")
            rows.append(dict(row, label_sha256=label_hash))
        if (base / "masks").is_dir():
            shutil.copytree(base / "masks", stage / "masks", dirs_exist_ok=True)
        if include_masks:
            for row, image, _ in additions:
                if int(row["box_count"]):
                    mask_out = stage / "masks" / row["split"] / (row["id"] + ".png")
                    shutil.copyfile(image.with_suffix(".png"), mask_out)
        manifest = stage / "manifest.csv"
        with manifest.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=dict.fromkeys([*rows[0], *rows[-1]]))
            writer.writeheader()
            writer.writerows(rows)
        (stage / "data.yaml").write_text(
            "train: images/train\nval: images/val\ntest: images/test\nnames:\n  0: polyp\n",
            encoding="utf-8")
        report = summary(originals, additions)
        report["base_manifest_sha256"] = digest(base / "manifest.csv")
        report["manifest_sha256"] = digest(manifest)
        (stage / "reports").mkdir()
        if provenance is not None:
            (stage / "reports" / "provenance.json").write_text(
                json.dumps(provenance, indent=2), encoding="utf-8")
        (stage / "reports" / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviews", type=Path, default=REVIEWS, help="Manually reviewed CSV")
    parser.add_argument("--base", type=Path, default=BASE, help="Existing polyp_v3 folder")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Fresh polyp_v4 destination")
    parser.add_argument("--build", action="store_true", help="Materialize the audited dataset")
    args = parser.parse_args()
    try:
        base, output = args.base.resolve(), args.output.resolve()
        originals, additions = audit(base, args.reviews.resolve())
        print(json.dumps(summary(originals, additions), indent=2))
        if not additions:
            print("No reviewed additions yet. See V2/data/README.md and supply --reviews.")
        if args.build:
            build(base, output, originals, additions)
            print(f"Created {output}")
        else:
            print(f"Dry run only. No files written. Proposed destination: {output}")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
