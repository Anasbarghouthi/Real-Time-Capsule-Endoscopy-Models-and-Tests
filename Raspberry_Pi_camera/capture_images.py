#!/usr/bin/env python3
"""Capture timed JPEGs from a Raspberry Pi CSI camera using Picamera2."""

import argparse
import csv
import math
from datetime import datetime
from pathlib import Path
from time import sleep


def default_output():
    root = Path(__file__).resolve().parents[1]
    if (root / "project_data_paths.py").is_file():
        import sys
        sys.path.insert(0, str(root))
        from project_data_paths import image_path
        return image_path("Raspberry_Pi_camera")
    return Path.cwd() / "captures"


def frame_timing(fps, limits):
    """Use every frame when possible, or a whole multiple of the output rate."""
    minimum, maximum = limits[:2]
    period_us = 1_000_000 / fps
    stride = max(1, math.ceil(period_us / maximum))
    duration_us = round(period_us / stride)
    if duration_us < minimum:
        raise ValueError(
            f"Cannot get a regular {fps:g} fps at this resolution. "
            f"Sensor duration range: {minimum} to {maximum} microseconds."
        )
    return duration_us, stride


def record(camera, directory, count, stride, duration_us):
    frame_ns = duration_us * 1000
    first = previous = last_sensor = None
    frame_index = next_index = 0
    saved = gaps = 0
    with (directory / "timing.csv").open("w", newline="", encoding="utf-8") as log:
        rows = csv.writer(log)
        rows.writerow(["image", "sensor_ns", "interval_ms", "exposure_us", "analogue_gain"])
        try:
            while count == 0 or saved < count:
                with camera.captured_request() as request:
                    meta = request.get_metadata()
                    stamp = meta["SensorTimestamp"]
                    if last_sensor is None:
                        first = stamp
                    else:
                        # Count sensor periods, including frames lost during slow writes.
                        frame_index += max(1, round((stamp - last_sensor) / frame_ns))
                    last_sensor = stamp
                    if frame_index < next_index:
                        continue
                    missed = (frame_index - next_index + stride - 1) // stride
                    next_index += missed * stride
                    gaps += missed
                    if frame_index < next_index:
                        continue
                    next_index += stride
                    name = f"frame_{saved + 1:06d}.jpg"
                    pending = directory / "pending.jpg"
                    try:
                        request.save("main", str(pending))
                        pending.replace(directory / name)
                    finally:
                        pending.unlink(missing_ok=True)
                    interval = "" if previous is None else (stamp - previous) / 1_000_000
                    rows.writerow([name, stamp, interval, meta.get("ExposureTime"),
                                   meta.get("AnalogueGain")])
                    log.flush()
                    previous = stamp
                    saved += 1
                    if saved == 1 or saved % 10 == 0:
                        print(f"Saved {name}", flush=True)
        except KeyboardInterrupt:
            print("\nCapture stopped.")
    print(f"Saved {saved} images in {directory}")
    if saved > 1 and previous > first:
        actual = (saved - 1) * 1_000_000_000 / (previous - first)
        print(f"Measured rate: {actual:.3f} fps. Estimated missed intervals: {gaps}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fps", type=float, default=2, help="Images per second (default 2)")
    parser.add_argument("--count", type=int, default=0, help="Number to save, 0 for continuous")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--output", type=Path, help="Parent directory for timestamped sessions")
    args = parser.parse_args()
    if not math.isfinite(args.fps) or args.fps <= 0:
        parser.error("--fps must be a positive, finite number")
    if args.count < 0 or min(args.width, args.height) < 1:
        parser.error("Use a nonnegative count and positive dimensions")

    try:
        from picamera2 import Picamera2
    except ImportError:
        parser.error("On Raspberry Pi OS install python3-picamera2 and use /usr/bin/python3")

    camera = Picamera2()
    try:
        camera.configure(camera.create_video_configuration(
            main={"size": (args.width, args.height), "format": "RGB888"},
            buffer_count=6,
        ))
        limits = camera.camera_controls.get("FrameDurationLimits")
        if not limits:
            parser.error("This camera does not expose frame duration controls. Use a CSI camera.")
        try:
            duration, stride = frame_timing(args.fps, limits)
        except ValueError as error:
            parser.error(str(error))
        camera.set_controls({"FrameDurationLimits": (duration, duration)})
        camera.options["quality"] = 90
        directory = (args.output or default_output()) / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        directory.mkdir(parents=True)
        print(f"Target: {args.fps:g} fps. Output: {directory.resolve()}. Ctrl+C to stop.")
        camera.start()
        sleep(2)  # Allow exposure and white balance to settle before recording.
        record(camera, directory, args.count, stride, duration)
    except KeyboardInterrupt:
        print("Capture interrupted.")
    finally:
        camera.close()


if __name__ == "__main__":
    main()
