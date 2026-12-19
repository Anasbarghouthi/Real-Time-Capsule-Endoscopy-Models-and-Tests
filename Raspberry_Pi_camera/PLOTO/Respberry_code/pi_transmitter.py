#!/usr/bin/env python3
"""Capture JPEGs on the Pi and send them over a USB-connected ADALM-Pluto."""

import argparse
import csv
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from queue import SimpleQueue
from secrets import randbits
from threading import Event
from time import sleep

if __package__:
    from .pluto_link import BURST, SAMPLE_RATE, SLOT, URI, bursts, open_radio
else:
    from pluto_link import BURST, SAMPLE_RATE, SLOT, URI, bursts, open_radio


def default_output():
    folder = Path(__file__).resolve().parent
    if folder.parent.name == "PLOTO" and folder.parent.parent.name == "Raspberry_Pi_camera":
        root = folder.parent.parent.parent
    else:
        return Path.cwd() / "captures"
    if (root / "project_data_paths.py").is_file() and (root / "data_paths.json").is_file():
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


def record(camera, directory, count, stride, duration_us, on_saved):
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
                    on_saved(directory / name)
                    if saved == 1 or saved % 10 == 0:
                        print(f"Saved {name}", flush=True)
        except KeyboardInterrupt:
            print("\nCapture stopped.")
    print(f"Saved {saved} images in {directory}")
    if saved > 1 and previous > first:
        actual = (saved - 1) * 1_000_000_000 / (previous - first)
        print(f"Measured rate: {actual:.3f} fps. Estimated missed intervals: {gaps}")


def capture(parser, args, on_saved):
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
        camera.options["quality"] = args.quality
        directory = (args.output or default_output()) / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        directory.mkdir(parents=True)
        print(f"Target: {args.fps:g} fps. Output: {directory.resolve()}. Ctrl+C to stop.")
        camera.start()
        sleep(2)  # Allow exposure and white balance to settle before recording.
        record(camera, directory, args.count, stride, duration, on_saved)
    except KeyboardInterrupt:
        print("Capture interrupted.")
    finally:
        camera.close()


def transmit(radio, files, stop, repeats):
    session = randbits(32)
    frame = 0
    while not stop.is_set():
        path = files.get()
        if path is None:
            break
        jpeg = path.read_bytes()
        if not jpeg.startswith(b"\xff\xd8"):
            raise ValueError(f"Expected JPEG data in {path}")
        frame += 1
        for samples in bursts(jpeg, session, frame, repeats):
            if stop.is_set():
                return
            radio.tx(samples)
        print(f"TX {frame}: {path.name}, {len(jpeg):,} bytes, "
              f"{files.qsize()} queued. Delivery is checked on the laptop.", flush=True)
    # Allow the final non-cyclic buffers to drain before destroying the device buffer.
    sleep(5 * BURST * SLOT / SAMPLE_RATE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fps", type=float, default=1, help="Images per second (default %(default)s)")
    parser.add_argument("--count", type=int, default=0, help="Number to save, 0 for continuous")
    parser.add_argument("--width", type=int, default=320)
    parser.add_argument("--height", type=int, default=240)
    parser.add_argument("--output", type=Path, help="Parent directory for timestamped sessions")
    parser.add_argument("--frequency", type=int, required=True, metavar="HZ",
                        help="Authorized bench frequency in Hz, identical at both ends")
    parser.add_argument("--uri", default=URI, help="Pi-side Pluto IIO URI")
    parser.add_argument("--gain", type=int, default=-30, help="TX gain in dB (-89 to -10)")
    parser.add_argument("--quality", type=int, default=75, help="JPEG quality 1 to 95")
    parser.add_argument("--repeats", type=int, default=2, help="Copies of each frame, 1 to 10")
    parser.add_argument("--image", type=Path, help="Send one existing JPEG without the camera")
    args = parser.parse_args()
    if not 325_000_000 <= args.frequency <= 3_800_000_000:
        parser.error("Use a frequency in Hz within the standard Pluto tuning range")
    if not -89 <= args.gain <= -10 or not 1 <= args.quality <= 95 or not 1 <= args.repeats <= 10:
        parser.error("Check --gain, --quality and --repeats ranges in --help")
    if args.image and not args.image.is_file():
        parser.error(f"JPEG file not found: {args.image}")
    radio = open_radio(args.uri, args.frequency, transmit=True, gain=args.gain)
    files = SimpleQueue()
    stop = Event()
    print(f"Pluto TX at {args.frequency} Hz. Start the laptop receiver first.")
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            worker = pool.submit(transmit, radio, files, stop, args.repeats)

            def enqueue(path):
                if worker.done():
                    worker.result()
                files.put(path)
                if files.qsize() == 5:
                    print("TX falling behind. Lower --fps, --quality or resolution.", flush=True)

            try:
                if args.image:
                    enqueue(args.image)
                else:
                    capture(parser, args, enqueue)
                files.put(None)
                print("Draining queued files. Ctrl+C to cancel.")
                worker.result()
            finally:
                stop.set()
                files.put(None)
    finally:
        radio.tx_destroy_buffer()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Transmission cancelled. Captured files remain on the Pi.")
    except Exception as exc:
        raise SystemExit(f"Transmitter error: {exc}") from exc
