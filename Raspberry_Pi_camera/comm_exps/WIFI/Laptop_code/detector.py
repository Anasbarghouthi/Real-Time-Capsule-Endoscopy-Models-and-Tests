"""Use the project model's Python environment over private local pipes."""

import json
import os
import subprocess
import sys
from pathlib import Path

WIFI_MODELS = ("V2.09", "V1")
DEFAULT_MODEL = WIFI_MODELS[0]
V209_RUN = "polyp_yolo26s_v2_s09_brightness"


def resolve_weights(version, project):
    """Resolve only the requested Wi-Fi checkpoint, independent of the web app."""
    from V1.verify import checkpoint, sha256
    from project_data_paths import image_path

    if version == "V1":
        return checkpoint()
    if version != "V2.09":
        raise ValueError(f"Unsupported Wi-Fi model {version}")
    record = project / "V2" / "experiments" / V209_RUN / "candidate.json"
    candidate = json.loads(record.read_text(encoding="utf-8"))
    relative = f"full_project/runs/training/{V209_RUN}/weights/best.pt"
    weights = image_path(relative)
    if candidate["weights_data"] != relative or sha256(weights) != candidate["sha256"]:
        raise ValueError("V2.09 checkpoint does not match the recorded brightness trial.")
    return weights


class Detector:
    def __init__(self, version=None):
        # V1.check_pipeline calls Detector() to compare against the web app.
        # The Wi-Fi receiver always passes an explicit version.
        if version is not None and version not in WIFI_MODELS:
            raise ValueError(f"Unsupported Wi-Fi model {version}")
        self.version = version
        self.process = None

    def start(self):
        here = Path(__file__).resolve()
        project = here.parents[4] / "full_project"
        if not (project / "model_web_app.py").is_file():
            raise FileNotFoundError("Run Laptop_code inside Raspberry_Pi_camera/comm_exps/WIFI in the project.")
        python = project / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not python.is_file():
            raise FileNotFoundError(f"Model environment missing. Check {python}")
        self.process = subprocess.Popen(
            [str(python), "-B", "-u", str(here), "--worker", self.version or "app"], cwd=here.parent,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return self._read()["ready"]

    def _read(self):
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("Model stopped unexpectedly. Check the laptop console.")
        result = json.loads(line)
        if "error" in result:
            raise RuntimeError(result["error"])
        return result

    def __call__(self, path):
        self.process.stdin.write(json.dumps(str(path.resolve())) + "\n")
        self.process.stdin.flush()
        return self._read()["detections"]

    def cancel(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()

    def close(self):
        if self.process:
            self.cancel()
            self.process.wait()
            self.process.stdin.close()
            self.process.stdout.close()


def worker(version):
    # Keep library messages out of the JSON reply stream.
    output = sys.stdout
    sys.stdout = sys.stderr

    def reply(**fields):
        print(json.dumps(fields), file=output, flush=True)

    try:
        here = Path(__file__).resolve()
        project = here.parents[4] / "full_project"
        sys.path.insert(0, str(project))
        config = here.parent / ".yolo"
        config.mkdir(exist_ok=True)
        os.environ["YOLO_CONFIG_DIR"] = str(config)
        os.environ["YOLO_AUTOINSTALL"] = "false"
        from model_web_app import find_latest_best_pt, format_prediction
        from src.inference import load_detector, predict_image
        from PIL import Image
        import torch

        weights = find_latest_best_pt() if version == "app" else resolve_weights(version, project)
        model = load_detector(weights)
        device = "0" if torch.cuda.is_available() else "cpu"

        def predict(image):
            return predict_image(model, image, imgsz=640, conf=0.25, device=device)

        predict(Image.new("RGB", (640, 480)))
        name = weights.parents[1].name if version == "app" else version
        reply(ready=f"{name} / {'GPU' if device == '0' else 'CPU'}")
        for line in sys.stdin:
            with Image.open(json.loads(line), formats=["JPEG"]) as image:
                result = predict(image)
            reply(detections=format_prediction(result, model.names)["detections"])
    except Exception as exc:
        reply(error=f"{version} — {type(exc).__name__} — {exc}")


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--worker":
    worker(sys.argv[2])
