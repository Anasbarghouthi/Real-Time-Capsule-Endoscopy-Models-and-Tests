"""Regression checks for model identity, matching, threshold sweeps and run isolation."""
import csv
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from model_web_app import ModelRequestHandler, find_latest_best_pt
from src.inference import CONFIDENCE, IMGSZ
from V1.verify import checkpoint
from V2 import train
from V2.baseline import ROOT, validation
from V2.compare import compare
from V2.metrics import iou, match, measure
from V2.score_session import camera_frames
from PIL import Image


class BaselineTests(unittest.TestCase):
    def test_pi_tune_requires_matching_parent_weights_and_data(self):
        parent = "polyp_yolo26s_v2_fine_tune_example"
        with tempfile.TemporaryDirectory() as tmp, patch.object(train, "HERE", Path(tmp)):
            root = Path(tmp)
            trial = root / "experiments" / parent
            trial.mkdir(parents=True)
            weights = root / parent / "weights/best.pt"
            weights.parent.mkdir(parents=True)
            weights.write_bytes(b"stage one")
            (trial / "candidate.json").write_text(json.dumps({"sha256": train.sha256(weights)}))
            (trial / "experiment.json").write_text(json.dumps({
                "run_id": parent, "dataset": {"manifest_sha256": "v4"}}))
            info = {"base_manifest_sha256": "v4"}
            cmd = train.command("pi_tune", root, root, "new", candidate=parent, info=info)
            self.assertEqual(Path(cmd[cmd.index("--model") + 1]), weights)
            self.assertNotIn("--test-after", cmd)
            with self.assertRaises(ValueError):
                train.command("pi_tune", root, root, "new")
            with self.assertRaisesRegex(ValueError, "original dataset"):
                train.candidate_weights(parent, root, {"base_manifest_sha256": "v3"})
            weights.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                train.candidate_weights(parent, root, info)

    def test_application_baseline(self):
        self.assertEqual(checkpoint(), find_latest_best_pt().resolve())
        self.assertEqual((CONFIDENCE, IMGSZ), (ModelRequestHandler.conf, ModelRequestHandler.imgsz))

    def test_localization_and_duplicate_boxes(self):
        box = (.5, .5, .3, .3)
        far = (.1, .1, .1, .1)
        self.assertEqual(iou(box, far), 0)
        self.assertAlmostEqual(iou(box, box), 1)
        self.assertEqual(match([box], [(.4, box), (.8, box)], .25), (1, 1, 0))
        stats = measure([dict(truth=[box], predictions=[(.75, far)])], .25)
        self.assertEqual(stats["recall"], 100)
        self.assertEqual(stats["localized_recall"], 0)
        self.assertEqual(stats["box_fp"], 1)
        self.assertEqual(stats["box_fn"], 1)
        self.assertIsNone(stats["specificity"])

    def test_validation_ignores_test_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "manifest.csv").write_text("status,split\naccepted,test\n", encoding="utf-8")
            self.assertEqual(list(validation(folder)), [])

    def test_recorded_operating_point_can_be_reproduced(self):
        folder = ROOT / "experiments/EXP_01_V1_baseline"
        with gzip.open(folder / "predictions.jsonl.gz", "rt", encoding="utf-8") as data:
            rows = [json.loads(line) for line in data]
        report = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(measure(rows, CONFIDENCE), report["operating_point"])
        with (folder / "thresholds.csv").open(encoding="utf-8") as f:
            sweep = list(csv.DictReader(f))
        self.assertEqual(len(sweep), 19)
        with self.assertRaisesRegex(ValueError, "same validation"):
            compare(report, dict(report, manifest_sha256="changed"))

    def test_session_timestamps(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("a.jpg", "b.jpg"):
                Image.new("RGB", (20, 20)).save(folder / name)
            self.assertEqual([ms for _, ms, _ in camera_frames(folder)], ["", ""])
            (folder / "timing.csv").write_text(
                "image,sensor_ns\na.jpg,125000000\nb.jpg,225000000\n", encoding="utf-8")
            self.assertEqual([ms for _, ms, _ in camera_frames(folder)], [0, 100])

    def test_training_is_separate_from_deployment(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for key in ("fine_tune", "retrain"):
                cmd = train.command(key, folder, folder, "candidate")
                model = Path(cmd[cmd.index("--model") + 1])
                self.assertEqual(model.name, "best.pt" if key == "fine_tune" else "yolo26s.pt")
                self.assertNotIn("--test-after", cmd)
                self.assertNotIn("--exist-ok", cmd)
                self.assertNotIn("application_model.json", " ".join(cmd))
            (folder / "candidate").mkdir()
            with self.assertRaisesRegex(ValueError, "Existing training"):
                train.command("fine_tune", folder, folder, "candidate")
            with patch("sys.argv", ["train", "--execute", "--dataset", tmp]), \
                    patch("subprocess.run") as launch, patch("sys.stderr"), patch("sys.stdout"):
                with self.assertRaises(SystemExit):
                    train.main()
                launch.assert_not_called()
