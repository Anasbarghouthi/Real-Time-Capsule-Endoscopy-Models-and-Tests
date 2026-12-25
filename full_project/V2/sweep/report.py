"""Compare ten V2 candidates against the original V1 and V2 on polyp_v4 validation."""
import argparse
import csv
import gzip
import json

from V1.verify import checkpoint, sha256
from V2.baseline import write_csv
from V2.metrics import measure
from V2.sweep.plan import (BASE, TRIALS, DATA, EXPERIMENTS, HOME, INITIAL, PARENT,
                           TRAINING, V1_REPORT, V2_REPORT, run_id)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [{k.strip(): v.strip() for k, v in row.items()}
                for row in csv.DictReader(stream)]


def check_report(report, manifest, weights):
    op = report["operating_point"]
    if (report["split"] != "val" or report["manifest_sha256"] != manifest
            or report["weights_sha256"] != sha256(weights)
            or (report["imgsz"], report["score_floor"], report["iou_match"]) != (640, 0.01, 0.5)
            or (op["images"], op["threshold"]) != (1023, 0.25)
            or op["tp"] + op["fn"] != 741 or op["tn"] + op["fp"] != 282):
        raise ValueError(f"Different data, settings or weights for {weights}")


def rank(rows):
    """Keep V2's miss and false-alarm limits, then balance three validation metrics."""
    ref = next(r for r in rows if r["version"] == "V2")
    for row in rows:
        row["eligible"] = row["fn"] <= ref["fn"] and row["fp"] <= ref["fp"]
        row["score"] = round((row["specificity"] + row["box_precision"]
                              + row["localized_recall"]) / 3, 4)
    return sorted(rows, key=lambda r: (not r["eligible"], -r["score"],
                                       -r["localized_recall"], r["fp"], r["fn"], r["version"]))


def compare():
    manifest = sha256(DATA / "manifest.csv")
    sources = [("V1", V1_REPORT, checkpoint()), ("V2", V2_REPORT, INITIAL)]
    for key in TRIALS:
        name = run_id(key)
        folder = EXPERIMENTS / name
        if not (folder / "validation/summary.json").is_file():
            continue
        record = load(folder / "experiment.json")
        if (record["parameters"] != BASE | TRIALS[key] or record["parent_run"] != PARENT
                or record["initial_sha256"] != sha256(INITIAL)):
            raise ValueError(f"Unexpected configuration for {key}")
        sources.append((key, folder / "validation", TRAINING / name / "weights/best.pt"))
    rows = []
    for key, folder, weights in sources:
        report = load(folder / "summary.json")
        check_report(report, manifest, weights)
        cases = table(folder / "cases.csv")
        ids = {(c["id"], c["source"], c["targets"]) for c in cases}
        if not rows:
            reference = ids
        if len(ids) != 1023 or ids != reference:
            raise ValueError(f"Validation examples differ for {key}")
        capsule = next(s for s in table(folder / "sources.csv") if s["source"] == "Kvasir-Capsule")
        if int(capsule["images"]) != 57 or int(capsule["tn"]) + int(capsule["fp"]) != 57:
            raise ValueError("Unexpected capsule background count")
        op = report["operating_point"]
        params = BASE | TRIALS[key] if key in TRIALS else {}
        peak = None
        if params:
            history = table(weights.parents[1] / "results.csv")
            if len(history) != BASE["epochs"]:
                raise ValueError(f"Incomplete training for {key}")
            peak = max(history, key=lambda h: float(h["metrics/mAP50-95(B)"]))
        rows.append(dict(version=key, lr0=params.get("lr0", ""), **op,
                         capsule_fp=int(capsule["fp"]), controls_fp=measure(report["controls"], .25)["fp"],
                         peak_epoch=peak["epoch"] if peak else "",
                         peak_map=peak["metrics/mAP50-95(B)"] if peak else "",
                         median_ms=report["latency_ms"]["median"],
                         model=report["model"], weights=str(weights), sha256=report["weights_sha256"]))
    return rank(rows)


def markdown(rows):
    n = len(rows) - 2
    lines = ["# YOLO V2 fine-tuning comparison", ""]
    if n == len(TRIALS):
        winner = rows[0]
        best_trial = next(r for r in rows if r["version"] in TRIALS)
        quietest = min(rows, key=lambda r: (r["fp"], r["fn"]))
        lines += [f"**Validation choice is {winner['version']}**",
                  f"The highest ranked new run is {best_trial['version']}.",
                  f"The selected checkpoint is `{winner['weights']}`.",
                  "The app still uses V1.", "",
                  f"{quietest['version']} had the fewest false alarms ({quietest['fp']}) "
                  f"and missed {quietest['fn']} positive images. The original V2 missed eight.", ""]
    else:
        lines += [f"{n} of {len(TRIALS)} trials validated. Selection pending.", ""]
    lines += [
        "All versions use the same 1,023 validation images, confidence 0.25 and IoU 0.50.",
        "A candidate must match or improve both original V2 image error counts.",
        "The score averages specificity, box precision and localized recall with equal weight.",
        "Ties favor higher localized recall, then fewer false alarms, then fewer misses.",
        "Scores and recall are percentages. Capsule false alarms are included in overall false alarms.",
        "",
        "| Version | Eligible | Score | False alarms / 282 | Capsule / 57 | Misses / 741 | Recall | Localized recall | Box precision | Box recall |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append("| {version} | {eligible} | {score:.3f} | {fp} | {capsule_fp} | {fn} | "
                     "{recall:.2f} | {localized_recall:.2f} | {box_precision:.2f} | {box_recall:.2f} |".format(**r))
    lines += ["", "## Interpretation", "",
              "Image recall counts any detection on a positive frame, even a misplaced box. "
              "Localized recall requires a match to an annotated polyp. This split has no positive capsule frames. "
              "The ranking cannot establish sensitivity on capsule polyps or Raspberry Pi performance. "
              "Small differences on this validation set may reflect sampling variation. "
              "The test set was reserved for a later evaluation.", "",
              "## Training settings", "",
              "Each trial starts from the same V2 best checkpoint and runs three full epochs. "
              "Trial 01 uses AdamW at 0.0001 with mosaic probability 0.5. "
              "Each following entry gives the change from trial 01.", ""]
    for key, delta in TRIALS.items():
        lines.append(f"- {key} | " + (", ".join(f"{k} = {v}" for k,v in delta.items()) or "reference settings"))
    return "\n".join(lines) + "\n"


def interactive(rows):
    versions = []
    for r in rows:
        key = r["version"]
        folder = V1_REPORT if key == "V1" else V2_REPORT if key == "V2" else EXPERIMENTS / run_id(key) / "validation"
        with gzip.open(folder / "predictions.jsonl.gz", "rt", encoding="utf-8") as stream:
            backgrounds = [case for case in map(json.loads, stream) if case["source"] == "Kvasir-Capsule"]
        if len(backgrounds) != 57 or any(c["truth"] for c in backgrounds):
            raise ValueError("Unexpected capsule subset")
        points = []
        for entry in table(folder / "thresholds.csv"):
            p = {k: float(entry[k]) if entry[k] else None for k in
                 ("threshold", "fp", "fn", "recall", "localized_recall", "box_precision", "box_recall")}
            p["capsule"] = measure(backgrounds, p["threshold"])["fp"]
            points.append(p)
        if ([p["threshold"] for p in points] != [i / 100 for i in range(5, 100, 5)]
                or points[4]["capsule"] != r["capsule_fp"]
                or any(points[4][k] != r[k] for k in ("fp", "fn", "box_precision", "localized_recall"))):
            raise ValueError(f"Threshold data differ from the selection report for {key}")
        versions.append(dict(name=key, points=points))
    template = (HOME / "viewer.html").read_text(encoding="utf-8")
    return template.replace("/*DATA*/[]", json.dumps(versions))


def changed_frames(winner):
    """Show new errors as well as recovered frames using unrounded scores."""
    def frames(folder):
        with gzip.open(folder / "predictions.jsonl.gz", "rt", encoding="utf-8") as stream:
            return {r["id"]: r for r in map(json.loads, stream)}

    original = frames(V2_REPORT)
    chosen = frames(EXPERIMENTS / winner["model"] / "validation")
    changes = []
    for key, old in original.items():
        new = chosen[key]
        if old["truth"] != new["truth"] or old["file"] != new["file"]:
            raise ValueError(f"Different input for {key}")
        before, after = [max((p[0] for p in c["predictions"]), default=0.0) for c in (old, new)]
        if (before >= 0.25) == (after >= 0.25):
            continue
        if old["truth"]:
            outcome = "new miss" if after < 0.25 else "recovered positive"
        else:
            outcome = "cleared false alarm" if after < 0.25 else "new false alarm"
        changes.append(dict(outcome=outcome, id=key, source=old["source"], file=old["file"],
                            v2_confidence=before, selected_confidence=after))
    return sorted(changes, key=lambda r: r["outcome"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    rows = compare()
    report = markdown(rows)
    print(report)
    if args.final:
        if len(rows) != len(TRIALS) + 2:
            parser.error("Missing validation results. No final selection.")
        dest = HOME / "results"
        dest.mkdir(exist_ok=True)
        if (dest / "selected.json").exists():
            if load(dest / "selected.json") != rows[0]:
                raise ValueError("Previous selection differs. Preserve the original results.")
            return
        html = interactive(rows)
        changes = changed_frames(rows[0])
        if changes:
            write_csv(dest / "changed_frames.csv", changes)
            report += ("\n## Image-level changes from V2\n\n"
                       "The [frame review list](changed_frames.csv) includes both corrected and new errors. "
                       "A recovered positive means the selected model flagged a positive image. "
                       "Check box placement separately.\n\n")
            for outcome in ("recovered positive", "new miss", "cleared false alarm", "new false alarm"):
                count = sum(c["outcome"] == outcome for c in changes)
                report += f"- {outcome.capitalize()} ({count})\n"
        write_csv(dest / "comparison.csv", rows)
        with (dest / "comparison.html").open("x", encoding="utf-8") as out:
            out.write(html)
        with (dest / "comparison.md").open("x", encoding="utf-8") as out:
            out.write(report)
        with (dest / "selected.json").open("x", encoding="utf-8") as out:
            json.dump(rows[0], out, indent=2)


if __name__ == "__main__":
    main()
