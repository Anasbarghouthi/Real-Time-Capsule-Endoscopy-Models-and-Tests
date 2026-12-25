"""Check direct, /predict and Wi-Fi model-worker outputs for identical JPEGs."""
import io
import json
import sys
import tempfile
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

from PIL import Image
import model_web_app as app
from project_data_paths import image_path
from src.inference import predict_image
from V1.verify import ROOT, checkpoint


def fixtures(folder):
    for color in ("black", "orange"):
        path = folder / (color + ".jpg")
        Image.new("RGB", (640, 480), color).save(path, "JPEG", quality=85)
        yield color, path
    root = image_path("full_project/datasets/polyp_v3/images/val")
    for group in ("negative", "base"):
        yield group, next(iter(sorted(root.glob(f"{group}_*.jpg"))))


def post(address, jpeg):
    client = HTTPConnection(*address, timeout=60)
    try:
        client.request("POST", "/predict", body=jpeg, headers={"Content-Type": "image/jpeg"})
        response = client.getresponse()
        data = json.loads(response.read())
        if response.status != 200:
            raise RuntimeError(data)
        return data
    finally:
        client.close()


def main():
    weights = checkpoint()
    if app.find_latest_best_pt().resolve() != weights:
        raise SystemExit("The app no longer selects V1. Check its configuration before comparing.")
    sys.path.insert(0, str(ROOT.parent))
    from Raspberry_Pi_camera.comm_exps.WIFI.Laptop_code.detector import Detector
    import torch

    class Handler(app.ModelRequestHandler):
        model = app.load_model(weights)
        device = "0" if torch.cuda.is_available() else "cpu"

    wifi = Detector()
    with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            print("Wi-Fi worker", wifi.start())
            for label, path in fixtures(Path(tmp)):
                jpeg = path.read_bytes()
                with Image.open(io.BytesIO(jpeg)) as image:
                    result = predict_image(Handler.model, image, device=Handler.device)
                direct = app.format_prediction(result, Handler.model.names)
                web = post(server.server_address, jpeg)
                wireless = wifi(path)
                if direct != web or direct["detections"] != wireless:
                    raise RuntimeError(f"Predictions differ on {label}. Check preprocessing and settings.")
                print(f"{label}: all three paths agree, {len(wireless)} boxes, "
                      f"top score {wireless[0]['confidence'] if wireless else 0}%")
        finally:
            wifi.close()
            server.shutdown()
            thread.join()
    checkpoint()


if __name__ == "__main__":
    main()
