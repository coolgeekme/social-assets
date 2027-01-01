"""Domain-randomised stills for training the ball/rim head. Seeds never overlap benchmark games."""
import argparse, json, multiprocessing as mp, os, sys
from pathlib import Path
os.environ["NUMBA_NUM_THREADS"] = "1"
sys.path.insert(0, str(Path(__file__).parent))
import cv2
import numpy as np


def work(j):
    a, seed, n, out = j
    from render import Renderer
    rng = np.random.default_rng(seed); a = dict(a, seed=seed, preset=["follow", "wide", "cuts"][seed % 3], possessions=6)
    r = Renderer(a); rows = []
    shots = [s for s in r.s.ball if s[2] in ("shot", "pass", "loose")]
    for k in range(n):
        t = rng.uniform(.5, r.dur - 1) if rng.random() < .45 else (lambda s: rng.uniform(s[0], s[1]))(shots[rng.integers(len(shots))])
        img, g = r.frame(int(t * 30), 30); x = img.astype(np.float32)
        x = x * rng.uniform(.75, 1.2) * np.array([rng.uniform(.88, 1.12) for _ in range(3)]); x = 255 * (x.clip(0, 255) / 255) ** rng.uniform(.75, 1.35)
        if rng.random() < .4: x = cv2.GaussianBlur(x, (0, 0), rng.uniform(.5, 1.3))
        fn = f"{seed}_{k}.jpg"; cv2.imwrite(f"{out}/{fn}", x.clip(0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(55, 92))])
        b = g["ball"]; rows.append(dict(file=fn, ball=[*b["xyr"], b["vis"]] if b else None, rims=[h["box"] for h in g["hoops"]]))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); A = ap.add_argument
    A("--out", required=True); A("--mh"); A("--mocap"); A("--seeds", type=int, default=12); A("--n", type=int, default=32)
    o = ap.parse_args(); Path(o.out).mkdir(parents=True, exist_ok=True)
    a = dict(w=1280, h=720, fps=30, mh=o.mh, mocap=o.mocap, out="")
    with mp.get_context("spawn").Pool(os.cpu_count()) as p: R = p.map(work, [(a, 101 + s, o.n, o.out) for s in range(o.seeds)], chunksize=1)
    json.dump([x for r in R for x in r], open(f"{o.out}/labels.json", "w")); print(sum(map(len, R)))
