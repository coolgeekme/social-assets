"""Stage 1: decode once, and for every sampled frame store people, ball, rim and camera motion.

Output is chunked and checkpointed, so a 30-minute half that dies at minute 22 resumes there.
"""
from __future__ import annotations

import os
import pickle
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from .appearance import named_fraction, region, signature
from .camera import CameraMotion
from .detect import BALL, PERSON, RIM, YoloxDetector
from .jersey import sharpness
from .track import Tracker
from .video import Probe, frames, work_size


@dataclass
class Percept:
    fps: float
    size: tuple[int, int]
    t: list[float] = field(default_factory=list)
    M: list[np.ndarray] = field(default_factory=list)        # prev -> current affine
    cut: list[bool] = field(default_factory=list)
    ball: list[np.ndarray] = field(default_factory=list)     # (n, 4): cx, cy, diameter, score
    rim: list[np.ndarray] = field(default_factory=list)      # (n, 4): cx, cy, width, score
    tracks: list = field(default_factory=list)


@dataclass
class CropRef:
    tid: int
    f: int
    t: float
    path: str
    h: float
    q: float       # quality: size * sharpness, penalised for overlap
    occ: float
    shoe: float    # fraction of shoe region in the declared colour


def detections(stream, det: YoloxDetector, tiles, pool: ThreadPoolExecutor, ahead: int):
    """Detect several frames at once, one core each, and hand them back in order. One frame across all cores is half as fast."""
    q: deque = deque()
    for t, img in stream:
        q.append((t, img, pool.submit(det, img, tiles=tiles, full=tiles in (None, (1, 1)))))
        if len(q) >= ahead: t0, im, r = q.popleft(); yield t0, im, r.result()
    while q: t0, im, r = q.popleft(); yield t0, im, r.result()


def perceive(path: str, pr: Probe, det: YoloxDetector, work: Path, fps: float = 15., tiles=(2, 1), chunk_s: float = 60.,
             crop_hz: float = 2.5, shoe_color: str | None = None, progress: Callable[[float], None] = lambda p: None,
             should_stop: Callable[[], bool] = lambda: False, threads: int | None = None) -> tuple[Percept, list[CropRef]]:
    work.mkdir(parents=True, exist_ok=True); cdir = work / "crops"; cdir.mkdir(exist_ok=True)
    ck = work / "perceive.pkl"; size = work_size(pr)
    if ck.exists():
        st = pickle.loads(ck.read_bytes())
        if st["fps"] != fps: st = None
    else: st = None
    if st is None:
        st = dict(fps=fps, next=0., P=Percept(fps, size), crops=[], trk=Tracker(fps))
    P: Percept = st["P"]; trk: Tracker = st["trk"]; crops: list[CropRef] = st["crops"]
    every = max(1, round(fps / crop_hz)); cam = CameraMotion(size[0])
    n = threads or int(os.environ.get("VK_THREADS", os.cpu_count() or 4)); pool = ThreadPoolExecutor(n)
    while st["next"] < pr.duration - 1e-3:
        a = st["next"]; span = min(chunk_s, pr.duration - a)
        for t, img, dets in detections(frames(path, fps, size, a, span), det, tiles, pool, 2 * n):
            f = len(P.t)
            if f % 16 == 0:
                if should_stop(): pool.shutdown(wait=True, cancel_futures=True); raise InterruptedError
                progress(min(1., t / pr.duration))
            people = [d for d in dets if d.cls == PERSON and d.score >= .12]
            tall = [d.h for d in people if d.score > .5]
            if len(tall) >= 6:      # people in the stands are far smaller than the nearer players; tracking them only costs time
                ref = .42 * np.percentile(tall, 85); people = [d for d in people if d.h >= ref]
            M, cut, _ = cam(img, [d.box for d in people if d.score > .35])
            if cut: trk.cut()
            trk.step(f, t, people, [signature(img, d.box) for d in people], M)
            arr = lambda c, k: np.array([[d.cx, d.cy, d.w, d.score] for d in dets if d.cls == c], np.float32).reshape(-1, k)
            P.t.append(t); P.M.append(M); P.cut.append(bool(cut)); P.ball.append(arr(BALL, 4)); P.rim.append(arr(RIM, 4))
            if f % every == 0:
                for tr in trk.live:
                    o = tr.obs[-1]
                    if o.f != f or o.box[3] - o.box[1] < 56: continue
                    x1, y1, x2, y2 = o.box; m = .06 * (y2 - y1)
                    c = img[int(max(0, y1 - m)):int(y2 + m), int(max(0, x1 - m)):int(x2 + m)]
                    fn = cdir / f"{tr.tid}_{f}.jpg"; cv2.imwrite(str(fn), c, [cv2.IMWRITE_JPEG_QUALITY, 93])
                    sh = named_fraction(region(img, o.box, .9, 1.0, .05, .95), shoe_color) if shoe_color and o.occ < .25 else float("nan")
                    crops.append(CropRef(tr.tid, f, t, str(fn), y2 - y1, (y2 - y1) * min(1., sharpness(c) / 400 + .3) * (1 - min(.9, 1.6 * o.occ)), o.occ, sh))
        st["next"] = a + chunk_s
        ck.with_suffix(".tmp").write_bytes(pickle.dumps(st)); ck.with_suffix(".tmp").replace(ck)
        progress(min(1., st["next"] / pr.duration))
    pool.shutdown(); P.tracks = trk.finish()
    return P, crops
