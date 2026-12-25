"""Summarize the V1 threshold sweep and the project's matched illumination trials."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from V1.verify import ROOT, PROFILE

EXPERIMENTS = ROOT / "V2/experiments"
BASE = EXPERIMENTS / "EXP_01_V1_baseline"
VIDEO = EXPERIMENTS / "EXP_08_illumination_replay"
OUT = EXPERIMENTS / "EXP_02_threshold_analysis"


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def trials():
    # Rendered stimulus contains 28 trials of 12 s each, sampled at 10 fps.
    # Trial effects run over [2, 10) seconds. Repeated frames are correlated.
    notes = ROOT.parent / "GI illumination experiment/Trial timestamps.txt"
    descriptions = [line.split(maxsplit=3) for line in notes.read_text(encoding="utf-8-sig").splitlines()
                    if line[:1].isdigit() and "-" in line[:11] and line[2:3] == ":"]
    rows = read_csv(VIDEO / "scores.csv")
    if len(descriptions) != 28 or len(rows) != 3360 or any(
            float(row["timestamp_ms"]) != 100*i for i, row in enumerate(rows)):
        raise ValueError("This report requires the original 28-trial recording sampled at 10 fps.")
    results = []
    for i, (interval, _, scene, description) in enumerate(descriptions):
        def flagged(index):
            window = rows[120*index+20:120*index+100]
            return sum(float(r["confidence"]) >= PROFILE["confidence"] for r in window)
        ref, count = flagged("ABC".index(scene)), flagged(i)
        results.append(dict(trial=i+1, interval=interval, scene=scene, effect=description,
                            middle_frames=80, reference_flags=ref, flags=count, delta=count-ref))
    return results


def plot(sweep, results):
    navy, teal, amber, gray = "#182e47", "#007e78", "#bb4f12", "#52677e"
    fig, (a, b) = plt.subplots(1, 2, figsize=(13, 5.9), gridspec_kw={"width_ratios":[1.17, 1]})
    fig.subplots_adjust(left=.065, right=.963, bottom=.22, top=.735, wspace=.36)
    fig.text(.04, .925, "YOLO26s V1    /    Threshold and lighting checks", fontsize=21,
             fontweight="bold", color=navy)
    fig.text(.04, .865, "Validation images measure localization. The video measures changes in trigger behavior.",
             fontsize=12, color=gray)
    for ax in (a, b):
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, labelcolor=gray, pad=7)
        ax.set_axisbelow(True)
    a.set_title("A    Validation  ·  753 annotated boxes", loc="left", fontsize=12,
                fontweight="bold", color=navy, pad=15)
    x = [float(row["threshold"]) for row in sweep]
    for key, name, color in [("box_precision", "Precision", teal), ("box_recall", "Recall", amber)]:
        a.plot(x, [float(row[key]) for row in sweep], color=color, label=name,
               marker="o", linewidth=2.4, markersize=4)
    a.axvline(.25, color=navy, linestyle="--", linewidth=1.1)
    a.text(.27, 30, "Live setting\n0.25", fontsize=10, color=navy)
    a.legend(loc="lower left", frameon=False)
    a.set_ylim(0, 103)
    a.set_xticks([.05, .25, .45, .65, .85, .95])
    a.set_xlabel("Confidence threshold", color=gray, labelpad=9)
    a.yaxis.set_major_formatter(PercentFormatter(100))
    a.grid(axis="y", color="#e2e9f0")
    b.set_title("B    Scene B  ·  flagged frames out of 80", loc="left", fontsize=12,
                fontweight="bold", color=navy, pad=15)
    selected = [r for r in results if r["scene"] == "B"]
    flags = [r["flags"] for r in selected]
    bars = b.barh(range(5), flags, color=[gray, teal, teal, teal, teal], height=.54)
    b.bar_label(bars, padding=5, color=navy, fontweight="bold")
    b.set_yticks(range(5), ["Reference", "Moving glare", "Shadow + glare", "Dimming", "Overexposure"])
    b.invert_yaxis()
    b.set_xlim(0, 88)
    b.grid(axis="x", color="#e2e9f0")
    b.set_xlabel("Flags at confidence 0.25", color=gray, labelpad=9)
    fig.text(.04, .045, "A   One match per target at IoU ≥ 0.50.      B   Same source clip, seconds 2–10. Frames have no ground-truth labels.",
             color=gray, fontsize=10)
    fig.savefig(OUT / "diagnostics.png", dpi=135)
    plt.close(fig)


def main():
    for folder in (BASE, VIDEO):
        summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        if summary["weights_sha256"] != PROFILE["sha256"]:
            raise ValueError("Use the pinned V1 experiments for this reference plot.")
    results = trials()
    OUT.mkdir(exist_ok=True)
    with (OUT / "illumination_trials.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    plot(read_csv(BASE / "thresholds.csv"), results)
    print(OUT / "diagnostics.png")


if __name__ == "__main__":
    main()
