"""Run one independent training process at a time. Preserve completed and partial trials."""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from V1.verify import ROOT, checkpoint, sha256
from V2.audit_dataset import audit
from V2.train import verify_additions
from V2.sweep.plan import (BASE, TRIALS, HOME, DATA, EXPERIMENTS, TRAINING, INITIAL,
                           PARENT, V1_REPORT, V2_REPORT, run_id)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, obj):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(obj, stream, indent=2)


def preflight():
    info = verify_additions(DATA)
    report = audit(DATA)
    if report["issues"] or report["manifest_sha256"] != info["manifest_sha256"]:
        raise ValueError(f"Dataset failed audit: {report['issues'][:3]}")
    for folder, weight in [(V1_REPORT, checkpoint()), (V2_REPORT, INITIAL)]:
        baseline = read(folder / "summary.json")
        if (baseline["manifest_sha256"] != info["manifest_sha256"]
                or baseline["weights_sha256"] != sha256(weight)):
            raise ValueError(f"Baseline differs from current inputs: {folder}")
    if read(EXPERIMENTS / PARENT / "candidate.json")["sha256"] != sha256(INITIAL):
        raise ValueError("Original V2 checkpoint changed")
    return info


def train_one(key):
    from ultralytics import YOLO
    name = run_id(key)
    record = read(EXPERIMENTS / name / "experiment.json")
    if sha256(INITIAL) != record["initial_sha256"] or (TRAINING / name).exists():
        raise ValueError("Checkpoint changed or output exists")
    detector = YOLO(str(INITIAL))
    detector.train(data=str(DATA / "data.yaml"), project=str(TRAINING), name=name,
                   **record["parameters"])
    if Path(detector.trainer.best).resolve() != TRAINING / name / "weights/best.pt":
        raise ValueError("Unexpected training output path")


def invoke(args, log):
    with log.open("xb") as stream:
        subprocess.run([sys.executable, "-B", "-u", "-m", *args], cwd=ROOT,
                       stdout=stream, stderr=subprocess.STDOUT, check=True)


def trial(key, info):
    name = run_id(key)
    folder = EXPERIMENTS / name
    output = TRAINING / name
    weights = output / "weights/best.pt"
    params = BASE | TRIALS[key]
    if not folder.exists():
        if output.exists():
            raise FileExistsError(output)
        folder.mkdir()
        save(folder / "experiment.json", dict(
            run_id=name, dataset=info, initial_sha256=sha256(INITIAL), parent_run=PARENT,
            parameters=params, command=[sys.executable, "-B", "-u", "-m", "V2.sweep.run",
                                        "--worker", key, "--epochs", str(params["epochs"])]))
    record = read(folder / "experiment.json")
    if (record["parameters"] != params or record["initial_sha256"] != sha256(INITIAL)
            or record["dataset"] != info or record["parent_run"] != PARENT):
        raise ValueError(f"Refusing to mix different experiments for {name}")
    if not (folder / "candidate.json").exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        if output.exists():
            raise FileExistsError(f"Inspect partial output before recovery: {output}")
        invoke(["V2.sweep.run", "--worker", key, "--epochs", str(params["epochs"])],
               folder / f"train_{stamp}.log")
        save(folder / "candidate.json", dict(
            weights_data=f"full_project/runs/training/{name}/weights/best.pt",
            sha256=sha256(weights), status="Research candidate"))
    if sha256(weights) != read(folder / "candidate.json")["sha256"]:
        raise ValueError(f"Checkpoint changed for {name}")
    validation = folder / "validation"
    if not (validation / "summary.json").exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        invoke(["V2.baseline", "--weights", str(weights), "--dataset", str(DATA),
                "--output", str(validation), "--device", "0"], folder / f"validation_{stamp}.log")
    if read(validation / "summary.json")["weights_sha256"] != sha256(weights):
        raise ValueError(f"Validation checkpoint mismatch for {name}")
    print("Validated", name, flush=True)


def run_all():
    import msvcrt
    with (HOME / "queue.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        print("Auditing inputs", flush=True)
        info = preflight()
        for key in TRIALS:
            print(datetime.now().isoformat(timespec="seconds"), key, flush=True)
            trial(key, info)
        subprocess.run([sys.executable, "-B", "-m", "V2.sweep.report", "--final"], check=True)
        subprocess.run([sys.executable, "-B", "-m", "V1.verify", "--active"], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true")
    mode.add_argument("--worker", choices=TRIALS, help=argparse.SUPPRESS)
    parser.add_argument("--epochs", type=int, choices=[BASE["epochs"]], help=argparse.SUPPRESS)
    args = parser.parse_args()
    os.environ.update(PYTHONUTF8="1", YOLO_OFFLINE="true", YOLO_AUTOINSTALL="false")
    if args.worker:
        train_one(args.worker)
    elif args.execute:
        run_all()
    else:
        print(json.dumps({k: BASE | v for k, v in TRIALS.items()}, indent=2))
