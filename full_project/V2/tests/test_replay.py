"""Verify policy timing and outcome accounting without a camera or a detector."""

import tempfile
import unittest
from pathlib import Path

from V2.replay import Frame, read_sessions, replay


class ReplayTests(unittest.TestCase):
    def test_brief_event_between_captures(self):
        frames = [Frame(t, 1 if t == 100 else 0, "positive" if t == 100 else "negative")
                  for t in range(0, 1001, 100)]
        stats = replay({"s": frames})["metrics"]
        self.assertEqual(stats["sampled_frames"], 3)
        self.assertEqual(stats["positive_events"], 1)
        self.assertEqual(stats["events_sampled"], 0)
        self.assertIsNone(stats["median_hit_delay_ms"])
        self.assertEqual(stats["boosted_negative_fraction"], 0)

    def test_single_false_start_with_hold_refresh(self):
        frames = [Frame(t, 0.8 if t in (0, 1000) else 0, "negative")
                  for t in range(0, 6001, 100)]
        stats = replay({"s": frames})["metrics"]
        self.assertEqual(stats["false_boost_starts"], 1)
        self.assertEqual(stats["false_starts_per_negative_minute"], 10)
        self.assertEqual(stats["negative_ms"], 6000)
        self.assertEqual(stats["boosted_negative_ms"], 4000)
        self.assertAlmostEqual(stats["boosted_negative_fraction"], 2 / 3)
        self.assertEqual(stats["sampled_frames"], 45)

    def test_confirmation_uses_sampled_frames(self):
        frames = [Frame(t, 0.25 if t >= 100 else 0, "positive" if t >= 100 else "unknown")
                  for t in range(0, 1101, 100)]
        stats = replay({"s": frames}, confirm=2)["metrics"]
        self.assertEqual(stats["sampled_frames"], 4)
        self.assertEqual(stats["events_with_boost_request"], 1)
        self.assertEqual(stats["median_hit_delay_ms"], 400)
        self.assertEqual(stats["median_boost_delay_ms"], 900)
        self.assertIsNone(stats["false_starts_per_negative_minute"])

    def test_sessions_reset_and_unknown_excluded(self):
        a = [Frame(0, 1, "unknown"), Frame(100, 0, "unknown")]
        b = [Frame(0, 0, "negative"), Frame(100, 0, "negative")]
        stats = replay({"a": a, "b": b})["metrics"]
        self.assertEqual(stats["negative_ms"], 100)
        self.assertEqual(stats["sampled_frames"], 3)
        self.assertEqual(stats["false_boost_starts"], 0)
        self.assertEqual(stats["boosted_negative_ms"], 0)

    def test_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scores.csv"
            header = "session_id,timestamp_ms,confidence,label\ns,0,1,positive\n"
            path.write_text(header + "s,100,0.03,negative\n", encoding="utf-8")
            self.assertEqual(read_sessions(path)["s"][1], Frame(100, 0.03, "negative"))
            for row in ("s,0,0,positive", "s,1,20,negative", "s,1,nan,unknown",
                        "s,1,0,unreviewed", "s,inf,1,negative"):
                path.write_text(header + row, encoding="utf-8")
                with self.subTest(row=row), self.assertRaisesRegex(ValueError, "line 3"):
                    read_sessions(path)


if __name__ == "__main__":
    unittest.main()
