"""Offline tests using real TCP/TLS on loopback and a simulated Pi camera."""

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from Laptop_code.receiver import Receiver
from Respberry_code import pi_sender


def jpeg(color="orange"):
    stream = io.BytesIO()
    Image.new("RGB", (320, 240), color).save(stream, "JPEG")
    return stream.getvalue()


class LinkTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.server = Receiver(("127.0.0.1", 0), tmp.name)
        self.server.start()
        self.addCleanup(self.shutdown)
        self.sender = pi_sender.Sender(*self.server.address)
        self.addCleanup(self.sender.close)
        prompt = patch.object(pi_sender, "getpass", return_value=self.server.code)
        self.ask = prompt.start()
        self.addCleanup(prompt.stop)

    def shutdown(self):
        self.server.stop()
        self.server.join(3)
        self.assertFalse(self.server.is_alive())

    def test_retry_and_next_frame(self):
        first, second = jpeg(), jpeg("blue")
        self.sender.send(1, first)
        self.sender.close()
        self.sender.send(1, first)
        self.sender.send(2, second)
        self.assertEqual(self.server.saved, 2)
        self.assertEqual([p.read_bytes() for p in sorted(self.server.folder.glob("*.jpg"))],
                         [first, second])
        self.assertEqual(self.server.latest[0].size, (320, 240))
        self.ask.assert_called_once()

    def test_wrong_code(self):
        self.ask.return_value = "00000000" if self.server.code != "00000000" else "11111111"
        with self.assertRaisesRegex(ValueError, "Incorrect pairing"):
            self.sender.connect()
        self.assertEqual(list(self.server.folder.iterdir()), [])

    def test_fingerprint_change(self):
        self.sender.pin = "invalid"
        with self.assertRaisesRegex(ValueError, "fingerprint changed"):
            self.sender.connect()
        self.ask.assert_not_called()

    def test_invalid_jpeg(self):
        with self.assertRaisesRegex(ValueError, "rejected"):
            self.sender.send(1, b"not a jpeg")
        self.assertEqual(list(self.server.folder.iterdir()), [])

    def test_partial_frame_then_reconnect(self):
        self.sender.connect()
        self.sender.conn.sendall(pi_sender.HEADER.pack(self.sender.run_id, 1, 1000) + b"partial")
        self.sender.close()
        self.sender.send(1, jpeg())
        self.assertEqual(self.server.saved, 1)
        self.assertEqual(len(list(self.server.folder.iterdir())), 1)

    def test_image_command(self):
        host, port = self.server.address
        path = self.server.folder.parent / "test.jpg"
        path.write_bytes(jpeg())
        with patch.object(sys, "argv", ["pi_sender.py", host, "--port", str(port), "--image", str(path)]):
            pi_sender.main()
        self.assertEqual(next(self.server.folder.glob("*.jpg")).read_bytes(), jpeg())

    def test_camera_command(self):
        host, port = self.server.address
        module = MagicMock()
        camera = module.Picamera2.return_value
        camera.camera_controls = {"FrameDurationLimits": (1000, 250000)}
        request = camera.captured_request.return_value.__enter__.return_value
        request.get_metadata.side_effect = [{"SensorTimestamp": i * 250_000_000} for i in range(9)]
        request.save.side_effect = lambda stream, buf, format: buf.write(jpeg())
        args = ["pi_sender.py", host, "--port", str(port), "--count", "5", "--fps", "2"]
        with patch.dict(sys.modules, picamera2=module), patch.object(sys, "argv", args), \
                patch.object(pi_sender.time, "sleep"):
            pi_sender.main()
        camera.close.assert_called_once()
        self.assertEqual(self.server.saved, 5)
        self.assertEqual(request.get_metadata.call_count, 9)

    @unittest.skipUnless(os.getenv("TEST_WIFI_UI"), "Set TEST_WIFI_UI=1 to run Tk viewer test")
    def test_viewer(self):
        import tkinter as tk
        from Laptop_code.laptop_receiver import Viewer

        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        app = Viewer(root)
        app.server = self.server
        self.sender.send(1, jpeg())
        app.poll()
        root.update_idletasks()
        self.assertEqual(app.values[0].cget("text"), "1")
        self.assertTrue(app.photo)
        self.assertIn("000001.jpg", app.filename.cget("text"))


if __name__ == "__main__":
    unittest.main()
