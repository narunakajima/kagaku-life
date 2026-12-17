"""写真から奥行き図（近い=白）を作る。Depth Anything V2 Small（Apache-2.0。Base/Large は非商用ライセンスなので使わない）。
使い方: ~/.venvs/kl-depth/bin/python -I tools/depth/depth_map.py <写真> <出力png>
"""
import sys
import numpy as np
import torch
from PIL import Image
from transformers import pipeline

MODEL = "depth-anything/Depth-Anything-V2-Small-hf"

def main(src, dst):
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    pipe = pipeline("depth-estimation", model=MODEL, device=dev)
    img = Image.open(src).convert("RGB")
    d = np.array(pipe(img)["predicted_depth"].squeeze().cpu(), dtype=np.float32)
    d = (d - d.min()) / max(1e-6, d.max() - d.min())
    out = Image.fromarray((d * 65535).astype(np.uint16)).resize(img.size, Image.BICUBIC)
    out.save(dst)
    print(dst, img.size)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
