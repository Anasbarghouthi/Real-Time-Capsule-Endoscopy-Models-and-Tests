"""Export the existing PWM network for CPU-only NumPy inference on either host."""
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
TRAINED = PROJECT / "illumination_control_system/PWM_AI_Model/trained_model"
ART = TRAINED / "artifacts/tiny_mlp_v1"
OUT = HERE / "shared"


def export():
    model = ART / "tiny_pwm_model_scripted.pt"
    state = torch.jit.load(str(model), map_location="cpu").state_dict()
    scaler = json.loads((ART / "feature_scaler.json").read_text(encoding="utf-8"))
    arrays = {name: t.detach().numpy() for name,t in state.items()}
    for key in ("mean", "std"):
        arrays[key] = np.asarray(scaler[key], dtype=np.float32)
    arrays["source_sha256"] = hashlib.sha256(model.read_bytes()).hexdigest()
    arrays["features"] = np.asarray(scaler["feature_names"])
    np.savez(OUT / "tiny_pwm.npz", **arrays)
    shutil.copyfile(TRAINED / "pwm_ai/features.py", OUT / "features.py")
    print(arrays.keys(), arrays["source_sha256"])


if __name__ == "__main__":
    export()
