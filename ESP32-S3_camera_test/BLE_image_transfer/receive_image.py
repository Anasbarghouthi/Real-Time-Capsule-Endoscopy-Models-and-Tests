"""Receive verified RGB565 images from the DFR1154 BLE test firmware."""
from __future__ import annotations

import argparse
import asyncio
import io
import struct
import sys
import time
import zlib
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from project_data_paths import image_path

SERVICE = "6c7b1000-4c39-4c5a-a80a-417d9770b2a1"
CONTROL = "6c7b1001-4c39-4c5a-a80a-417d9770b2a1"
STATUS = "6c7b1002-4c39-4c5a-a80a-417d9770b2a1"
DATA = "6c7b1003-4c39-4c5a-a80a-417d9770b2a1"
STATUS_FORMAT = struct.Struct("<BBHHII")
MAX_BYTES = 320 * 240 * 2
CHUNK_SIZE = 16
FAST_CHUNK_SIZE = 244
OUTPUT = image_path("ESP32-S3_camera_test/BLE_image_transfer/images")


def parse_status(payload: bytes) -> tuple[int, int, int, int]:
    if len(payload) != STATUS_FORMAT.size:
        raise ValueError("Invalid camera status length.")
    state, fmt, width, height, length, checksum = STATUS_FORMAT.unpack(payload)
    if state == 3:
        raise RuntimeError("The camera could not capture an RGB565 frame.")
    if state in (0, 1):
        return state, 0, 0, 0
    if state != 2 or fmt not in (1, 2) or not width or not height:
        raise ValueError("Unexpected camera status or frame format.")
    if length != width * height * 2 or length > MAX_BYTES:
        raise ValueError("Invalid frame dimensions or length.")
    return state, width, height, checksum


async def receive_frame(client, *, chunk_timeout: float = 5.0):
    """Download a frame using acknowledged offset requests and validate CRC32."""
    await asyncio.wait_for(client.write_gatt_char(CONTROL, b"C", response=True), chunk_timeout)
    deadline = time.monotonic() + 20.0
    while True:
        raw_status = bytes(await asyncio.wait_for(client.read_gatt_char(STATUS), chunk_timeout))
        state, width, height, expected_crc = parse_status(raw_status)
        if state == 2:
            fast_mode = raw_status[1] == 2
            print("Transfer mode: " + ("larger BLE chunks" if fast_mode else "older firmware (16-byte chunks)"), flush=True)
            break
        if time.monotonic() >= deadline:
            raise TimeoutError("Camera did not complete capture within 20 seconds.")
        await asyncio.sleep(0.1)
    total = width * height * 2
    frame = bytearray()
    next_report = 4096
    while len(frame) < total:
        offset = len(frame)
        request = (b"L" if fast_mode else b"R") + struct.pack("<I", offset)
        await asyncio.wait_for(client.write_gatt_char(CONTROL, request, response=True), chunk_timeout)
        chunk_deadline = time.monotonic() + chunk_timeout
        while True:
            packet = bytes(await asyncio.wait_for(client.read_gatt_char(DATA), chunk_timeout))
            if len(packet) >= 4 and struct.unpack_from("<I", packet)[0] == offset:
                chunk = packet[4:]
                expected_length = min(FAST_CHUNK_SIZE if fast_mode else CHUNK_SIZE, total - offset)
                if len(chunk) != expected_length:
                    if fast_mode and 0 < len(chunk) < expected_length:
                        print("Long BLE reads unavailable; switching to compatible transfer.", flush=True)
                        fast_mode = False
                        break
                    raise ValueError(f"Invalid data length at offset {offset}.")
                frame.extend(chunk)
                break
            if time.monotonic() >= chunk_deadline:
                raise TimeoutError(f"No matching camera data at offset {offset}.")
            await asyncio.sleep(0.01)
        if len(frame) == offset:
            continue
        if len(frame) >= next_report or len(frame) == total:
            print(f"Received {len(frame):,} / {total:,} bytes", flush=True)
            next_report = (len(frame) // 4096 + 1) * 4096
    actual_crc = zlib.crc32(frame) & 0xffffffff
    if actual_crc != expected_crc:
        raise ValueError(f"Image checksum mismatch: expected {expected_crc:08x}, received {actual_crc:08x}.")
    return bytes(frame), width, height


def save_frame(frame: bytes, width: int, height: int, output: Path) -> Path:
    from PIL import Image

    # Match the existing USB receiver: sensor bytes are big-endian RGB565.
    swapped = bytearray(len(frame))
    swapped[0::2], swapped[1::2] = frame[1::2], frame[0::2]
    image = Image.frombytes("RGB", (width, height), bytes(swapped), "raw", "BGR;16")
    encoded = io.BytesIO()
    image.save(encoded, format="PNG")
    output.mkdir(parents=True, exist_ok=True)
    path = output / f"ble_capture_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.png"
    with path.open("xb") as file:
        file.write(encoded.getvalue())
    return path


class MultipleCamerasError(Exception):
    pass


async def find_camera(args, scanner):
    print("Scanning for CapsuleCamera...", flush=True)
    discovered = await scanner.discover(timeout=args.scan_seconds, return_adv=True)
    candidates = [(device, adv) for device, adv in discovered.values()
                  if SERVICE in [uuid.lower() for uuid in (adv.service_uuids or [])]]
    if args.address:
        candidates = [(device, adv) for device, adv in candidates
                      if device.address.casefold() == args.address.casefold()]
    if not candidates:
        raise RuntimeError("No matching BLE camera found. Check power, firmware and Bluetooth.")
    for device, _ in candidates:
        print(f"Found: {device.name or 'BLE camera'} ({device.address})")
    if args.scan:
        return None
    if len(candidates) != 1:
        raise MultipleCamerasError("More than one camera found; repeat with --address ADDRESS.")
    return candidates[0][0]


async def capture_once(args, scanner, client_class):
    device = getattr(args, "_camera_device", None)
    if device is None:
        device = await find_camera(args, scanner)
        args._camera_device = device
    async with client_class(device, timeout=20.0) as client:
        return await asyncio.wait_for(receive_frame(client), timeout=args.timeout)


async def capture_session(args, scanner, client_class):
    device = getattr(args, "_camera_device", None)
    if device is None:
        device = await find_camera(args, scanner)
        args._camera_device = device
    async with client_class(device, timeout=20.0) as client:
        last_saved = None
        while True:
            started = time.monotonic()
            frame, width, height = await asyncio.wait_for(receive_frame(client), timeout=args.timeout)
            # Keep storage errors separate from connection errors so they stop capture.
            try:
                path = save_frame(frame, width, height, args.output)
            except OSError as exc:
                raise StorageError(f"Could not save to {args.output}: {exc}") from exc
            saved = time.monotonic()
            fps = 1 / (saved - last_saved) if last_saved is not None and saved > last_saved else None
            rate = f" | {fps:.2f} fps" if fps is not None else ""
            print(f"Saved verified {width}x{height} image: {path}{rate}", flush=True)
            last_saved = saved
            # Target at most 2 fps; slow BLE transfers are never overlapped.
            await asyncio.sleep(max(0.0, 0.5 - (time.monotonic() - started)))


class StorageError(Exception):
    pass


async def capture_continuously(args, scanner, client_class, ble_error):
    print("Continuous capture: target 2 fps. Press Ctrl+C to stop.", flush=True)
    while True:
        try:
            await capture_session(args, scanner, client_class)
        except (ble_error, OSError, RuntimeError, ValueError, TimeoutError) as error:
            args._camera_device = None
            print(f"Capture failed: {error}. Retrying in 3 seconds...", file=sys.stderr, flush=True)
            await asyncio.sleep(3)


async def main(args):
    try:
        from bleak import BleakClient, BleakScanner
        from bleak.exc import BleakError
    except ImportError as exc:
        raise RuntimeError("Install dependencies: python -m pip install -r requirements.txt") from exc
    if args.scan:
        await find_camera(args, BleakScanner)
    elif args.continuous:
        await capture_continuously(args, BleakScanner, BleakClient, BleakError)
    else:
        frame, width, height = await capture_once(args, BleakScanner, BleakClient)
        path = save_frame(frame, width, height, args.output)
        print(f"Saved verified {width}x{height} image: {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", action="store_true", help="List cameras without capturing.")
    parser.add_argument("--continuous", action="store_true", help="Receive images until Ctrl+C.")
    parser.add_argument("--address", help="Choose a camera if more than one is found.")
    parser.add_argument("--scan-seconds", type=float, default=8.0)
    parser.add_argument("--timeout", type=float, default=600.0, help="Total transfer timeout in seconds.")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    if args.scan_seconds <= 0 or args.timeout <= 0:
        parser.error("Timeouts must be positive.")
    try:
        asyncio.run(main(args))
    except KeyboardInterrupt:
        print("\nCapture stopped.")
    except Exception as error:
        print(f"BLE transfer failed: {error}", file=sys.stderr)
        raise SystemExit(1)
