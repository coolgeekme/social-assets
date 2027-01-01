"""Detector, ball, rim and jersey reading on real basketball photos (Open Images V7, CC BY 2.0, credited in ATTRIBUTION.csv).

Labels for jerseys and rims were made by hand for this project. `test` photos were never used for training.
usage: python bench/real/photos.py
"""
import concurrent.futures as cf
import csv
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "worker"))
from vklab import models                          # noqa: E402
from vklab.detect import BALL, PERSON, RIM        # noqa: E402
from vklab.jersey import JerseyReader             # noqa: E402
from vklab.track import iou_matrix                # noqa: E402

IMG = Path(os.environ.get("VK_BENCH_CACHE", Path.home() / ".cache/vklab-bench")) / "photos"


def photos() -> dict[str, Path]:
    IMG.mkdir(parents=True, exist_ok=True); rows = list(csv.DictReader(open(HERE / "ATTRIBUTION.csv")))
    def one(r):
        p = IMG / f"{r['image_id']}.jpg"
        if not p.exists(): urllib.request.urlretrieve(f"https://open-images-dataset.s3.amazonaws.com/{r['open_images_split']}/{r['image_id']}.jpg", p)
        return r["image_id"], p
    with cf.ThreadPoolExecutor(12) as ex: return dict(ex.map(one, rows))


def main():
    I = photos(); det = models.detector(1); R = {}; rims = {r["image_id"]: r for r in json.load(open(HERE / "rim_labels.json"))}; boxes = json.load(open(HERE / "boxes.json"))
    def run(k): im = cv2.imread(str(I[k])); return k, im.shape[:2], det(im, tiles=(2, 1))
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex: D = {k: (s, d) for k, s, d in ex.map(run, boxes)}
    n = hit = bn = bh = bf = 0; imgs = [k for k in boxes if rims.get(k, {}).get("split") == "test"]
    for k, L in boxes.items():
        (h, w), ds = D[k]; P = np.array([d.box for d in ds if d.cls == PERSON and d.score >= .12], float).reshape(-1, 4); g = np.array(L["person"], float).reshape(-1, 4) * [w, h, w, h]; n += len(g)
        if len(g) and len(P): hit += int((iou_matrix(g, P).max(1) >= .5).sum())
    for k in imgs:
        (h, w), ds = D[k]; B = [d for d in ds if d.cls == BALL and d.score >= .5]; used = set()
        for x0, y0, x1, y1 in np.array(boxes[k]["ball"], float).reshape(-1, 4) * [w, h, w, h]:
            bn += 1; j = next((i for i, d in enumerate(B) if i not in used and np.hypot(d.cx - (x0 + x1) / 2, d.cy - (y0 + y1) / 2) < .6 * max(x1 - x0, 12)), None)
            if j is not None: used.add(j); bh += 1
        bf += len(B) - len(used)
    rn = rh = rf = 0
    for k in imgs:
        if k not in D: continue
        q = [d for d in D[k][1] if d.cls == RIM and d.score >= .5]; used = set()
        for x, y, wd in rims[k]["rims"]:
            rn += 1; j = next((i for i, d in enumerate(q) if i not in used and np.hypot(d.cx - x, d.cy - y) < .6 * wd), None)
            if j is not None: used.add(j); rh += 1
        rf += len(q) - len(used)
    R["detector"] = dict(photos=len(boxes), people=n, people_found=hit, held_out_photos=len(imgs), balls=bn, balls_found=bh, false_balls=bf, rims=rn, rims_found=rh, false_rims=rf)
    rd = JerseyReader(threads=os.cpu_count())
    for name, px in (("full_size", None), ("game_film_110px", 110)):
        ok = bad = miss = fp = blank = 0
        for c in json.load(open(HERE / "jersey_labels.json")):
            x1, y1, x2, y2 = c["box"]; q = cv2.imread(str(I[c["image_id"]]))[y1:y2, x1:x2]
            if px and q.shape[0] > px: s = px / q.shape[0]; q = cv2.resize(q, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            r = rd.read(q); got = r and r[0]
            if c["number"] is None: blank += 1; fp += bool(got)
            elif got is None: miss += 1
            elif got == c["number"]: ok += 1
            else: bad += 1
        R[f"jersey_{name}"] = dict(readable=ok + bad + miss, right=ok, wrong=bad, not_read=miss, no_number_visible=blank, invented=fp)
    print(json.dumps(R, indent=1)); d = HERE.parent / "results"; d.mkdir(exist_ok=True); (d / "photos.json").write_text(json.dumps(R, indent=1) + "\n")


if __name__ == "__main__": main()
