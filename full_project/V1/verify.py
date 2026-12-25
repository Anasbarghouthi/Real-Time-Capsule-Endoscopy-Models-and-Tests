"""Check the original checkpoint independently of later deployment choices."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = json.loads(Path(__file__).with_name("profile.json").read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checkpoint():
    path = ROOT / PROFILE["weights"]
    if sha256(path) != PROFILE["sha256"]:
        raise ValueError(f"The V1 checkpoint differs from its recorded SHA-256: {path}")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--active", action="store_true", help="Also check the running app's selection")
    args = parser.parse_args()
    path = checkpoint()
    print(f"V1 checksum verified. {path}")
    if args.active:
        from model_web_app import find_latest_best_pt
        if find_latest_best_pt().resolve() != path.resolve():
            raise SystemExit("The web app currently selects a different model.")
        print("V1 is the selected application model.")


if __name__ == "__main__":
    main()
