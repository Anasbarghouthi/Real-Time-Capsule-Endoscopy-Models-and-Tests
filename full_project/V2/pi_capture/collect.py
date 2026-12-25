#!/usr/bin/env python3
"""Collect the polyp_v4 bench protocol on a Pi with Picamera2, without Wi-Fi or AI."""
import argparse
import csv
from datetime import datetime
from pathlib import Path
from time import sleep

PLAN = (
    ("reference", 80, "Empty track. Move slowly past bends and folds under even lighting."),
    ("shadow_glare", 80, "Empty track. Create a shadow on one side and a reflection on the other."),
    ("glare", 60, "Empty track. Vary the angle so a small LED reflection travels across the view."),
    ("dim", 40, "Empty track. Lower the LEDs while keeping surface details visible."),
    ("bright", 40, "Empty track. Increase lighting to create partial highlight clipping."),
    ("blur", 40, "Empty track. Alternate quicker movement, short stops and changes of distance."),
    ("distractors", 40, "Show smooth red, pink and orange material, seams and circular reflections."),
    ("phantom", 60, "Pass artificial raised targets in the track. Bench evaluation only."),
)
SPLITS = ("train", "train", "train", "val", "test")


def check_clip(folder, count):
    """Validate original captures before skipping a clip on resume."""
    from PIL import Image
    with (folder / "timing.csv").open(encoding="utf-8", newline="") as log:
        rows = list(csv.DictReader(log))
    if len(rows) != count or len(list(folder.glob("*.jpg"))) != count:
        raise ValueError("unexpected image or timestamp count")
    stamps = []
    for index, row in enumerate(rows, 1):
        if row["image"] != f"frame_{index:06d}.jpg":
            raise ValueError("missing or reordered frame")
        with Image.open(folder / row["image"], formats=["JPEG"]) as image:
            if image.size != (640, 480):
                raise ValueError("unexpected resolution")
            image.load()
        stamps.append(int(row["sensor_ns"]))
    if any(b <= a for a, b in zip(stamps, stamps[1:])):
        raise ValueError("non-increasing timestamps")
    return (count-1) * 1e9 / (stamps[-1]-stamps[0])


def completed(root, count):
    for marker in sorted(root.glob("*/complete.txt"), reverse=True):
        try:
            fps = check_clip(marker.parent, count)
        except (KeyError, OSError, ValueError, TypeError, csv.Error) as exc:
            print(f"Needs review: {marker.parent} ({exc})")
            continue
        print(f"{root.name}: {count} frames at {fps:.2f} fps")
        return True
    return False


def check_sessions(output, setup=None):
    total = expected = 0
    for i, split in enumerate(SPLITS, 1):
        if setup and i != setup:
            continue
        print(f"Setup {i} ({split})")
        for key, count, _ in PLAN:
            expected += count
            if completed(output / split / f"setup_{i:02d}" / key, count):
                total += count
            else:
                print(f"Missing or incomplete: {key}")
    print(f"Verified {total}/{expected} images")
    return total == expected


def record(camera, folder, count):
    folder.mkdir(parents=True)
    with (folder / "timing.csv").open("x", newline="", encoding="utf-8") as log:
        rows = csv.writer(log)
        rows.writerow(["image", "sensor_ns", "interval_ms", "exposure_us", "analogue_gain"])
        prev = None
        for i in range(count):
            name = f"frame_{i+1:06d}.jpg"
            with camera.captured_request() as request:
                data = request.get_metadata()
                stamp = data["SensorTimestamp"]
                pending = folder / "pending.jpg"
                request.save("main", str(pending))
                pending.replace(folder / name)
            rows.writerow([name, stamp, "" if prev is None else (stamp-prev)/1e6,
                           data.get("ExposureTime"), data.get("AnalogueGain")])
            log.flush()
            prev = stamp
    (folder / "complete.txt").write_text(f"{count} frames\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup", type=int, choices=range(1, 6), help="One physical setup, 1 through 5")
    parser.add_argument("--output", type=Path, default=Path("pi_sessions"))
    parser.add_argument("--plan", action="store_true", help="Print the plan without connecting a camera")
    parser.add_argument("--check", action="store_true", help="Check saved frames and timing without a camera")
    args = parser.parse_args()
    if args.check:
        raise SystemExit(0 if check_sessions(args.output, args.setup) else 1)
    if args.plan:
        for key, count, text in PLAN:
            print(f"{key:16} {count} images per setup   {text}")
        print("Five setups. Total images:", 5 * sum(n for _, n, _ in PLAN))
        return
    if not args.setup:
        parser.error("Use --setup 1 to start the first setup or --plan to preview")
    from picamera2 import Picamera2

    camera = Picamera2()
    try:
        camera.configure(camera.create_video_configuration(
            main={"format": "RGB888", "size": (640, 480)}, buffer_count=6, queue=False))
        low, high = camera.camera_controls["FrameDurationLimits"][:2]
        if not low <= 100000 <= high:
            parser.error("Cannot run this sensor at 10 fps with this configuration.")
        camera.set_controls({"FrameDurationLimits": (100000, 100000)})
        camera.options["quality"] = 85
        camera.start()
        parent = args.output / SPLITS[args.setup-1] / f"setup_{args.setup:02d}"
        print("Keep this setup separate from all others. Output:", parent.resolve())
        for key, count, text in PLAN:
            root = parent / key
            if completed(root, count):
                continue
            print(f"\n{key}  |  {count} frames  |  {count/10:.0f} seconds\n{text}")
            if input("Enter to start after 2 seconds, q to pause: ").strip().lower() == "q":
                break
            sleep(2)
            print("Recording now...", flush=True)
            record(camera, root / datetime.now().strftime("%Y%m%d_%H%M%S_%f"), count)
            print("Clip saved.")
    finally:
        camera.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. Repeat this setup to resume. Ignore clips without complete.txt.")
