"""Score one recording without assigning labels. Use timestamped CSVs for replay."""
import argparse
import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageStat
from src.inference import load_detector
from project_data_paths import video_path
from V1.verify import checkpoint, sha256
from V2.baseline import infer, write_csv
from V2.replay import read_sessions, replay


def camera_frames(folder):
    """Read a Pi timing log if it exists. Wi-Fi filenames alone do not encode capture time."""
    timing = folder / "timing.csv"
    if not timing.exists():
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() in {".jpeg", ".jpg", ".png"}:
                with Image.open(path) as image:
                    yield path.name, "", image.convert("RGB")
        return
    start = None
    with timing.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            stamp = int(row["sensor_ns"])
            if start is None:
                start = stamp
            name = row["image"]
            if Path(name).name != name:
                raise ValueError("Expected a local image filename in timing.csv")
            with Image.open(folder / name) as image:
                yield name, (stamp - start) / 1e6, image.convert("RGB")


def video_frames(path):
    """Sample a constant-rate video on a 100 ms grid, preserving frame times."""
    import cv2
    reader = cv2.VideoCapture(str(path))
    try:
        fps = reader.get(cv2.CAP_PROP_FPS)
        if not reader.isOpened() or not math.isfinite(fps) or fps <= 0:
            raise ValueError(f"Cannot read video frame rate for {path}")
        frame = due = 0
        while reader.grab():
            ms = frame * 1000 / fps
            if ms + 1e-6 >= due:
                ok, image = reader.retrieve()
                if not ok:
                    raise ValueError(f"Unreadable frame {frame}")
                yield str(frame), round(ms, 4), Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
                due += 100
            frame += 1
    finally:
        reader.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path,
                        default=video_path("Tests/GI illumination and motion trials.mp4"))
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    source = args.input
    if not source.exists():
        parser.error(f"Missing input {source}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    output = args.output or Path(__file__).parent / "experiments" / ("session_" + stamp)
    if output.exists():
        parser.error("Output must be a fresh folder")
    weights = args.weights or checkpoint()
    if not weights.is_file():
        parser.error("Checkpoint not found")
    import torch
    device = "0" if torch.cuda.is_available() else "cpu"
    model = load_detector(weights)
    frames = camera_frames(source) if source.is_dir() else video_frames(source)
    rows = []
    for name, ms, image in frames:
        boxes, _ = infer(model, image, device)
        score, area = max(((conf, box[2]*box[3]) for conf, box in boxes), default=(0, 0))
        stats = ImageStat.Stat(image.convert("L"))
        rows.append(dict(session_id=source.stem, timestamp_ms=ms, confidence=round(score, 7),
                         label="unknown", frame=name, top_box_area=round(area, 6),
                         brightness=round(stats.mean[0], 2), contrast=round(stats.stddev[0], 2)))
        if len(rows) % 500 == 0:
            print(f"Scored {len(rows)} source frames", flush=True)
    if not rows:
        parser.error("No images found")
    output.mkdir(parents=True)
    scores = output / "scores.csv"
    write_csv(scores, rows)
    summary = dict(frames=len(rows), weights_sha256=sha256(weights), source=source.name,
                   score_floor=0.01, flags_at_025=sum(r["confidence"] >= .25 for r in rows),
                   labels="Unreviewed. Flags are predictions only.")
    if rows[0]["timestamp_ms"] != "":
        sessions = read_sessions(scores)
        summary["simulations"] = [replay(sessions, confirm=k) for k in (1, 2)]
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(output, summary["flags_at_025"], "flagged out of", len(rows))


if __name__ == "__main__":
    main()
