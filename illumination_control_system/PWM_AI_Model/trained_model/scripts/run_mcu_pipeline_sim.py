"""Run real images through the actual C MCU pipeline without TCP or sockets."""

from __future__ import annotations

import argparse
import ctypes
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT.parents[2]))
from project_data_paths import image_path as shared_image_path
BUILD_DIRECTORY = PROJECT_ROOT / "tests" / "build"
LIBRARY_PATH = BUILD_DIRECTORY / ("mcu_pipeline.dll" if sys.platform == "win32" else "libmcu_pipeline.so")
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


class MonitorOutputMessage(ctypes.Structure):
    _fields_ = [
        ("protocol_version", ctypes.c_uint8),
        ("frame_id", ctypes.c_uint32),
        ("timestamp_ms", ctypes.c_uint32),
        ("inference_status", ctypes.c_int),
        ("predicted_pwm_percent", ctypes.c_float),
        ("applied_pwm_percent", ctypes.c_float),
        ("overexposure_probability", ctypes.c_float),
        ("invalid_frame_probability", ctypes.c_float),
        ("confidence", ctypes.c_float),
        ("control_status", ctypes.c_int),
    ]


FIRMWARE_SOURCES = [
    "host_pipeline_api.c",
    "camera_driver.c",
    "ai_model_module.c",
    "output_monitor.c",
    "mcu_pipeline.c",
    "pwm_features.c",
    "pwm_safety_controller.c",
]


def build_library(force: bool = False) -> None:
    compiler = shutil.which("gcc")
    if compiler is None:
        raise RuntimeError("gcc was not found. Install MinGW-w64 or add gcc to PATH.")
    sources = [PROJECT_ROOT / "firmware" / name for name in FIRMWARE_SOURCES]
    model_header = PROJECT_ROOT / "artifacts" / "tiny_mlp_v1" / "firmware" / "pwm_tiny_model.h"
    newest_input = max(path.stat().st_mtime for path in [*sources, model_header])
    if not force and LIBRARY_PATH.exists() and LIBRARY_PATH.stat().st_mtime >= newest_input:
        return
    BUILD_DIRECTORY.mkdir(parents=True, exist_ok=True)
    command = [
        compiler,
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-shared",
        f"-I{PROJECT_ROOT / 'firmware'}",
        f"-I{PROJECT_ROOT / 'artifacts' / 'tiny_mlp_v1' / 'firmware'}",
        *(str(path) for path in sources),
        "-lm",
        "-o",
        str(LIBRARY_PATH),
    ]
    print("Building the C MCU pipeline test library...", flush=True)
    subprocess.run(command, check=True)


def load_pipeline() -> ctypes.CDLL:
    library = ctypes.CDLL(str(LIBRARY_PATH))
    library.host_pipeline_init.argtypes = [ctypes.c_float]
    library.host_pipeline_init.restype = None
    library.host_pipeline_process_gray8.argtypes = [
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_size_t,
        ctypes.c_size_t,
        ctypes.c_size_t,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_int,
        ctypes.POINTER(MonitorOutputMessage),
    ]
    library.host_pipeline_process_gray8.restype = ctypes.c_int
    return library


def collect_images(inputs: list[Path]) -> list[Path]:
    images: list[Path] = []
    for supplied in inputs:
        path = supplied.expanduser().resolve()
        if path.is_dir():
            images.extend(
                candidate
                for candidate in sorted(path.rglob("*"))
                if candidate.is_file() and candidate.suffix.lower() in IMAGE_EXTENSIONS
            )
        elif path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
            images.append(path)
        else:
            raise FileNotFoundError(f"No supported image or directory: {path}")
    return images


def message_to_dict(message: MonitorOutputMessage, image: Path) -> dict:
    return {
        "image": str(image),
        "protocol_version": int(message.protocol_version),
        "frame_id": int(message.frame_id),
        "timestamp_ms": int(message.timestamp_ms),
        "inference_status": int(message.inference_status),
        "predicted_pwm_percent": round(float(message.predicted_pwm_percent), 6),
        "applied_pwm_percent": round(float(message.applied_pwm_percent), 6),
        "overexposure_probability": round(float(message.overexposure_probability), 6),
        "invalid_frame_probability": round(float(message.invalid_frame_probability), 6),
        "confidence": round(float(message.confidence), 6),
        "control_status": int(message.control_status),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "images",
        nargs="*",
        type=Path,
        default=[shared_image_path("PWM_AI_Model/trained_model/manual_test/images")],
        help="Image files or directories; defaults to all 72 manual-test images",
    )
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "runtime" / "model_results.txt")
    parser.add_argument("--latest", type=Path, default=PROJECT_ROOT / "runtime" / "latest_result.txt")
    parser.add_argument("--initial-pwm", type=float, default=40.0)
    parser.add_argument("--interval", type=float, default=0.0, help="Optional seconds between frames")
    parser.add_argument("--append", action="store_true", help="Append instead of replacing history")
    parser.add_argument("--rebuild", action="store_true", help="Force rebuilding the C library")
    arguments = parser.parse_args()

    images = collect_images(arguments.images)
    if not images:
        raise SystemExit("No supported images found")
    build_library(arguments.rebuild)
    pipeline = load_pipeline()
    pipeline.host_pipeline_init(ctypes.c_float(arguments.initial_pwm))

    output = arguments.output.resolve()
    latest = arguments.latest.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    latest.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if arguments.append else "w"
    started = time.perf_counter()
    with output.open(mode, encoding="utf-8", buffering=1) as history:
        for frame_id, image_path in enumerate(images, start=1):
            image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
            if image is None:
                print(f"SKIP unreadable image: {image_path}", file=sys.stderr)
                continue
            image = np.ascontiguousarray(image, dtype=np.uint8)
            result = MonitorOutputMessage()
            timestamp_ms = int((time.perf_counter() - started) * 1000.0) & 0xFFFFFFFF
            accepted = pipeline.host_pipeline_process_gray8(
                image.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
                image.shape[1],
                image.shape[0],
                image.strides[0],
                frame_id,
                timestamp_ms,
                1,
                ctypes.byref(result),
            )
            if not accepted:
                raise RuntimeError(f"C pipeline rejected frame {frame_id}")
            record = message_to_dict(result, image_path)
            line = json.dumps(record, sort_keys=True)
            history.write(line + "\n")
            latest.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            print(
                f"[{frame_id:03d}/{len(images):03d}] {image_path.name}: "
                f"predicted={record['predicted_pwm_percent']:.2f}% "
                f"applied={record['applied_pwm_percent']:.2f}% "
                f"invalid={record['invalid_frame_probability']:.3f} "
                f"status={record['control_status']}",
                flush=True,
            )
            if arguments.interval > 0:
                time.sleep(arguments.interval)
    print(f"\nProcessed {len(images)} images through the C MCU pipeline.")
    print(f"History: {output}")
    print(f"Latest:  {latest}")


if __name__ == "__main__":
    main()
