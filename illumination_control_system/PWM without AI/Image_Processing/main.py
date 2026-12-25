"""Convert source images to grayscale and calculate regional brightness."""

from pathlib import Path
import sys
from typing import Optional

import numpy as np
from PIL import Image, UnidentifiedImageError


# Configurable project settings.
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR.parents[2]))
from project_data_paths import image_path
SOURCE_DIR = image_path("PWM without AI/Image_Processing/source")
RESULT_DIR = image_path("PWM without AI/Image_Processing/result")
ROWS = 4
COLUMNS = 4
DARK_THRESHOLD = 50
BRIGHT_THRESHOLD = 230
SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg"}


def create_directories() -> None:
    """Create the source and result directories when they do not exist."""
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)


def read_image(image_path: Path) -> Optional[np.ndarray]:
    """Read an image and return an independent uint8 RGB pixel array."""
    try:
        with Image.open(image_path) as pil_image:
            return np.asarray(pil_image.convert("RGB"), dtype=np.uint8).copy()
    except (UnidentifiedImageError, OSError, ValueError) as error:
        print(f"Could not read {image_path.name}: {error}")
        return None


def convert_to_grayscale(image: np.ndarray) -> np.ndarray:
    """Convert an RGB array to grayscale with integer-only calculations."""
    if image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("The input must be an RGB image with shape (height, width, 3).")

    # uint32 prevents overflow and leaves the original image unchanged.
    rgb = image.astype(np.uint32, copy=False)
    grayscale = (
        (77 * rgb[:, :, 0] + 150 * rgb[:, :, 1] + 29 * rgb[:, :, 2]) >> 8
    )
    return grayscale.astype(np.uint8)


def divide_image(image: np.ndarray, rows: int, columns: int) -> list[np.ndarray]:
    """Divide a grayscale image into regions while keeping every pixel."""
    if image.ndim != 2:
        raise ValueError("The input must be a two-dimensional grayscale image.")
    if rows <= 0 or columns <= 0:
        raise ValueError("ROWS and COLUMNS must be positive integers.")

    height, width = image.shape
    if rows > height or columns > width:
        raise ValueError(
            "ROWS cannot exceed image height and COLUMNS cannot exceed image width."
        )

    regions: list[np.ndarray] = []
    for row_band in np.array_split(image, rows, axis=0):
        regions.extend(np.array_split(row_band, columns, axis=1))
    return regions


def calculate_pixel_weight(region: np.ndarray) -> dict[str, int | float]:
    """Calculate grayscale weight and brightness statistics for one region."""
    if region.size == 0:
        raise ValueError("A region cannot be empty.")

    pixel_count = int(region.size)
    total_weight = int(np.sum(region, dtype=np.uint64))
    dark_count = int(np.count_nonzero(region <= DARK_THRESHOLD))
    bright_count = int(np.count_nonzero(region >= BRIGHT_THRESHOLD))

    return {
        "pixel_count": pixel_count,
        "total_weight": total_weight,
        "average_weight": total_weight / pixel_count,
        "minimum": int(np.min(region)),
        "maximum": int(np.max(region)),
        "dark_percentage": 100.0 * dark_count / pixel_count,
        "bright_percentage": 100.0 * bright_count / pixel_count,
    }


def save_image(image: np.ndarray, image_number: int) -> Path:
    """Save a grayscale image as a sequentially numbered PNG file."""
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = RESULT_DIR / f"{image_number}.png"
    Image.fromarray(image, mode="L").save(output_path, format="PNG")
    return output_path


def find_source_images() -> list[Path]:
    """Return supported source images sorted by filename."""
    return sorted(
        (
            path
            for path in SOURCE_DIR.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        ),
        key=lambda path: path.name.casefold(),
    )


def display_region_statistics(
    image_name: str,
    regions: list[np.ndarray],
    columns: int,
) -> None:
    """Print the calculated statistics for all image regions."""
    print(f"\nImage: {image_name}")
    for index, region in enumerate(regions, start=1):
        statistics = calculate_pixel_weight(region)
        row_number = (index - 1) // columns + 1
        column_number = (index - 1) % columns + 1

        print(
            f"  Region {index:02d} (row {row_number}, column {column_number}): "
            f"pixels={statistics['pixel_count']}, "
            f"total={statistics['total_weight']}, "
            f"average={statistics['average_weight']:.2f}, "
            f"min={statistics['minimum']}, "
            f"max={statistics['maximum']}, "
            f"dark={statistics['dark_percentage']:.2f}%, "
            f"bright={statistics['bright_percentage']:.2f}%"
        )


def main() -> None:
    """Process every supported image in the source directory."""
    create_directories()
    source_images = find_source_images()

    if not source_images:
        raise SystemExit(f"No PNG, JPG, or JPEG images were found in: {SOURCE_DIR}")

    successful_count = 0

    for image_path in source_images:
        rgb_image = read_image(image_path)
        if rgb_image is None:
            continue

        try:
            grayscale_image = convert_to_grayscale(rgb_image)
            regions = divide_image(grayscale_image, ROWS, COLUMNS)
            display_region_statistics(image_path.name, regions, COLUMNS)

            successful_count += 1
            output_path = save_image(grayscale_image, successful_count)
            print(f"  Saved grayscale image: {output_path.name}")
        except (ValueError, OSError) as error:
            print(f"Could not process {image_path.name}: {error}")

    if successful_count == 0:
        raise SystemExit("No source images could be processed; PWM prediction was not started.")

    print(f"\nSuccessfully processed images: {successful_count}")


if __name__ == "__main__":
    main()
