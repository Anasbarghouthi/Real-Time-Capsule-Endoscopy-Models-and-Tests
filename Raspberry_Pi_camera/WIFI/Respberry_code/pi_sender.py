#!/usr/bin/env python3
"""Send camera JPEGs to the paired Wi-Fi laptop receiver."""

import argparse
import hashlib
import io
import math
import secrets
import socket
import ssl
import struct
import time
from contextlib import closing
from getpass import getpass
from pathlib import Path

HEADER = struct.Struct("!16sQI")  # run ID, frame number, JPEG byte count
MAX_BYTES = 16 * 1024 * 1024


class Sender:
    def __init__(self, host, port):
        self.address = (host, port)
        self.run_id = secrets.token_bytes(16)
        self.pin = self.code = self.conn = None

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def connect(self):
        # The laptop creates a temporary certificate. Verify it by comparing
        # the displayed fingerprint, then pin the full digest for all retries.
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection(self.address, timeout=8) as raw:
            conn = ctx.wrap_socket(raw)
        try:
            digest = hashlib.sha256(conn.getpeercert(binary_form=True)).hexdigest().upper()
            if self.pin is None:
                print("Laptop fingerprint:", " ".join(digest[i:i+4] for i in range(0, 20, 4)))
                code = getpass("Only if it matches the laptop, enter its 8-digit code: ").strip()
                if not (code.isascii() and code.isdigit() and len(code) == 8):
                    raise ValueError("Pairing cancelled. Enter exactly eight digits.")
                self.pin, self.code = digest, code.encode("ascii")
            if digest != self.pin:
                raise ValueError("Laptop fingerprint changed. Restart the sender to pair again.")
            conn.sendall(self.code)
            reply = conn.recv(1)
            if not reply:
                raise ConnectionError("Laptop disconnected during pairing")
            if reply != b"+":
                raise ValueError("Incorrect pairing code. Check the laptop and try again.")
            self.conn = conn
        except BaseException:
            conn.close()
            raise

    def send(self, number, jpeg):
        if not 0 < len(jpeg) <= MAX_BYTES:
            raise ValueError("JPEG must be between 1 byte and 16 MiB")
        header = HEADER.pack(self.run_id, number, len(jpeg))
        for attempt in range(4):
            try:
                if self.conn is None:
                    self.connect()
                self.conn.sendall(header + jpeg)
                reply = self.conn.recv(1)
                if not reply:
                    raise ConnectionError("No save confirmation")
                if reply != b"+":
                    raise ValueError("Laptop rejected the image. Check the receiver window.")
                print(f"Saved on laptop  |  Frame {number:06d}  |  {len(jpeg):,} bytes", flush=True)
                return
            except OSError as exc:
                self.close()
                if attempt == 3:
                    raise ConnectionError(f"Frame {number} unconfirmed. {exc}") from exc
                print(f"Connection interrupted. Retrying frame {number}...", flush=True)
                time.sleep(attempt + 1)


def camera_frames(args):
    try:
        from picamera2 import Picamera2
    except ImportError as exc:
        raise RuntimeError("Install python3-picamera2 and use the Pi system python3.") from exc

    with closing(Picamera2()) as camera:
        camera.configure(camera.create_video_configuration(
            main={"size": (args.width, args.height), "format": "RGB888"}, buffer_count=6))
        minimum, maximum = camera.camera_controls["FrameDurationLimits"][:2]
        period = 1_000_000 / args.fps
        stride = max(1, math.ceil(period / maximum))
        duration = round(period / stride)
        if duration < minimum:
            raise ValueError("Requested rate is too high for this camera resolution.")
        camera.set_controls({"FrameDurationLimits": (duration, duration)})
        camera.options["quality"] = args.quality
        camera.start()
        time.sleep(2)
        frame_ns = duration * 1000
        previous = None
        frame = due = 0
        while True:
            with camera.captured_request() as request:
                stamp = request.get_metadata()["SensorTimestamp"]
                # Count sensor frames, including gaps while waiting for the laptop.
                if previous is not None:
                    frame += max(1, round((stamp - previous) / frame_ns))
                previous = stamp
                if frame < due:
                    continue
                missed = (frame - due + stride - 1) // stride
                if missed:
                    print(f"Skipped {missed} capture interval(s). Try lowering --fps.")
                    due += missed * stride
                    if frame < due:
                        continue
                due += stride
                buf = io.BytesIO()
                request.save("main", buf, format="JPEG")
            yield buf.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="Laptop Wi-Fi IPv4 address from the receiver")
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--fps", type=float, default=2, help="Target camera rate (default 2)")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--quality", type=int, default=85, help="JPEG quality, 1 to 95")
    parser.add_argument("--count", type=int, default=0, help="Camera frames to send, 0 for continuous")
    parser.add_argument("--image", type=Path, help="Send a single existing JPEG instead of using the camera")
    args = parser.parse_args()
    if not (1 <= args.port <= 65535 and 0 < args.fps <= 120 and args.count >= 0):
        parser.error("Check port, fps (0 < fps <= 120) and count (>= 0)")
    if min(args.width, args.height) < 1 or args.width * args.height > 20_000_000 or not 1 <= args.quality <= 95:
        parser.error("Use positive dimensions up to 20 MP and quality 1 to 95")
    if args.image and (not args.image.is_file() or not 0 < args.image.stat().st_size <= MAX_BYTES):
        parser.error("Provide an existing JPEG up to 16 MiB")
    with closing(Sender(args.host, args.port)) as sender:
        print(f"Connecting to {args.host}:{args.port} ...")
        sender.connect()
        if args.image:
            sender.send(1, args.image.read_bytes())
            return
        print(f"Paired. Target {args.fps:g} fps. Press Ctrl+C to stop.")
        with closing(camera_frames(args)) as frames:
            for number, jpeg in enumerate(frames, 1):
                sender.send(number, jpeg)
                if number == args.count:
                    break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nSender stopped.")
    except (OSError, ValueError, RuntimeError, EOFError) as error:
        raise SystemExit(f"Sender stopped. {error}") from error
