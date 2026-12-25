import csv
import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from V2 import audit_dataset, prepare_dataset as prep


def write_rows(path, rows, fields=None):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = self.root / "polyp_v3"
        self.output = self.root / "polyp_v4"
        self.reviews = self.root / "intake.csv"
        rows = []
        for index, split in enumerate(prep.SPLITS):
            image = self.base / "images" / split / "orig.png"
            label = self.base / "labels" / split / "orig.txt"
            image.parent.mkdir(parents=True)
            label.parent.mkdir(parents=True)
            rgb = Image.new("RGB", (20, 15), (100 + index, 0, 0))
            rgb.save(image)
            label.write_text("0 0.5 0.5 0.25 0.25\n", encoding="utf-8")
            rows.append(dict(id=split, group=split, status="accepted", source="V3",
                             split=split, box_count=1, image=f"images\\{split}\\orig.png",
                             label=f"labels\\{split}\\orig.txt", file_sha256=prep.digest(image),
                             pixel_sha256=hashlib.sha256(str(rgb.size).encode()+rgb.tobytes()).hexdigest()))
        write_rows(self.base / "manifest.csv", rows)
        self.first = dict(image="a.png", label="a.txt", source="pi_camera", modality="pi_bench",
                          session_id="s1", video_id="", patient_id="", split="train",
                          review="negative", reviewer="R1")
        self.second = dict(self.first, image="b.png", label="b.txt", review="positive",
                           session_id="s2", split="val")
        Image.new("RGB", (20, 15), "orange").save(self.root / "a.png")
        Image.new("RGB", (20, 15), "blue").save(self.root / "b.png")
        (self.root / "a.txt").write_text("", encoding="utf-8")
        (self.root / "b.txt").write_text("0 0.5 0.5 0.2 0.3\n", encoding="utf-8")

    def test_build_preserves_v3_and_creates_auditable_dataset(self):
        original = prep.digest(self.base / "manifest.csv")
        write_rows(self.reviews, [self.first, self.second])
        originals, additions = prep.audit(self.base, self.reviews)
        prep.build(self.base, self.output, originals, additions)
        report = json.loads((self.output / "reports/summary.json").read_text(encoding="utf-8"))
        self.assertEqual(report["splits"], {"train": 2, "val": 2, "test": 1})
        self.assertEqual(report["added_sessions"], {"train": 1, "val": 1, "test": 0})
        self.assertEqual(report["manifest_sha256"], prep.digest(self.output / "manifest.csv"))
        self.assertEqual(report["base_manifest_sha256"], original)
        self.assertEqual(audit_dataset.audit(self.output)["issues"], [])
        self.assertEqual(prep.digest(self.base / "manifest.csv"), original)
        for row in originals:
            self.assertEqual(prep.digest(self.output / row["image"]), row["file_sha256"])
        with self.assertRaisesRegex(ValueError, "fresh output"):
            prep.build(self.base, self.output, originals, additions)

    def test_dry_run_without_reviews_and_empty_build_refusal(self):
        write_rows(self.reviews, [], self.first.keys())
        args = ["prepare_dataset", "--reviews", str(self.reviews), "--base", str(self.base),
                "--output", str(self.output)]
        with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()) as log:
            prep.main()
        self.assertIn("No reviewed additions", log.getvalue())
        with self.assertRaisesRegex(ValueError, "No reviewed additions"):
            prep.build(self.base, self.output, *prep.audit(self.base, self.reviews))
        self.assertFalse(self.output.exists())

    def test_shared_groups_cannot_cross_splits(self):
        for key in prep.GROUPS:
            with self.subTest(key=key):
                write_rows(self.reviews, [dict(row, **{key: "same"}) for row in (self.first, self.second)])
                with self.assertRaisesRegex(ValueError, "crosses splits"):
                    prep.audit(self.base, self.reviews)

    def test_uncertain_missing_or_mismatched_reviews_fail(self):
        for update in ({"review": "uncertain"}, {"reviewer": ""}, {"review": "positive"},
                       {"label": "missing.txt"}, {"split": ""}, {"session_id": ""}):
            with self.subTest(update=update):
                write_rows(self.reviews, [dict(self.first, **update)])
                with self.assertRaises(ValueError):
                    prep.audit(self.base, self.reviews)
        (self.root / "b.txt").write_text("0 0.5 0.5 1.2 0.1", encoding="utf-8")
        write_rows(self.reviews, [self.second])
        with self.assertRaisesRegex(ValueError, "coordinates"):
            prep.audit(self.base, self.reviews)

    def test_same_pixels_are_rejected_even_after_reencoding(self):
        write_rows(self.reviews, [self.first])
        with Image.open(self.base / "images/test/orig.png") as original:
            original.save(self.root / "a.png", compress_level=0)
        with self.assertRaisesRegex(ValueError, "duplicate pixel_sha256"):
            prep.audit(self.base, self.reviews)
        write_rows(self.reviews, [self.second, self.second])
        with self.assertRaisesRegex(ValueError, "duplicate file_sha256"):
            prep.audit(self.base, self.reviews)

    def test_changed_file_aborts_publication(self):
        write_rows(self.reviews, [self.first])
        rows, additions = prep.audit(self.base, self.reviews)
        (self.root / "a.txt").write_text("0 0.5 0.5 0.2 0.3", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed since audit"):
            prep.build(self.base, self.output, rows, additions)
        self.assertFalse(self.output.exists())
