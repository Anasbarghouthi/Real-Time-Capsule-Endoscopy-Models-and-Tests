"""Offline USB capture and infrared command tests."""
import io
import csv
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from PIL import Image
import capture_images as camera
from control_infrared_leds import set_infrared_leds


class FakePort:
    def __init__(self, data):
        self.data = bytearray(data)
        self.writes = []

    def read(self, count):
        result = bytes(self.data[:count])
        del self.data[:count]
        return result

    def write(self, data):
        self.writes.append(bytes(data))
        return len(data)


class UsbTransferTests(unittest.TestCase):
    def setUp(self):
        buffer = io.BytesIO()
        Image.new("RGB", (4, 3), (90, 30, 10)).save(buffer, format="JPEG")
        self.jpeg = buffer.getvalue()

    def test_normal_and_infrared_capture(self):
        for night, command in ((False, b"C"), (True, b"N")):
            with self.subTest(night=night):
                port = FakePort(f"CAMJPEG_BLOCK {len(self.jpeg)}\n".encode() + self.jpeg)
                self.assertEqual(camera.capture_jpeg(port, night_vision=night), self.jpeg)
                self.assertEqual(port.writes, [command, b"B"])

    def test_invalid_frame_rejected(self):
        port = FakePort(b"CAMJPEG_BLOCK 4\nABCD")
        with self.assertRaisesRegex(RuntimeError, "boundary"):
            camera.capture_jpeg(port)

    def test_capture_reports_duty_without_corrupting_image(self):
        values = list(range(16))
        metadata = b"CAMDUTY automatic 1 " + b" ".join(str(v).encode() for v in values) + b"\n"
        port = FakePort(metadata + f"CAMJPEG_BLOCK {len(self.jpeg)}\n".encode() + self.jpeg)
        received = []
        self.assertEqual(camera.capture_jpeg(port, on_duty=received.append), self.jpeg)
        self.assertEqual(received, [("automatic", 1, values)])

    def test_log_records_matching_image_and_unknown_values(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(camera, "IMAGE_DIR", Path(temp) / "images"):
                log = camera.log_duty(Path("first.jpg"), ("automatic", 0, list(range(16))))
                camera.log_duty(Path("second.jpg"), None)
                with log.open(newline="", encoding="utf-8") as stream:
                    rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0]["image"], rows[0]["ch7_percent"]), ("first.jpg", "7"))
        self.assertEqual((rows[1]["controller_status"], rows[1]["ch0_percent"]), ("not_reported", ""))

    def test_infrared_commands(self):
        for enabled, reply, command in ((True, b"CAMIR ON\n", b"I"),
                                        (False, b"CAMIR OFF\n", b"O")):
            with self.subTest(enabled=enabled):
                port = FakePort(reply)
                set_infrared_leds(port, enabled)
                self.assertEqual(port.writes, [command])

    def test_save_jpeg_in_configured_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            previous = camera.IMAGE_DIR
            try:
                camera.IMAGE_DIR = Path(temp)
                normal = camera.save_jpeg(self.jpeg)
                infrared = camera.save_jpeg(self.jpeg, night_vision=True)
                self.assertTrue(normal.name.startswith("capture_"))
                self.assertTrue(infrared.name.startswith("capture_ir_"))
                self.assertEqual(normal.read_bytes(), self.jpeg)
                self.assertEqual(infrared.read_bytes(), self.jpeg)
            finally:
                camera.IMAGE_DIR = previous

    def test_continuous_capture_saves_every_high_resolution_frame(self):
        buffer = io.BytesIO()
        Image.new("RGB", (640, 480), "black").save(buffer, format="JPEG", quality=90)
        frame = buffer.getvalue()
        with patch.object(camera, "capture_jpeg", side_effect=[frame, frame, KeyboardInterrupt]), \
             patch.object(camera, "save_jpeg", side_effect=[Path("first.jpg"), Path("second.jpg")]) as save, \
             patch.object(camera, "log_duty") as log, \
             patch.object(camera.time, "sleep"), patch("builtins.print"):
            with self.assertRaises(KeyboardInterrupt):
                camera.capture_sequence(None, count=None, night_vision=False, fps=2)
        self.assertEqual(save.call_count, 2)
        self.assertEqual(log.call_count, 2)
        self.assertEqual([c.args[0] for c in save.call_args_list], [frame, frame])

    def test_continuous_capture_rejects_low_resolution(self):
        with patch.object(camera, "capture_jpeg", return_value=self.jpeg), \
             patch.object(camera, "save_jpeg") as save:
            with self.assertRaisesRegex(RuntimeError, "requires at least 640 x 480"):
                camera.capture_sequence(None, count=None, night_vision=False, fps=2)
        save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
