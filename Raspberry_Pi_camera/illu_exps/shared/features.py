"""Feature extraction shared by training and desktop inference."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


HISTOGRAM_BINS = 16
FEATURE_NAMES = tuple(
    [f"histogram_{index:02d}" for index in range(HISTOGRAM_BINS)]
    + [
        "mean_luma",
        "p05_luma",
        "p95_luma",
        "contrast_std",
        "shadow_fraction",
        "highlight_fraction",
        "log_laplacian_variance",
        "long_edge_fraction",
        "aspect_ratio",
    ]
)


def read_image(path: Path) -> np.ndarray:
    data = np.fromfile(path, dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not read image: {path}")
    return image


def extract_features(image: np.ndarray) -> np.ndarray:
    """Return the fixed 25-element feature vector used by the tiny MLP."""
    if image.ndim == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    elif image.ndim == 2:
        gray = image
    else:
        raise ValueError(f"Expected a 2-D or 3-D image, got shape {image.shape}")

    gray_float = gray.astype(np.float32) / 255.0
    histogram_256 = np.bincount(gray.reshape(-1), minlength=256)
    histogram = histogram_256.reshape(HISTOGRAM_BINS, 256 // HISTOGRAM_BINS).sum(axis=1)
    histogram = histogram.astype(np.float32) / max(1, gray.size)
    cumulative = np.cumsum(histogram_256)
    p05 = np.searchsorted(cumulative, max(1, int(np.ceil(0.05 * gray.size)))) / 255.0
    p95 = np.searchsorted(cumulative, max(1, int(np.ceil(0.95 * gray.size)))) / 255.0
    if gray.shape[0] >= 3 and gray.shape[1] >= 3:
        integer_gray = gray.astype(np.int32)
        laplacian = (
            integer_gray[:-2, 1:-1]
            + integer_gray[2:, 1:-1]
            + integer_gray[1:-1, :-2]
            + integer_gray[1:-1, 2:]
            - 4 * integer_gray[1:-1, 1:-1]
        )
        laplacian_variance = float(laplacian.var())
    else:
        laplacian_variance = 0.0
    height, width = gray.shape

    scalars = np.asarray(
        [
            gray_float.mean(),
            p05,
            p95,
            gray_float.std(),
            np.mean(gray_float <= 0.04),
            np.mean(gray_float >= 0.96),
            np.log1p(laplacian_variance),
            min(1.0, max(height, width) / 640.0),
            np.clip(width / max(1, height), 0.25, 4.0),
        ],
        dtype=np.float32,
    )
    features = np.concatenate([histogram, scalars]).astype(np.float32)
    if features.shape != (len(FEATURE_NAMES),):
        raise AssertionError(f"Feature shape mismatch: {features.shape}")
    return features

