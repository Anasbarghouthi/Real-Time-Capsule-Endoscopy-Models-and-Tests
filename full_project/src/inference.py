"""Experimental inference using the deployed app's loader and RGB conventions."""
from model_web_app import load_model
from V1.verify import PROFILE

IMGSZ = PROFILE["imgsz"]
CONFIDENCE = PROFILE["confidence"]


def load_detector(path):
    if not path.is_file():
        raise FileNotFoundError(f"Missing model weights: {path}")
    model = load_model(path)
    if model.names != {0: PROFILE["class"]}:
        raise ValueError(f"Expected a detector with class 0 = polyp, found {model.names}")
    return model


def predict_image(model, image, *, imgsz=IMGSZ, conf=CONFIDENCE, device=""):
    """Return raw YOLO results so callers can choose display or evaluation units."""
    kwargs = dict(source=image.convert("RGB"), imgsz=imgsz, conf=conf, verbose=False, save=False)
    if device:
        kwargs["device"] = device
    return model.predict(**kwargs)[0]
