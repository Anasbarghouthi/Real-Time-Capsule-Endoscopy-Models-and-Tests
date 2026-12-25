"""Replay Wi-Fi capture decisions offline on fixed-rate, pre-scored frames.

Run from full_project with python -B -m V2.replay scores.csv --confirm 2
Use original timestamps and one row per source frame, preferably at 10+ fps.
Scores below the inference cutoff cannot be recovered by lowering --threshold.

session_id,timestamp_ms,confidence,label
run1,0,0.04,negative
run1,100,0.81,positive
run1,200,0.72,positive
run1,300,0,unknown

Confidence is the top box score on a 0 to 1 scale, or zero for no boxes.
Unknown labels still drive capture decisions but add no negative exposure.
"""

import argparse
import csv
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median


BASE_MS, BOOST_MS, HOLD_MS = 500, 100, 3000


@dataclass(frozen=True)
class Frame:
    ms: float
    score: float
    label: str


def read_sessions(path):
    sessions = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        required = {"session_id", "timestamp_ms", "confidence", "label"}
        if not required.issubset(rows.fieldnames or []):
            raise ValueError("Required columns: " + ", ".join(sorted(required)))
        for row in rows:
            try:
                key = (row["session_id"] or "").strip()
                label = (row["label"] or "").strip().lower()
                ms = float(row["timestamp_ms"])
                score = float(row["confidence"])
                if not key or label not in {"negative", "positive", "unknown"}:
                    raise ValueError("Invalid session_id or label")
                if not math.isfinite(ms) or ms < 0 or not 0 <= score <= 1:
                    raise ValueError("Expected nonnegative time and confidence in [0, 1]")
                frames = sessions.setdefault(key, [])
                if frames and ms <= frames[-1].ms:
                    raise ValueError("Timestamps must increase within a session")
                frames.append(Frame(ms, score, label))
            except (ValueError, TypeError) as error:
                raise ValueError(f"CSV line {rows.line_num}: {error}") from error
    if not sessions:
        raise ValueError("No scored frames found")
    return sessions


@dataclass
class Metrics:
    sampled: int = 0
    events: int = 0
    captured: int = 0
    false_starts: int = 0
    negative_ms: float = 0
    boosted_negative_ms: float = 0
    hit_delays: list = field(default_factory=list)
    boost_delays: list = field(default_factory=list)

    def report(self):
        return {
            "sampled_frames": self.sampled,
            "positive_events": self.events,
            "events_sampled": self.captured,
            "events_with_hit": len(self.hit_delays),
            "events_with_boost_request": len(self.boost_delays),
            "median_hit_delay_ms": median(self.hit_delays) if self.hit_delays else None,
            "median_boost_delay_ms": median(self.boost_delays) if self.boost_delays else None,
            "false_boost_starts": self.false_starts,
            "negative_ms": self.negative_ms,
            "boosted_negative_ms": self.boosted_negative_ms,
            "false_starts_per_negative_minute": (
                self.false_starts * 60000 / self.negative_ms if self.negative_ms else None
            ),
            "boosted_negative_fraction": (
                self.boosted_negative_ms / self.negative_ms if self.negative_ms else None
            ),
        }


def replay(sessions, threshold=0.25, confirm=1):
    """Count events on the complete timeline. Only sampled scores affect the camera."""
    if not 0 < threshold <= 1 or confirm < 1:
        raise ValueError("Use 0 < threshold <= 1 and confirm >= 1")
    stats = Metrics()
    gaps = 0
    for frames in sessions.values():
        due = frames[0].ms
        until = streak = 0
        boosted = False
        onset = None
        for i, frame in enumerate(frames):
            now = frame.ms
            if frame.label != "positive":
                onset = None
            elif onset is None:
                onset = now
                stats.events += 1
                captured = hit = requested = False

            # Take the first available frame on or after each scheduled capture.
            # Keep the grid anchored to prevent drift and skip missed time slots.
            if now >= due:
                stats.sampled += 1
                above = frame.score >= threshold
                streak = streak + 1 if above else 0
                if above and (boosted or streak >= confirm):
                    if not boosted and frame.label == "negative":
                        stats.false_starts += 1
                    until = now + HOLD_MS
                previous_boost = boosted
                boosted = now < until
                period = BOOST_MS if boosted else BASE_MS
                if boosted != previous_boost:
                    due = now + period
                else:
                    due += (1 + (now - due) // period) * period

                if onset is not None:
                    if not captured:
                        stats.captured += 1
                        captured = True
                    if above and not hit:
                        stats.hit_delays.append(now - onset)
                        hit = True
                    if above and boosted and not requested:
                        stats.boost_delays.append(now - onset)
                        requested = True

            # Every source label covers the interval up to the next timestamp.
            # Do not extrapolate beyond the last observation in each session.
            if i + 1 < len(frames):
                dt = frames[i + 1].ms - now
                if dt > BOOST_MS * 1.5:
                    gaps += 1
                if frame.label == "negative":
                    stats.negative_ms += dt
                    if boosted:
                        stats.boosted_negative_ms += dt

    return {
        "mode": "Offline simulation without network, sensor or inference delays",
        "policy": {"base_fps": 2, "boost_fps": 10, "hold_ms": HOLD_MS,
                   "threshold": threshold, "consecutive_hits_to_start": confirm},
        "sessions": len(sessions),
        "source_frames": sum(map(len, sessions.values())),
        "source_gaps_over_150_ms": gaps,
        "metrics": stats.report(),
        "interpretation": [
            "A positive event is a contiguous run of positive source labels.",
            "A hit is a sampled score at or above threshold. Localization is unverified.",
            "Boost delay measures time to the first hit requesting or extending a boost.",
            "Medians exclude missed events. Null means no eligible observations.",
            "Gaps over 150 ms can hide detections and bias duration estimates.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--threshold", type=float, default=0.25)
    parser.add_argument("--confirm", type=int, default=1,
                        help="Consecutive sampled hits required to start a boost (default 1)")
    args = parser.parse_args()
    try:
        print(json.dumps(replay(read_sessions(args.csv), args.threshold, args.confirm), indent=2))
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
