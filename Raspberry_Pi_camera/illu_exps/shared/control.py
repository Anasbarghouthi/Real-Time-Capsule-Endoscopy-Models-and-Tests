"""One policy per run. Positions are clockwise from the selected first LED."""
from functools import lru_cache
import math
from pathlib import Path

import cv2
import numpy as np

SIZE = (640, 480)
STEP = 5.0
CHANNELS = 4


def check_vector(values, maximum):
    if (not isinstance(values, list) or len(values) != CHANNELS or
            any(type(x) not in (int, float) or not math.isfinite(x) or
                not 0 <= x <= maximum for x in values)):
        raise ValueError("Expected four finite duties within the Pi limit")
    return values


def windows(angle):
    # Keep the center visible and avoid padding on cardinal layouts.
    w,h = SIZE
    side = min(w,h)//2
    for i in range(CHANNELS):
        a = math.radians(angle + 90*i)
        x = round((w-side)/2 + 0.29*h*math.cos(a))
        y = round((h-side)/2 + 0.29*h*math.sin(a))
        yield min(w-side,max(x,0)), min(h-side,max(y,0)), side


@lru_cache(maxsize=1)
def network():
    from features import FEATURE_NAMES
    with np.load(Path(__file__).with_name("tiny_pwm.npz"), allow_pickle=False) as saved:
        model = dict(saved)
    if tuple(model["features"]) != FEATURE_NAMES or np.any(model["std"] <= 0):
        raise ValueError("Wrong PWM feature schema or scaler")
    return model


def infer(gray):
    from features import extract_features
    m = network()
    v = (extract_features(gray) - m["mean"]) / m["std"]
    for layer in (0,2,4):
        v = m[f"network.{layer}.weight"] @ v + m[f"network.{layer}.bias"]
        if layer != 4:
            v = np.maximum(v, 0)
    pwm, bright, invalid, confidence = (float(x) for x in 1/(1+np.exp(-np.clip(v,-60,60))))
    return 10+80*pwm, bright, invalid, confidence


def decode(jpeg):
    # Check dimensions before decoding a remote frame.
    import io
    from PIL import Image
    with Image.open(io.BytesIO(jpeg), formats=["JPEG"]) as image:
        if image.size != SIZE:
            raise ValueError("Expected a 640x480 JPEG")
    bgr = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    if bgr is None or bgr.shape != (SIZE[1], SIZE[0], 3):
        raise ValueError("Unreadable camera frame")
    return bgr


def decide(image, ai, previous, maximum, angle):
    check_vector(previous, maximum)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    duties, means, flags = [], [], []
    for old,(x,y,s) in zip(previous, windows(angle)):
        tile = gray[y:y+s,x:x+s]
        mean = float(tile.mean())
        flag = "ok"
        if ai:
            prediction, bright, invalid, confidence = infer(tile)
            target = min(maximum, prediction)
            if bright >= 0.7:
                target,flag = min(target, old-STEP), "bright"
            elif invalid >= 0.7:
                target,flag = min(10.0, old), "invalid"
            elif confidence < 0.2:
                target,flag = old, "hold"
        else:
            target = maximum * (255-mean)/255
        duties.append(round(max(0, min(maximum, old+max(-STEP,min(STEP,target-old)))), 2))
        means.append(round(mean, 1))
        flags.append(flag)
    return check_vector(duties, maximum), means, flags
