"""Check source sampling, mask conversion and the Pi recording protocol offline."""
import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from PIL import Image

from V2.capsule import build
from V2.pi_capture import collect


class IntakeTests(unittest.TestCase):
    def test_source_split(self):
        videos = [build.POSITIVE_VIDEO] + [f"{j:016x}" for j in range(36)]
        keys = [f"{video}_{idx}" for video in videos for idx in range(90)]
        chosen = build.select_negatives(keys)
        self.assertEqual(chosen, build.select_negatives(reversed(keys)))
        self.assertEqual(len(chosen), 400)
        for video in videos:
            where = {s for k, s in chosen.items() if k.startswith(video)}
            self.assertEqual(len(where), 1)
            if video == build.POSITIVE_VIDEO:
                self.assertEqual(where, {"train"})

    def test_annotation_and_misalignment(self):
        image = Image.new("RGB", (10, 10), "black")
        mask = Image.new("L", (10, 10), 0)
        mask.paste(255, (2, 2, 8, 8))
        buf = io.BytesIO()
        image.save(buf, "PNG")
        maskbuf = io.BytesIO()
        mask.save(maskbuf, "PNG")
        seg = MagicMock()
        seg.read.side_effect = [buf.getvalue(), maskbuf.getvalue(),
                                b"class_name,xmin,ymin,xmax,ymax\npolyp,2,2,7,7\n", buf.getvalue()]
        _, label = build.annotation(seg, "frame", image)
        self.assertEqual(list(map(float, label.split())), [0, .5, .5, .6, .6])
        with self.assertRaisesRegex(ValueError, "mismatch"):
            build.annotation(seg, "frame", Image.new("RGB", (10, 10), "red"))

    def test_redundant_chain(self):
        rows = [({"id": k, "original_image": k}, None, None) for k in "abc"]
        kept, removed = build.prune(rows, [("a","b"),("b","c")])
        self.assertEqual(removed, ["b"])
        self.assertEqual(kept, [rows[0], rows[2]])

    def test_pi_protocol(self):
        self.assertEqual(sum(n for _, n, _ in collect.PLAN)*len(collect.SPLITS), 2200)
        self.assertEqual(len(set(k for k, _, _ in collect.PLAN)), 8)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "trial"
            camera = MagicMock()
            request = camera.captured_request.return_value.__enter__.return_value
            request.get_metadata.side_effect = [{"SensorTimestamp": i*100000000} for i in range(3)]
            request.save.side_effect = lambda _, path: Image.new("RGB", (640, 480)).save(path)
            collect.record(camera, folder, 3)
            with (folder / "timing.csv").open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 3)
            self.assertEqual(float(rows[-1]["interval_ms"]), 100)
            self.assertTrue(all((folder / row["image"]).exists() for row in rows))
            self.assertTrue((folder / "complete.txt").exists())
            self.assertEqual(collect.check_clip(folder, 3), 10)
            with self.assertRaises(ValueError):
                collect.check_clip(folder, 4)
            (folder / "frame_000001.jpg").write_bytes(b"interrupted")
            with self.assertRaises(OSError):
                collect.check_clip(folder, 3)
            with self.assertRaises(FileExistsError):
                collect.record(camera, folder, 3)
