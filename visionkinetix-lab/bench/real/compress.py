"""What shrinking does to REAL gym pictures. Same photos and labels as photos.py, each turned into 3 seconds of moving, grainy video and squeezed.

The last frame lines up with the original photo, so the same hand-made labels score it. One thing this can't show: players moving on their own, which takes more bits.
usage: python bench/real/compress.py [--kbps 1500 750]
"""
import argparse
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import photos                                     # noqa: E402

FPS, N = 15, 45


GRAIN = np.random.default_rng(0).normal(0, 4, (8, 1200, 1200, 3)).astype(np.int16)


def squeeze(im: np.ndarray, kbps: int) -> np.ndarray:
    """One photo, panned and zoomed like a handheld camera, through a fast H.264 encode; the last frame is the photo itself."""
    h, w = im.shape[0] // 2 * 2, im.shape[1] // 2 * 2; im = im[:h, :w]; kb = max(1, int(kbps * w * h / (1280 * 720)))
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "superfast", "-bf", "0", "-g", str(2 * FPS), "-b:v", f"{kb}k", "-maxrate", f"{kb * 3 // 2}k", "-bufsize", f"{kb * 2}k", "-threads", "1", "-pix_fmt", "yuv420p", "-f", "matroska", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    d = subprocess.Popen(["ffmpeg", "-v", "error", "-i", "-", "-threads", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdin=p.stdout, stdout=subprocess.PIPE); p.stdout.close()
    def feed():
        for i in range(N):
            u = (N - 1 - i) / FPS; M = np.array([[1 + .01 * u, 0, -14 * u], [0, 1 + .01 * u, -6 * u]], np.float32); f = cv2.warpAffine(im, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            p.stdin.write(cv2.add(f.astype(np.int16), GRAIN[i % 8, :h, :w]).clip(0, 255).astype(np.uint8).tobytes())
        p.stdin.close()
    t = threading.Thread(target=feed); t.start(); b = d.stdout.read(); t.join(); p.wait(); d.wait(); z = w * h * 3
    return np.frombuffer(b[(len(b) // z - 1) * z:len(b) // z * z], np.uint8).reshape(h, w, 3)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--kbps", type=int, nargs="*", default=[12000, 1500, 750]); o = ap.parse_args(); src = photos.photos(); res = HERE.parent / "results"; keep = (res / "photos.json").read_text(); out = {}; real = photos.photos
    for k in o.kbps:
        d = photos.IMG.parent / f"squeezed_{k}"; d.mkdir(exist_ok=True); m = {}
        def one(n):
            if not m[n].exists(): cv2.imwrite(str(m[n]), squeeze(cv2.imread(str(src[n])), k))
        m.update({n: d / f"{n}.png" for n in src})
        with ThreadPoolExecutor(os.cpu_count()) as ex: list(ex.map(one, src))
        photos.photos = lambda m=m: m
        with open(os.devnull, "w") as nul: old, sys.stdout = sys.stdout, nul; photos.main(); sys.stdout = old
        out[f"{k} kbit/s"] = json.loads((res / "photos.json").read_text()); print(k, json.dumps(out[f"{k} kbit/s"]), flush=True)
    photos.photos = real; (res / "photos.json").write_text(keep); (res / "compress.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__": main()
