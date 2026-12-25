"""Validate a proposed V2 run. Only --execute starts training. No promotion step."""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from V1.verify import ROOT, checkpoint, sha256
from V2.audit_dataset import audit
from V2.prepare_dataset import image_path

HERE = Path(__file__).parent
CONFIG = json.loads((HERE / "configs/training.json").read_text(encoding="utf-8"))


def verify_additions(dataset):
    path = dataset / "reports/summary.json"
    if not path.exists():
        raise ValueError(f"No reviewed polyp_v4 at {dataset}. See V2/data/README.md.")
    info = json.loads(path.read_text(encoding="utf-8-sig"))
    if info.get("dataset") != CONFIG["dataset"] or not info.get("added_splits", {}).get("train"):
        raise ValueError("The training split needs reviewed new examples.")
    if info.get("manifest_sha256") != sha256(dataset / "manifest.csv"):
        raise ValueError("Dataset manifest differs from the prepared version.")
    # Only use the prepared split layout. Never follow a stale YAML into another dataset.
    from scripts.train_yolo_model import parse_simple_yaml
    splits = parse_simple_yaml(dataset / "data.yaml")
    if splits != {s: f"images/{s}" for s in ("train", "val", "test")}:
        raise ValueError("Unexpected dataset paths. Recheck the polyp_v4 descriptor.")
    return info


def candidate_weights(parent, training_root, info):
    if not parent or Path(parent).name != parent or not parent.startswith("polyp_yolo26s_v2_"):
        raise ValueError("Provide the completed V2 run ID with --candidate.")
    trial = HERE / "experiments" / parent
    candidate = json.loads((trial / "candidate.json").read_text(encoding="utf-8"))
    prior = json.loads((trial / "experiment.json").read_text(encoding="utf-8"))
    if (prior["run_id"] != parent or
            info.get("base_manifest_sha256") != prior["dataset"]["manifest_sha256"]):
        raise ValueError("Build the new dataset from the candidate's original dataset.")
    weights = training_root / parent / "weights/best.pt"
    if sha256(weights) != candidate["sha256"]:
        raise ValueError("Candidate checkpoint hash mismatch.")
    return weights


def command(experiment, dataset, training_root, run_id, *, candidate=None, info=None):
    policy = CONFIG["experiments"][experiment]
    if policy["initial"] == "candidate":
        initial = candidate_weights(candidate, training_root, info or {})
    elif candidate is not None:
        raise ValueError("--candidate is only for pi_tune.")
    else:
        initial = checkpoint() if policy["initial"] == "V1" else ROOT / policy["initial"]
    if not initial.is_file():
        raise ValueError(f"Missing initial weights {initial}")
    if (training_root / run_id).exists():
        raise ValueError("Existing training run. Choose a fresh run ID.")
    flags = {key: CONFIG[key] for key in ("imgsz", "batch", "seed", "device")}
    flags.update(epochs=policy["epochs"], patience=policy["patience"])
    args = [sys.executable, "-B", str(ROOT / "scripts/train_yolo_model.py"),
            "--data", str(dataset / "data.yaml"), "--model", str(initial),
            "--project", str(training_root), "--name", run_id]
    for flag, value in flags.items():
        args.extend(["--" + flag, str(value)])
    return args


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", choices=CONFIG["experiments"], nargs="?", default="fine_tune")
    parser.add_argument("--dataset", type=Path, default=image_path("full_project/datasets/" + CONFIG["dataset"]))
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--candidate", help="Completed V2 run ID to start pi_tune from")
    args = parser.parse_args()
    dataset = args.dataset.resolve()
    training_root = image_path("full_project/runs/training")
    run_id = f"polyp_yolo26s_v2_{args.experiment}_{datetime.now(timezone.utc):%Y%m%d_%H%M%S_%f}"
    try:
        info = verify_additions(dataset)
    except (ValueError, OSError) as exc:
        if args.execute or args.experiment == "pi_tune":
            parser.error(str(exc))
        info = None
        print("Pending data.", exc)
    try:
        call = command(args.experiment, dataset, training_root, run_id,
                       candidate=args.candidate, info=info)
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    print("Training preview", subprocess.list2cmdline(call), flush=True)
    if info is None:
        return
    print("New sessions by split", info["added_sessions"])
    if not args.execute:
        print("Dry run. Add --execute to audit the dataset and start this experiment.")
        return
    report = audit(dataset)
    if report["issues"] or report["manifest_sha256"] != info["manifest_sha256"]:
        parser.error(f"Recheck dataset integrity. {report['issues'][:4]}")
    if report["source_predicts_label"]:
        print("Warning: no recorded source contains both label outcomes.", flush=True)
    trial = HERE / "experiments" / run_id
    trial.mkdir(parents=True, exist_ok=False)
    model_input = Path(call[call.index("--model")+1])
    record = dict(run_id=run_id, dataset=info, command=call, initial_sha256=sha256(model_input))
    if args.candidate:
        record["parent_run"] = args.candidate
    (trial / "experiment.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    subprocess.run(call, cwd=ROOT, check=True)
    result = training_root / run_id / "weights/best.pt"
    digest = sha256(result)
    (trial / "candidate.json").write_text(json.dumps(dict(
        weights_data=f"full_project/runs/training/{run_id}/weights/best.pt",
        sha256=digest, status="Candidate awaiting validation"
    ), indent=2), encoding="utf-8")
    print("Candidate saved. Deployment unchanged.", result)


if __name__ == "__main__":
    main()
