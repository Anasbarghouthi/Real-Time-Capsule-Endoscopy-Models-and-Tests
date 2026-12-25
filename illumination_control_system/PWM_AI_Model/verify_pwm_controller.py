from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from pwm_controller import led_circle_layout, measure_brightness, recommend_led_pwms, recommend_pwm


def save_image(path: Path, value) -> Path:
    pixels = np.full((20, 30, 3), value, dtype=np.uint8)
    Image.fromarray(pixels, mode="RGB").save(path)
    return path


class PwmControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.tmp_path = Path(self.temporary_directory.name)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_black_gray_white_measurement(self) -> None:
        black = measure_brightness(save_image(self.tmp_path / "black.png", 0))
        gray = measure_brightness(save_image(self.tmp_path / "gray.png", 128))
        white = measure_brightness(save_image(self.tmp_path / "white.png", 255))
        self.assertEqual(black.mean_percent, 0.0)
        self.assertTrue(50.1 <= gray.mean_percent <= 50.3)
        self.assertEqual(white.mean_percent, 100.0)
        self.assertGreater(black.darkness_percent, gray.darkness_percent)
        self.assertGreater(gray.darkness_percent, white.darkness_percent)

    def test_pwm_is_monotonic_for_arbitrary_brightness(self) -> None:
        duties = []
        for value in [0, 32, 64, 128, 192, 255]:
            result = recommend_pwm(save_image(self.tmp_path / f"{value}.png", value))
            duties.append(result.duty_cycle_percent)
        self.assertEqual(duties, sorted(duties, reverse=True))
        self.assertEqual(duties[0], 100.0)
        self.assertEqual(duties[-1], 25.0)

    def test_rgb_luma_and_register_outputs(self) -> None:
        red = np.zeros((10, 10, 3), dtype=np.uint8)
        red[..., 0] = 255
        path = self.tmp_path / "red.png"
        Image.fromarray(red, mode="RGB").save(path)
        result = recommend_pwm(path, current_pwm_percent=40, target_brightness_percent=40)
        self.assertTrue(21.2 <= result.brightness.mean_percent <= 21.3)
        self.assertEqual(result.action, "increase")
        self.assertTrue(0 <= result.pwm_8bit <= 255)
        self.assertTrue(0 <= result.pwm_10bit <= 1023)

    def test_transparent_pixels_are_ignored(self) -> None:
        rgba = np.zeros((10, 10, 4), dtype=np.uint8)
        rgba[0, 0] = [255, 255, 255, 255]
        path = self.tmp_path / "alpha.png"
        Image.fromarray(rgba, mode="RGBA").save(path)
        report = measure_brightness(path)
        self.assertEqual(report.valid_pixels, 1)
        self.assertEqual(report.mean_percent, 100.0)

    def test_holds_inside_deadband(self) -> None:
        image = save_image(self.tmp_path / "near_target.png", 128)
        result = recommend_pwm(image, current_pwm_percent=37, target_brightness_percent=50)
        self.assertEqual(result.action, "hold")
        self.assertEqual(result.duty_cycle_percent, 37.0)

    def test_random_image_returns_finite_safe_configuration(self) -> None:
        generator = np.random.default_rng(20261106)
        pixels = generator.integers(0, 256, size=(137, 211, 3), dtype=np.uint8)
        path = self.tmp_path / "random-content.webp"
        Image.fromarray(pixels, mode="RGB").save(path, lossless=True)
        result = recommend_pwm(path, current_pwm_percent=61, target_brightness_percent=47)
        self.assertTrue(0.0 <= result.brightness.mean_percent <= 100.0)
        self.assertTrue(5.0 <= result.duty_cycle_percent <= 100.0)
        self.assertTrue(np.isfinite(result.projected_brightness_percent))

    def test_led_count_is_configurable_from_one_to_eight(self) -> None:
        image = save_image(self.tmp_path / "uniform.png", 90)
        for led_count in range(1, 9):
            result = recommend_led_pwms(image, led_count=led_count)
            self.assertEqual(len(result.led_pwm_percent), led_count)
            self.assertTrue(all(5.0 <= pwm <= 100.0 for pwm in result.led_pwm_percent))

    def test_bright_side_reduces_nearby_led(self) -> None:
        pixels = np.zeros((120, 200, 3), dtype=np.uint8)
        pixels[:, :100] = 255
        path = self.tmp_path / "bright_left.png"
        Image.fromarray(pixels, mode="RGB").save(path)
        result = recommend_led_pwms(path, led_count=2)
        self.assertLess(result.led_pwm_percent[0], result.led_pwm_percent[1])
        self.assertGreater(result.local_brightness_percent[0], result.local_brightness_percent[1])

    def test_uniform_image_produces_balanced_leds(self) -> None:
        image = save_image(self.tmp_path / "balanced.png", 80)
        result = recommend_led_pwms(image, led_count=8)
        self.assertLess(max(result.led_pwm_percent) - min(result.led_pwm_percent), 0.1)

    def test_led_circles_overlap(self) -> None:
        circles = led_circle_layout(400, 400, 8)
        first_x, first_y, first_radius = circles[0]
        second_x, second_y, second_radius = circles[1]
        center_distance = ((first_x - second_x) ** 2 + (first_y - second_y) ** 2) ** 0.5
        self.assertLess(center_distance, first_radius + second_radius)


if __name__ == "__main__":
    unittest.main()

