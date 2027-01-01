"""Stage 2: gather jersey reads and equipment cues per segment, then resolve identity."""
from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

import cv2
import numpy as np

from .identity import Profile, Segment, assign_teams, resolve, split
from .jersey import JerseyReader
from .perceive import CropRef, Percept


def _read(s: Segment, C: list[CropRef], reader, budget: int) -> None:
    """Spread the budget over time: sharp crops first, never two from the same moment, stop once four agree."""
    used: list[float] = []; agree: dict[str, int] = {}
    for c in sorted([c for c in C if c.h >= 62 and c.occ < .55], key=lambda c: -c.q):
        if len(used) >= budget: break
        if any(abs(c.t - u) < .35 for u in used): continue
        used.append(c.t); im = cv2.imread(c.path)
        r = reader.read(im) if im is not None else None
        if r:
            s.reads.append((c.t, *r)); agree[r[0]] = agree.get(r[0], 0) + 1
            if agree[r[0]] >= 4 and len(agree) == 1: break


def gather(P: Percept, crops: list[CropRef], prof: Profile, reader: Callable[[], JerseyReader] = lambda: JerseyReader(threads=1), per_seg: int = 14,
           progress: Callable[[float], None] = lambda p: None, should_stop: Callable[[], bool] = lambda: False, threads: int | None = None) -> list[Segment]:
    segs = split(P.tracks); by: dict[int, list[CropRef]] = {}; loc = threading.local()
    for c in crops: by.setdefault(c.tid, []).append(c)
    assign_teams(segs, prof)

    def one(s: Segment) -> None:
        if should_stop(): return
        if not hasattr(loc, "r"): loc.r = reader()          # one reader per thread
        C = [c for c in by.get(s.track.tid, []) if s.obs[0].f <= c.f <= s.obs[-1].f]; sh = [c.shoe for c in C if not np.isnan(c.shoe)]
        if len(sh) >= 3: s.shoe = float(np.median(sh))
        _read(s, C, loc.r, per_seg if s.team != 1 else 3)     # opponents only matter for excluding them

    todo = [s for s in segs if len(s.obs) >= 4]
    with ThreadPoolExecutor(threads or int(os.environ.get("VK_THREADS", os.cpu_count() or 4))) as pool:
        for n, r in enumerate(as_completed([pool.submit(one, s) for s in todo])):
            r.result()
            if n % 10 == 0: progress(n / max(1, len(todo)))
    if should_stop(): raise InterruptedError
    for s in segs: s.why.pop("_teamd", None)
    return resolve(segs, prof, P.fps)


def candidates(segs: list[Segment], crops: list[CropRef], k: int = 9) -> list[dict]:
    """Best crops for a one-time human confirmation, most likely first, one per distinct look. Other uniforms only if little else is left."""
    by: dict[int, list[CropRef]] = {}
    for c in crops: by.setdefault(c.tid, []).append(c)
    rows = []
    for s in sorted(segs, key=lambda s: (s.team == 1, -(s.p > .05), -s.p, -len(s.obs))):
        if len(s.obs) < 20 or (s.team == 1 and len(rows) >= 3): continue
        C = [c for c in by.get(s.track.tid, []) if s.obs[0].f <= c.f <= s.obs[-1].f and c.occ < .3]
        if not C: continue
        b = max(C, key=lambda c: c.q); nums = {}
        for _, n, cf in s.reads: nums[n] = nums.get(n, 0) + cf
        rows.append(dict(sid=s.sid, t=round(b.t, 2), path=b.path, p=round(s.p, 3), number=max(nums, key=nums.get) if nums else None, seconds=round(s.t1 - s.t0, 1), team=s.team))
        if len(rows) >= k: break
    return rows
