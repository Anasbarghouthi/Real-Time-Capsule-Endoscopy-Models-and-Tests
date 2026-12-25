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

DETECTION = {"confidence": 84.0, "box": {"x": 0.2, "y": 0.2, "width": 0.3, "height": 0.3}}


def jpeg(color="orange"):
    stream = io.BytesIO()
    Image.new("RGB", (320, 240), color).save(stream, "JPEG")
    return stream.getvalue()


class LinkTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.detector = MagicMock(return_value=[])
        self.detector.start.return_value = "Test detector"
        self.server = Receiver(("127.0.0.1", 0), tmp.name, self.detector)
        self.server.start()
        self.addCleanup(self.shutdown)
        self.assertTrue(self.server.ready.wait(3))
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
        self.assertEqual(self.detector.call_count, 2)

    def test_detection_hold_retry_and_expiry(self):
        self.detector.side_effect = [[DETECTION], [], [DETECTION], [], []]
        with patch("Laptop_code.receiver.time") as clock:
            for i, t, boost in [(1, 0, True), (1, 1, True), (2, 2, True),
                                (3, 2.5, True), (4, 4, True), (5, 5.5, False)]:
                clock.monotonic.return_value = t
                self.sender.send(i, jpeg())
                self.assertEqual(self.sender.boost, boost)
                self.assertEqual(self.server.latest.boost, boost)
        self.assertEqual(self.detector.call_count, 5)
        self.assertEqual(self.server.saved, 5)

    def test_inference_failure(self):
        self.detector.side_effect = RuntimeError("worker failed")
        with self.assertRaisesRegex(ValueError, "inference failed"):
            self.sender.send(1, jpeg())
        self.server.join(3)
        self.assertIn("worker failed", self.server.error)
        self.assertEqual(next(self.server.folder.glob("*.jpg")).read_bytes(), jpeg())

    def test_rate_cap(self):
        with patch.object(sys, "argv", ["pi_sender.py", "127.0.0.1", "--fps", "11"]), \
                patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
            pi_sender.main()

    def test_camera_changes_rate_without_restarting(self):
        host, port = self.server.address
        module = MagicMock()
        camera = module.Picamera2.return_value
        camera.camera_controls = {"FrameDurationLimits": (1000, 1000000)}
        request = camera.captured_request.return_value.__enter__.return_value
        request.get_metadata.side_effect = [{"SensorTimestamp": ms * 1000000}
                                            for ms in [0, 500, 600, 700, 1100]]
        request.save.side_effect = lambda stream, buf, format: buf.write(jpeg())
        self.detector.side_effect = [[], [DETECTION], [], []]
        args = ["pi_sender.py", host, "--port", str(port), "--count", "4"]
        with patch.dict(sys.modules, picamera2=module), patch.object(sys, "argv", args), \
                patch.object(pi_sender.time, "sleep"), patch("Laptop_code.receiver.BOOST_SECONDS", 3), \
                patch("Laptop_code.receiver.time") as clock:
            clock.monotonic.side_effect = [0, 0, 1, 1, 4.5, 4.5, 5, 5]
            pi_sender.main()
        camera.start.assert_called_once()
        camera.close.assert_called_once()
        self.assertEqual(request.get_metadata.call_count, 5)
        self.assertEqual([c.args[0]["FrameDurationLimits"] for c in camera.set_controls.call_args_list],
                         [(500000, 500000), (100000, 100000), (500000, 500000)])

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
        self.detector.return_value = [DETECTION]
        self.sender.send(1, jpeg())
        app.poll()
        root.update_idletasks()
        self.assertEqual(app.values[0].cget("text"), "1")
        self.assertTrue(app.photo)
        self.assertIn("000001.jpg", app.filename.cget("text"))
        self.assertIn("84.0%", app.verdict.cget("text"))
        self.assertIn("10 fps", app.verdict.cget("text"))

    @unittest.skipUnless(os.getenv("TEST_WIFI_UI"), "Set TEST_WIFI_UI=1 to run Tk viewer test")
    def test_switch_between_sessions(self):
        import tkinter as tk
        from Laptop_code.laptop_receiver import Viewer

        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        app = Viewer(root)
        self.assertEqual(app.version.get(), "V2.09")
        with patch("Laptop_code.laptop_receiver.Receiver") as receiver:
            app.host.set("127.0.0.1")
            for version in ("V2.09", "V1"):
                app.version.set(version)
                app.toggle_server()
                self.assertEqual(receiver.call_args.kwargs["version"], version)
                self.assertTrue(app.version.instate(["disabled"]))
                app.server.ready.is_set.return_value = False
                app.server.latest = None
                app.server.error = None
                app.server.is_alive.return_value = False
                app.poll()
                self.assertTrue(app.version.instate(["readonly", "!disabled"]))


@unittest.skipUnless(os.getenv("TEST_WIFI_MODEL"), "Requires full_project and the shared test dataset")
class ProjectModelTest(unittest.TestCase):
    def test_real_model_over_wifi_protocol(self):
        for version, options in (("V2.09", {}), ("V1", {"version": "V1"})):
            with self.subTest(version=version):
                self.check_transfer(version, options)

    def check_transfer(self, version, options):
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        from project_data_paths import image_path

        samples = image_path("full_project/datasets/polyp_v3/images/test")
        sample = samples / "base_test_262e3e7c-0463-4af6-b02a-a4ceb8387148.jpg"
        negative = samples / "negative_00004_0f6bd435-df6c-4f22-9ad1-b2424e1ab3d6.jpg"
        with tempfile.TemporaryDirectory() as tmp:
            server = Receiver(("127.0.0.1", 0), tmp, **options)
            server.start()
            sender = pi_sender.Sender(*server.address)
            try:
                server.ready.wait(120)
                self.assertTrue(server.ready.is_set(), server.error)
                self.assertTrue(server.model_name.startswith(version + " / "), server.model_name)
                with patch.object(pi_sender, "getpass", return_value=server.code):
                    sender.send(1, negative.read_bytes())
                    self.assertFalse(sender.boost)
                    sender.send(2, sample.read_bytes())
                    self.assertTrue(sender.boost)
                    self.assertGreaterEqual(server.latest.confidence, 25)
                    print(server.model_name, server.latest.confidence)
                    self.assertEqual((server.folder / server.latest.name).read_bytes(), sample.read_bytes())
                    import time
                    time.sleep(3.1)
                    sender.send(3, negative.read_bytes())
                    self.assertFalse(sender.boost)
                    sender.send(4, jpeg())
                    print("Orange control, detector confidence:", server.latest.confidence)
            finally:
                sender.close()
                server.stop()
                server.join(5)
                self.assertFalse(server.is_alive())


if __name__ == "__main__":
    unittest.main()
