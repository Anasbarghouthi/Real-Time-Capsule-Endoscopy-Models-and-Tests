"""Check NumPy export against the project TorchScript using real local PWM images."""
from pathlib import Path
import hashlib
import sys
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"shared"),str(ROOT.parents[1])]
from project_data_paths import image_path
from control import decode, infer, network, windows
from features import extract_features
import cv2

original = ROOT.parents[1]/"illumination_control_system/PWM_AI_Model/trained_model/artifacts/tiny_mlp_v1/tiny_pwm_model_scripted.pt"
params=network()
assert str(params["source_sha256"]) == hashlib.sha256(original.read_bytes()).hexdigest()
model=torch.jit.load(str(original),map_location="cpu").eval()
inputs=sorted(image_path("PWM_AI_Model/trained_model/manual_test/images").glob("*.jpg"))
assert inputs
errors=[]
with torch.no_grad():
    for path in inputs:
        gray=cv2.resize(cv2.imread(str(path),cv2.IMREAD_GRAYSCALE),(640,480))
        for x,y,s in windows(-135):
            patch=gray[y:y+s,x:x+s]
            f=(extract_features(patch)-params["mean"])/params["std"]
            truth=torch.sigmoid(model(torch.from_numpy(f[None])))[0].numpy()
            truth[0]=10+80*truth[0]
            errors.append(abs(np.array(infer(patch))-truth))
assert np.max(errors)<.001
print(len(inputs),"images,",len(errors),"regions. Maximum duty discrepancy",np.max(errors,axis=0)[0])
