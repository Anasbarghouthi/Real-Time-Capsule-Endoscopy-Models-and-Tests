"""Prepare public Kvasir-Capsule examples. Use --build to publish a fresh V4."""
import argparse
import csv
from collections import defaultdict
import hashlib
import io
import json
from pathlib import Path
import random
import re
import tarfile
import tempfile
import zipfile

from PIL import Image, ImageChops, ImageOps, ImageStat

from V2 import prepare_dataset as prep

RAW = prep.image_path("full_project/raw/kvasir_capsule")
ARCHIVES = {
    "kvasir-capsule-labeled-images.zip": "f8fcaee9e45d58c76a1e156259cbdab946b67974ba93a0bfe4dbe9c69a81e9d6",
    "kvasir-capsule-seg.zip": "e692febd4ce6c4fabca755b6b38b6f5092e33c20a41d245360d28980ba6edfad",
}
SEG = "KvasirCapsule-SEG/"
POSITIVE_VIDEO = "131368cc17e44240"


def frames(archive, category, selected=None):
    """Stream expected JPEG members only. Never extract paths from an archive."""
    with archive.open(f"labelled_images/{category}.tar.gz") as stream, \
            tarfile.open(fileobj=stream, mode="r|gz") as tar:
        for member in tar:
            if not member.isfile():
                continue
            name = Path(member.name).name
            if not re.fullmatch(r"[0-9a-f]{16}_\d+\.jpg", name) or member.size > 2_000_000:
                raise ValueError(f"Unexpected source member {name}")
            key = Path(name).stem
            if selected is None:
                yield key, None
            elif key in selected:
                yield key, tar.extractfile(member).read()


def select_negatives(keys):
    """Sample across each source timeline, with additional matched backgrounds."""
    groups = defaultdict(list)
    for key in keys:
        video, index = key.split("_")
        groups[video].append((int(index), key))
    others = sorted(set(groups) - {POSITIVE_VIDEO})
    if len(others) != 36 or POSITIVE_VIDEO not in groups:
        raise ValueError("Unexpected source videos")
    random.Random(42).shuffle(others)
    splits = {v: "val" if i < 6 else "test" if i < 12 else "train"
              for i, v in enumerate(others)}
    splits[POSITIVE_VIDEO] = "train"
    selected = {}
    for video, items in groups.items():
        items.sort()
        n = 40 if video == POSITIVE_VIDEO else 10
        if len(items) < n:
            raise ValueError("Insufficient source frames")
        for j in range(n):
            _, key = items[(2*j+1)*len(items)//(2*n)]
            selected[key] = splits[video]
    return selected


def annotation(seg, key, original):
    # Base JPEGs share encoding across positive and background images. The
    # annotated subset re-encodes positives, so verify pixel alignment first.
    ref = Image.open(io.BytesIO(seg.read(f"{SEG}images/{key}.jpg"))).convert("RGB")
    if ref.size != original.size or sum(ImageStat.Stat(ImageChops.difference(ref, original)).mean)/3 > 1:
        raise ValueError(f"Image mismatch for {key}")
    mask = Image.open(io.BytesIO(seg.read(f"{SEG}masks/{key}.jpg"))).convert("L")
    binary = mask.point(lambda p: 255 if p >= 128 else 0)
    box = binary.getbbox()
    lines = list(csv.DictReader(io.StringIO(seg.read(f"{SEG}bbox/{key}.csv").decode())))
    if not box or mask.size != original.size or len(lines) != 1 or lines[0]["class_name"] != "polyp":
        raise ValueError(f"Invalid annotation for {key}")
    reference = [int(lines[0][c]) for c in ("xmin", "ymin", "xmax", "ymax")]
    if max(abs(i-j) for i, j in zip(box, reference)) > 1:
        raise ValueError(f"Box differs from the mask for {key}")
    x1, y1, x2, y2 = box
    w, h = original.size
    return binary, f"0 {(x1+x2)/(2*w):.9f} {(y1+y2)/(2*h):.9f} {(x2-x1)/w:.9f} {(y2-y1)/h:.9f}\n"


def stage(folder):
    for name, expected in ARCHIVES.items():
        with (RAW / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Archive checksum failed for {name}")
    rows = []
    with zipfile.ZipFile(RAW / "kvasir-capsule-labeled-images.zip") as source, \
            zipfile.ZipFile(RAW / "kvasir-capsule-seg.zip") as seg:
        keys = {Path(name).stem for name in seg.namelist()
                if name.startswith(SEG + "images/") and name.endswith(".jpg")}
        if len(keys) != 55 or any(key.split("_")[0] != POSITIVE_VIDEO for key in keys):
            raise ValueError("Unexpected positive video IDs")
        normal = select_negatives(k for k, _ in frames(source, "normal_clean_mucosa"))
        for category, selected in (("polyp", dict.fromkeys(keys, "train")), ("normal_clean_mucosa", normal)):
            for key, data in frames(source, category, selected):
                image = Image.open(io.BytesIO(data)).convert("RGB")
                video = "kc_" + key.split("_")[0]
                positive = category == "polyp"
                label = ""
                if positive:
                    mask, label = annotation(seg, key, image)
                    mask.save(folder / (key + ".png"))
                (folder / (key + ".jpg")).write_bytes(data)
                (folder / (key + ".txt")).write_text(label, encoding="ascii")
                rows.append(dict(image=key+".jpg", label=key+".txt", source="Kvasir-Capsule",
                                 modality="capsule_endoscopy", session_id=video, video_id=video,
                                 patient_id="", split=selected[key],
                                 review="positive" if positive else "negative",
                                 reviewer="published_KvasirCapsule-SEG" if positive else "published_normal_clean_mucosa"))
    if len(rows) != 455 or len({row["image"] for row in rows}) != len(rows):
        raise ValueError("Missing or duplicate capsule frames")
    with (folder / "reviews.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def check_similarity(originals, additions):
    """Compare additions to V3 and each other with the V3 two-stage screen."""
    seen = [(int(r["dhash"], 16), r, prep.BASE / r["image"]) for r in originals]
    near = []
    for row, path, _ in additions:
        with Image.open(path) as im:
            gray = im.convert("L")
        small = gray.resize((9, 8)).tobytes()
        value = sum((small[i+1] > small[i]) << (i - i//9)
                    for i in range(72) if i % 9 != 8)
        row["dhash"] = f"{value:016x}"
        row["source_group"] = "polyp" if row["box_count"] else "normal_clean_mucosa"
        row["original_stem"] = path.stem
        for other, prior, filename in seen:
            if (other ^ value).bit_count() > 4:
                continue
            with Image.open(filename) as im:
                images = [ImageOps.fit(image, (32, 32), method=Image.Resampling.BILINEAR)
                          for image in (gray, im.convert("L"))]
            if ImageStat.Stat(ImageChops.difference(*images)).mean[0] <= 8:
                if prior["split"] != row["split"]:
                    raise ValueError(f"Near duplicate across splits: {prior['id']} and {row['id']}")
                if bool(int(prior["box_count"])) != bool(int(row["box_count"])):
                    raise ValueError(f"Conflicting near duplicates: {prior['id']} and {row['id']}")
                near.append([prior["id"], row["id"]])
        seen.append((value, row, path))
    return near


def prune(additions, pairs):
    # Pair order follows ingestion. Keep one representative without letting
    # an already excluded image eliminate later, distinct examples.
    excluded = set()
    for first, second in pairs:
        if first not in excluded:
            excluded.add(second)
    removed = [row["original_image"] for row, _, _ in additions if row["id"] in excluded]
    return [item for item in additions if item[0]["id"] not in excluded], removed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    if args.build and prep.OUTPUT.exists():
        parser.error("polyp_v4 already exists. Existing datasets are never replaced.")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        stage(folder)
        originals, additions = prep.audit(prep.BASE, folder / "reviews.csv")
        near = check_similarity(originals, additions)
        additions, removed = prune(additions, near)
        print("Redundant frames excluded:", len(removed))
        print(json.dumps(prep.summary(originals, additions), indent=2))
        print("New near-duplicate pairs within a single split:", len(near))
        if args.build:
            prep.build(prep.BASE, prep.OUTPUT, originals, additions, include_masks=True,
                       provenance={"archives_sha256": ARCHIVES, "within_split_near_pairs": near,
                                   "excluded_redundant_frames": removed,
                                   "positive_video": POSITIVE_VIDEO, "positive_split": "train"})
            print("Created", prep.OUTPUT)
        else:
            print("Preview only. No dataset written.")


if __name__ == "__main__":
    main()
