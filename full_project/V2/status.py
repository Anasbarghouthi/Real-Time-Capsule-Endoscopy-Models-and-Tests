"""Read the latest V2 experiment files without launching a training process."""
import csv
import json
from datetime import datetime

from V2.train import HERE, image_path


def main():
    record = max((HERE / "experiments").glob("polyp_yolo26s_v2_*/experiment.json"),
                 key=lambda p: p.stat().st_mtime_ns, default=None)
    if not record:
        print("No V2 training record yet.")
        return
    run = record.parent
    if run.name.startswith("polyp_yolo26s_v2_s"):
        from V2.sweep.plan import HOME, TRIALS, run_id
        completed = sum((run.parent / run_id(k) / "validation/summary.json").is_file()
                        for k in TRIALS)
        print("V2 sweep:", completed, "of", len(TRIALS), "validated. See make sweep-report.")
        selected = HOME / "results/selected.json"
        if selected.is_file():
            print("Validation choice", json.loads(selected.read_text(encoding="utf-8"))["version"])
            print("Comparison", HOME / "results/comparison.md")
    args = json.loads(record.read_text(encoding="utf-8"))["command"]
    folder = image_path("full_project/runs/training") / run.name
    print("Latest V2 run", run.name)
    results = folder / "results.csv"
    if results.is_file():
        with results.open(encoding="utf-8-sig", newline="") as stream:
            rows = [r for r in csv.DictReader(stream, skipinitialspace=True) if all(r.values())]
        if rows:
            row = {key.strip(): val.strip() for key, val in rows[-1].items()}
            print("Recorded epoch", row["epoch"], "of", args[args.index("--epochs") + 1],
                  "at", datetime.fromtimestamp(results.stat().st_mtime).isoformat(timespec="seconds"))
            for key in ("metrics/precision(B)", "metrics/recall(B)", "metrics/mAP50-95(B)"):
                if key in row:
                    print(key, row[key])
    else:
        print("No completed epoch recorded yet.")
    print("Checkpoint folder", folder / "weights")
    for name in ("best.pt", "last.pt"):
        path = folder / "weights" / name
        if path.is_file():
            print(name, path.stat().st_size, "bytes")
    if (run / "candidate.json").exists():
        print("Training completed. Candidate recorded.")
    else:
        print("No final candidate yet. This snapshot does not check process activity.")
    comparison = run / "comparison.txt"
    if comparison.is_file():
        print("Validation comparison", comparison)


if __name__ == "__main__":
    main()
