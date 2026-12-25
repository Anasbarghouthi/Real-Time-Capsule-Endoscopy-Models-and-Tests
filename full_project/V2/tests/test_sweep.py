import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from V1.verify import sha256
from V2.sweep import report
from V2.sweep.plan import BASE, TRIALS, run_id


class SweepTests(unittest.TestCase):
    def test_independent_lower_rate_trials(self):
        configs = [BASE | v for v in TRIALS.values()]
        self.assertEqual(len(TRIALS), 10)
        self.assertEqual(len({run_id(k).casefold() for k in TRIALS}), 10)
        self.assertEqual(len({tuple(sorted(c.items())) for c in configs}), 10)
        for c in configs:
            self.assertEqual(c["optimizer"], "AdamW")
            self.assertLess(c["lr0"], 0.002)
            self.assertFalse(c["exist_ok"])
            self.assertEqual(c["split"], "val")
            self.assertNotIn("resume", c)

    def test_error_limits_precede_score(self):
        base = dict(version="V2", fn=8, fp=9, specificity=96.81,
                    localized_recall=89.88, box_precision=76.34)
        rows = [base, dict(base, version="too_many_misses", fn=9, box_precision=100),
                dict(base, version="too_many_alarms", fp=10, box_precision=99),
                dict(base, version="improved", box_precision=78)]
        self.assertEqual([r["version"] for r in report.rank(rows)[:2]], ["improved", "V2"])
        self.assertEqual(report.rank(rows[:-1])[0]["version"], "V2")

    def test_incomplete_trials_never_produce_winner(self):
        with patch("sys.argv", ["report", "--final"]), patch.object(report, "compare", return_value=[]), \
                patch("sys.stdout"), patch("sys.stderr"), self.assertRaises(SystemExit):
            report.main()

    def test_mixed_reports_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "best.pt"
            path.write_bytes(b"example")
            op = dict(threshold=0.25, images=1023, tp=733, fn=8, fp=9, tn=273)
            valid = dict(split="val", manifest_sha256="v4", weights_sha256=sha256(path),
                         imgsz=640, score_floor=0.01, iou_match=0.5, operating_point=op)
            report.check_report(valid, "v4", path)
            for change in [dict(split="test"), dict(manifest_sha256="v3"),
                           dict(operating_point=dict(op, threshold=0.5)), dict(weights_sha256="other")]:
                with self.assertRaises(ValueError):
                    report.check_report(valid | change, "v4", path)
