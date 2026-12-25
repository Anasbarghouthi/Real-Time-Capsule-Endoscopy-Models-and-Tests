"""General image-brightness measurement and PWM exposure control.

The controller is deliberately image-domain agnostic. It does not classify image
content and does not depend on a training dataset. It measures luminance from the
pixels and applies a standard proportional exposure correction.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


SUPPORTED_EXTENSIONS = {
    ".bmp", ".gif", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"
}


@dataclass(frozen=True)
class BrightnessReport:
    mean_percent: float
    median_percent: float
    darkness_percent: float
    p05_percent: float
    p95_percent: float
    shadow_pixels_percent: float
    highlight_pixels_percent: float
    valid_pixels: int


@dataclass(frozen=True)
class PwmRecommendation:
    duty_cycle_percent: float
    pwm_8bit: int
    pwm_10bit: int
    action: str
    current_pwm_percent: float
    target_brightness_percent: float
    projected_brightness_percent: float
    limited_by_safety_bounds: bool
    brightness: BrightnessReport

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["brightness"] = asdict(self.brightness)
        return result


@dataclass(frozen=True)
class MultiLedRecommendation:
    """Compact spatial-control result for one to eight LEDs."""

    brightness_percent: float
    led_pwm_percent: tuple[float, ...]
    local_brightness_percent: tuple[float, ...]


def _validate_percent(name: str, value: float, *, allow_zero: bool = False) -> float:
    value = float(value)
    lower = 0.0 if allow_zero else np.nextafter(0.0, 1.0)
    if not np.isfinite(value) or value < lower or value > 100.0:
        qualifier = "between 0 and 100" if allow_zero else "greater than 0 and at most 100"
        raise ValueError(f"{name} must be {qualifier}; received {value!r}")
    return value


def load_image_pixels(image_path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    """Return RGB pixels and a valid-pixel mask, respecting EXIF and transparency."""
    path = Path(image_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {path}")
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported image type: {path.suffix or '(none)'}")

    try:
        with Image.open(path) as source:
            source.load()
            oriented = ImageOps.exif_transpose(source)
            rgba = np.asarray(oriented.convert("RGBA"), dtype=np.uint8)
    except (UnidentifiedImageError, OSError, ValueError) as error:
        raise ValueError(f"Could not decode image: {path}") from error

    rgb = rgba[..., :3]
    valid = rgba[..., 3] > 0
    if rgb.size == 0 or not np.any(valid):
        raise ValueError("The image has no visible pixels")
    return rgb, valid


def measure_brightness(image_path: str | Path) -> BrightnessReport:
    """Measure perceptual luma for any supported RGB, grayscale, or alpha image."""
    rgb, valid = load_image_pixels(image_path)
    pixels = rgb[valid].astype(np.float32) / 255.0

    # Rec. 709/sRGB luma weights. Gamma-encoded luma is intentional here: it
    # matches image/camera brightness controls and human-visible brightness.
    luma = pixels @ np.asarray([0.2126, 0.7152, 0.0722], dtype=np.float32)
    mean = float(np.mean(luma))
    median = float(np.median(luma))
    p05, p95 = (float(value) for value in np.percentile(luma, [5.0, 95.0]))

    return BrightnessReport(
        mean_percent=round(mean * 100.0, 3),
        median_percent=round(median * 100.0, 3),
        darkness_percent=round((1.0 - mean) * 100.0, 3),
        p05_percent=round(p05 * 100.0, 3),
        p95_percent=round(p95 * 100.0, 3),
        shadow_pixels_percent=round(float(np.mean(luma <= 0.10)) * 100.0, 3),
        highlight_pixels_percent=round(float(np.mean(luma >= 0.90)) * 100.0, 3),
        valid_pixels=int(luma.size),
    )


def _validate_led_count(led_count: int) -> int:
    if isinstance(led_count, bool) or int(led_count) != led_count or not 1 <= int(led_count) <= 8:
        raise ValueError("led_count must be an integer between 1 and 8")
    return int(led_count)


def _normalized_led_centers(led_count: int) -> tuple[tuple[float, float], ...]:
    """Place LEDs around the image while keeping low LED counts spatially useful."""
    count = _validate_led_count(led_count)
    if count == 1:
        return ((0.0, 0.0),)
    if count == 2:
        return ((-0.52, 0.0), (0.52, 0.0))
    if count == 4:
        radius = 0.58
        angles = np.deg2rad([-135.0, -45.0, 45.0, 135.0])
    else:
        radius = 0.58
        angles = -np.pi / 2.0 + np.arange(count) * (2.0 * np.pi / count)
    return tuple((float(radius * np.cos(angle)), float(radius * np.sin(angle))) for angle in angles)


def led_circle_layout(width: int, height: int, led_count: int) -> tuple[tuple[float, float, float], ...]:
    """Return display circles as pixel-space (center x, center y, radius)."""
    if width <= 0 or height <= 0:
        raise ValueError("Image dimensions must be positive")
    scale = min(width, height) / 2.0
    radius = scale * (1.38 if led_count == 1 else 0.96)
    return tuple(
        (width / 2.0 + x * scale, height / 2.0 + y * scale, radius)
        for x, y in _normalized_led_centers(led_count)
    )


def _spatial_luma(image_path: str | Path, maximum_edge: int = 512) -> tuple[np.ndarray, np.ndarray]:
    """Load a bounded-resolution luma plane for fast spatial calculations."""
    rgb, valid = load_image_pixels(image_path)
    height, width = rgb.shape[:2]
    if max(height, width) > maximum_edge:
        scale = maximum_edge / max(height, width)
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        rgb = np.asarray(Image.fromarray(rgb, mode="RGB").resize(size, Image.Resampling.BILINEAR))
        valid = np.asarray(
            Image.fromarray(valid.astype(np.uint8) * 255, mode="L").resize(size, Image.Resampling.NEAREST)
        ) > 0
    pixels = rgb.astype(np.float32) / 255.0
    luma = pixels @ np.asarray([0.2126, 0.7152, 0.0722], dtype=np.float32)
    return luma, valid


def recommend_led_pwms(
    image_path: str | Path,
    *,
    led_count: int = 8,
    current_pwm_percent: float = 50.0,
    target_brightness_percent: float = 50.0,
    minimum_pwm_percent: float = 5.0,
    maximum_pwm_percent: float = 100.0,
    overlap_strength: float = 0.62,
) -> MultiLedRecommendation:
    """Calculate independent PWM settings for overlapping circular LED regions.

    Circular Gaussian influence maps represent the light from each LED. Their
    pairwise overlap is assembled into a coupling matrix, then a regularized
    solve finds LED values that compensate for the overlap instead of treating
    every region as isolated.
    """
    count = _validate_led_count(led_count)
    current = _validate_percent("current_pwm_percent", current_pwm_percent)
    target = _validate_percent("target_brightness_percent", target_brightness_percent)
    minimum = _validate_percent("minimum_pwm_percent", minimum_pwm_percent, allow_zero=True)
    maximum = _validate_percent("maximum_pwm_percent", maximum_pwm_percent)
    if minimum >= maximum:
        raise ValueError("minimum_pwm_percent must be less than maximum_pwm_percent")
    if not np.isfinite(overlap_strength) or not 0.35 <= overlap_strength <= 1.2:
        raise ValueError("overlap_strength must be between 0.35 and 1.2")

    report = measure_brightness(image_path)
    luma, valid = _spatial_luma(image_path)
    height, width = luma.shape
    scale = max(1.0, min(width, height) / 2.0)
    yy, xx = np.mgrid[0:height, 0:width]
    normalized_x = (xx - (width - 1) / 2.0) / scale
    normalized_y = (yy - (height - 1) / 2.0) / scale
    valid_float = valid.astype(np.float32)

    influence_maps: list[np.ndarray] = []
    local_brightness: list[float] = []
    sigma = float(overlap_strength if count > 1 else 1.15)
    for center_x, center_y in _normalized_led_centers(count):
        distance_squared = (normalized_x - center_x) ** 2 + (normalized_y - center_y) ** 2
        influence = np.exp(-0.5 * distance_squared / (sigma * sigma)).astype(np.float32) * valid_float
        influence_maps.append(influence)
        local_brightness.append(float(np.sum(influence * luma) / max(float(np.sum(influence)), 1e-6)) * 100.0)

    maps = np.stack(influence_maps)
    overlap = np.empty((count, count), dtype=np.float64)
    combined = np.sum(maps, axis=0)
    for row in range(count):
        denominator = max(float(np.sum(maps[row] * combined)), 1e-9)
        for column in range(count):
            overlap[row, column] = float(np.sum(maps[row] * maps[column])) / denominator

    desired_effective_pwm = np.asarray(
        [current * target / max(brightness, 0.5) for brightness in local_brightness], dtype=np.float64
    )
    regularization = 0.12
    system = overlap.T @ overlap + regularization * np.eye(count)
    # Regularize toward each region's uncoupled recommendation. This stabilizes
    # the inverse while preserving equal PWM values for a uniformly lit image.
    right_hand_side = overlap.T @ desired_effective_pwm + regularization * desired_effective_pwm
    led_pwm = np.linalg.solve(system, right_hand_side)
    led_pwm = np.clip(led_pwm, minimum, maximum)

    return MultiLedRecommendation(
        brightness_percent=round(report.mean_percent, 2),
        led_pwm_percent=tuple(round(float(value), 2) for value in led_pwm),
        local_brightness_percent=tuple(round(value, 2) for value in local_brightness),
    )


def recommend_pwm(
    image_path: str | Path,
    *,
    current_pwm_percent: float = 50.0,
    target_brightness_percent: float = 50.0,
    minimum_pwm_percent: float = 5.0,
    maximum_pwm_percent: float = 100.0,
    deadband_percent: float = 2.0,
) -> PwmRecommendation:
    """Measure an image and recommend the next PWM duty cycle.

    The exposure-control relationship is:

        next PWM = current PWM * target brightness / measured brightness

    This assumes image brightness is approximately proportional to LED power,
    which is the normal first-order model for a camera/LED feedback loop.
    """
    current = _validate_percent("current_pwm_percent", current_pwm_percent)
    target = _validate_percent("target_brightness_percent", target_brightness_percent)
    minimum = _validate_percent("minimum_pwm_percent", minimum_pwm_percent, allow_zero=True)
    maximum = _validate_percent("maximum_pwm_percent", maximum_pwm_percent)
    deadband = _validate_percent("deadband_percent", deadband_percent, allow_zero=True)
    if minimum >= maximum:
        raise ValueError("minimum_pwm_percent must be less than maximum_pwm_percent")

    report = measure_brightness(image_path)
    measured = report.mean_percent
    if abs(measured - target) <= deadband:
        raw_duty = current
        action = "hold"
    else:
        # A 0.5% floor prevents division by zero while correctly driving a fully
        # black frame to the configured maximum.
        raw_duty = current * target / max(measured, 0.5)
        action = "increase" if raw_duty > current else "decrease"

    duty = float(np.clip(raw_duty, minimum, maximum))
    projected = float(np.clip(measured * duty / current, 0.0, 100.0))
    return PwmRecommendation(
        duty_cycle_percent=round(duty, 3),
        pwm_8bit=int(round(duty * 255.0 / 100.0)),
        pwm_10bit=int(round(duty * 1023.0 / 100.0)),
        action=action,
        current_pwm_percent=round(current, 3),
        target_brightness_percent=round(target, 3),
        projected_brightness_percent=round(projected, 3),
        limited_by_safety_bounds=not np.isclose(duty, raw_duty),
        brightness=report,
    )

