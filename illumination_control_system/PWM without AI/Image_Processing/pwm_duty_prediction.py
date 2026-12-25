"""Predict one LED PWM duty cycle for each grayscale image region."""

import argparse
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError


# Default settings. They can also be changed with command-line arguments.
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR.parents[2]))
from project_data_paths import image_path
RESULT_DIR = image_path("PWM without AI/Image_Processing/result")
FINAL_RESULT_PATH = BASE_DIR / "final result.txt"
ROWS = 4
COLUMNS = 4
DARK_THRESHOLD = 50
MIN_DUTY = 0.0
MAX_DUTY = 100.0
SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg"}


def read_grayscale_image(image_path: Path) -> np.ndarray | None:
    """Read one result image as an independent uint8 grayscale array."""
    try:
        with Image.open(image_path) as pil_image:
            return np.asarray(pil_image.convert("L"), dtype=np.uint8).copy()
    except (UnidentifiedImageError, OSError, ValueError) as error:
        print(f"Could not read {image_path.name}: {error}")
        return None


def divide_image(image: np.ndarray, rows: int, columns: int) -> list[np.ndarray]:
    """Divide an image in row-major order while including every pixel."""
    if image.ndim != 2:
        raise ValueError("The image must be a two-dimensional grayscale array.")
    if rows <= 0 or columns <= 0:
        raise ValueError("rows and columns must be positive integers.")

    height, width = image.shape
    if rows > height or columns > width:
        raise ValueError(
            "rows cannot exceed image height and columns cannot exceed image width."
        )

    regions: list[np.ndarray] = []
    for row_band in np.array_split(image, rows, axis=0):
        regions.extend(np.array_split(row_band, columns, axis=1))
    return regions


def calculate_region_metrics(region: np.ndarray) -> dict[str, int | float]:
    """Calculate pixel weight, average brightness, and darkness measurements."""
    if region.size == 0:
        raise ValueError("A region cannot be empty.")

    pixel_count = int(region.size)
    total_weight = int(np.sum(region, dtype=np.uint64))
    average_brightness = total_weight / pixel_count
    average_darkness = 255.0 - average_brightness
    darkness_percentage = average_darkness * 100.0 / 255.0
    dark_pixel_percentage = (
        float(np.count_nonzero(region <= DARK_THRESHOLD)) * 100.0 / pixel_count
    )

    return {
        "pixel_count": pixel_count,
        "total_weight": total_weight,
        "average_brightness": average_brightness,
        "average_darkness": average_darkness,
        "darkness_percentage": darkness_percentage,
        "dark_pixel_percentage": dark_pixel_percentage,
    }


def calculate_pwm_duty(
    average_brightness: float,
    min_duty: float = MIN_DUTY,
    max_duty: float = MAX_DUTY,
) -> float:
    """Map a dark region to high duty and a bright region to low duty."""
    if not 0.0 <= min_duty <= 100.0 or not 0.0 <= max_duty <= 100.0:
        raise ValueError("PWM duty limits must be between 0 and 100 percent.")
    if min_duty > max_duty:
        raise ValueError("min_duty cannot be greater than max_duty.")

    brightness = float(np.clip(average_brightness, 0.0, 255.0))
    darkness_ratio = (255.0 - brightness) / 255.0
    duty = min_duty + darkness_ratio * (max_duty - min_duty)
    return round(float(np.clip(duty, min_duty, max_duty)), 2)


def predict_image_pwm(
    image: np.ndarray,
    rows: int,
    columns: int,
    min_duty: float = MIN_DUTY,
    max_duty: float = MAX_DUTY,
) -> list[dict[str, int | float]]:
    """Return brightness metrics and PWM duty for every image region."""
    predictions: list[dict[str, int | float]] = []

    for led_number, region in enumerate(divide_image(image, rows, columns), start=1):
        metrics = calculate_region_metrics(region)
        metrics["led_number"] = led_number
        metrics["duty"] = calculate_pwm_duty(
            float(metrics["average_brightness"]),
            min_duty,
            max_duty,
        )
        predictions.append(metrics)

    return predictions


def natural_sort_key(path: Path) -> list[int | str]:
    """Sort numbered files as 1, 2, 3 instead of 1, 10, 11."""
    return [
        int(part) if part.isdigit() else part.casefold()
        for part in re.split(r"(\d+)", path.name)
    ]


def find_result_images() -> list[Path]:
    """Return supported result images in natural filename order."""
    if not RESULT_DIR.exists():
        return []
    return sorted(
        (
            path
            for path in RESULT_DIR.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        ),
        key=natural_sort_key,
    )


def write_final_result(
    all_predictions: list[tuple[str, list[dict[str, int | float]]]],
    output_path: Path = FINAL_RESULT_PATH,
) -> None:
    """Write the requested image and LED duty-cycle structure to a text file."""
    lines: list[str] = []

    for image_number, predictions in all_predictions:
        lines.append("===============")
        lines.append(f"image number : {image_number}")
        for prediction in predictions:
            led_number = int(prediction["led_number"])
            duty = float(prediction["duty"])
            lines.append(f"LED{led_number} duty should be : {duty:.2f}%")

    lines.append("===============")
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def process_result_images(
    rows: int,
    columns: int,
    min_duty: float = MIN_DUTY,
    max_duty: float = MAX_DUTY,
) -> int:
    """Process every result image and create the final PWM text file."""
    image_paths = find_result_images()
    if not image_paths:
        print(f"No result images were found in: {RESULT_DIR}")
        return 0

    all_predictions: list[tuple[str, list[dict[str, int | float]]]] = []

    for image_path in image_paths:
        image = read_grayscale_image(image_path)
        if image is None:
            continue

        predictions = predict_image_pwm(image, rows, columns, min_duty, max_duty)
        image_number = image_path.stem
        all_predictions.append((image_number, predictions))

        print(f"\nImage {image_number}: {rows} x {columns} regions")
        for prediction in predictions:
            print(
                f"  LED{int(prediction['led_number'])}: "
                f"weight={int(prediction['total_weight'])}, "
                f"brightness={float(prediction['average_brightness']):.2f}, "
                f"darkness={float(prediction['darkness_percentage']):.2f}%, "
                f"dark pixels={float(prediction['dark_pixel_percentage']):.2f}%, "
                f"duty={float(prediction['duty']):.2f}%"
            )

    if all_predictions:
        write_final_result(all_predictions)
        print(f"\nPWM configuration saved to: {FINAL_RESULT_PATH}")

    return len(all_predictions)


def parse_arguments() -> argparse.Namespace:
    """Read optional region and duty settings from the command line."""
    parser = argparse.ArgumentParser(
        description="Predict regional LED PWM duty cycles from grayscale result images."
    )
    parser.add_argument("--rows", type=int, default=ROWS, help="Region rows.")
    parser.add_argument("--columns", type=int, default=COLUMNS, help="Region columns.")
    parser.add_argument(
        "--min-duty",
        type=float,
        default=MIN_DUTY,
        help="Minimum allowed PWM duty percentage.",
    )
    parser.add_argument(
        "--max-duty",
        type=float,
        default=MAX_DUTY,
        help="Maximum allowed PWM duty percentage.",
    )
    return parser.parse_args()


def main() -> None:
    """Run PWM prediction using command-line or default parameters."""
    arguments = parse_arguments()
    processed_count = process_result_images(
        rows=arguments.rows,
        columns=arguments.columns,
        min_duty=arguments.min_duty,
        max_duty=arguments.max_duty,
    )
    print(f"Processed images: {processed_count}")


if __name__ == "__main__":
    main()
