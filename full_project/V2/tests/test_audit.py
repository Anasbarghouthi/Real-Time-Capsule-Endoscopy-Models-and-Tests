"""Synthetic fixtures exercise the read-only dataset audit independently of V1."""

import csv
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from V2.audit_dataset import audit, markdown


class DatasetAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rows = []
        for n, split in enumerate(("train", "val", "test")):
            image = self.root / "images" / split / f"{n}.png"
            label = self.root / "labels" / split / f"{n}.txt"
            image.parent.mkdir(parents=True)
            label.parent.mkdir(parents=True)
            Image.new("L", (12, 8), color=100 + n).save(image)
            label.write_text("0 0.5 0.5 0.4 0.4\n" if n else "", encoding="utf-8")
            self.rows.append(dict(id=str(n), status="accepted", split=split, group=str(n),
                                  session_id=f"run{n}", source="A" if n else "B",
                                  image=image.relative_to(self.root).as_posix(),
                                  label=label.relative_to(self.root).as_posix(), box_count=int(bool(n))))

    def run_audit(self):
        with (self.root / "manifest.csv").open("w", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=self.rows[0])
            writer.writeheader()
            writer.writerows(self.rows)
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        result = audit(self.root)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        return result

    def test_source_risk_and_quality(self):
        self.rows[0]["image"] = r"images\train\0.png"
        result = self.run_audit()
        self.assertFalse(result["issues"])
        self.assertTrue(result["source_predicts_label"])
        self.assertEqual(result["quality"]["B"]["brightness"]["p50"], 100)
        self.assertEqual(result["sources"]["A"]["positive"], 2)
        self.assertIn("source-specific cues", markdown(result))
        self.rows[0]["source"] = "A"
        self.assertFalse(self.run_audit()["source_predicts_label"])

    def test_duplicate_and_split_leakage(self):
        image = (self.root / self.rows[0]["image"]).read_bytes()
        (self.root / self.rows[1]["image"]).write_bytes(image)
        for field in ("group", "session_id"):
            self.rows[1][field] = self.rows[0][field]
        result = self.run_audit()
        self.assertEqual(result["duplicate_images"], 1)
        for field in ("group", "session_id", "pixels"):
            self.assertEqual(result["cross_split_groups"][field], 1)

    def test_corrupt_or_missing_files_and_invalid_boxes(self):
        (self.root / self.rows[0]["label"]).unlink()
        (self.root / self.rows[1]["image"]).write_bytes(b"broken")
        (self.root / self.rows[2]["label"]).write_text("0 nan .4 .1 .2")
        (self.root / "labels/test/orphan.txt").write_text("")
        result = self.run_audit()
        self.assertEqual(result["decoded"], 2)
        self.assertEqual(result["splits"]["train"]["negative"], 0)
        issues = " ".join(result["issues"])
        for message in ("label error", "image error", "invalid normalized", "unlisted labels"):
            self.assertIn(message, issues)

    def test_paths_cannot_point_outside_the_expected_split(self):
        self.rows[0]["image"] = "../external.jpg"
        self.assertIn("invalid image/label path", " ".join(self.run_audit()["issues"]))
