"""Conservative multi-person tracker.

Built to fail toward *fragmentation*, never toward silent identity swaps: whenever two people
overlap enough that a swap is possible, the track records a `risk` point. The identity stage
then treats each side of that point as separate evidence instead of trusting continuity.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

from .appearance import sig_distance
from .camera import warp
from .detect import Det


@dataclass
class Obs:
    f: int
    t: float
    box: tuple[float, float, float, float]
    score: float
    sig: np.ndarray
    occ: float  # fraction of this box covered by another detection in front of / beside it


@dataclass
class Track:
    tid: int
    shot: int                       # camera-shot index; tracks never cross a cut
    obs: list[Obs] = field(default_factory=list)
    risks: list[tuple[int, int, float]] = field(default_factory=list)  # (frame, other tid, colour distance)
    x: np.ndarray = None            # cx, cy, h, w, vx, vy
    miss: int = 0
    sig: np.ndarray = None
    touching: dict = field(default_factory=dict)

    @property
    def last(self) -> Obs: return self.obs[-1]


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    iw = np.clip(np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    ih = np.clip(np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    i = iw * ih
    aa, ab = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]), (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return i / (aa[:, None] + ab[None] - i + 1e-9)


def cover(boxes: np.ndarray) -> np.ndarray:
    """Max fraction of each box covered by any single other box."""
    if len(boxes) < 2:
        return np.zeros(len(boxes))
    iw = np.clip(np.minimum(boxes[:, None, 2], boxes[None, :, 2]) - np.maximum(boxes[:, None, 0], boxes[None, :, 0]), 0, None)
    ih = np.clip(np.minimum(boxes[:, None, 3], boxes[None, :, 3]) - np.maximum(boxes[:, None, 1], boxes[None, :, 1]), 0, None)
    c = iw * ih / ((boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1]))[:, None]
    np.fill_diagonal(c, 0)
    return c.max(1)


class Tracker:
    def __init__(self, fps: float, hi: float = .45, lo: float = .12, max_gap_s: float = 1.0, min_h: float = 28.):
        self.fps, self.hi, self.lo, self.min_h = fps, hi, lo, min_h
        self.max_gap = int(max_gap_s * fps)
        self.live: list[Track] = []
        self.done: list[Track] = []
        self.n = 0
        self.shot = 0

    def cut(self) -> None:
        self.done += self.live; self.live = []; self.shot += 1

    def _pbox(self, t: Track) -> tuple:
        cx, cy, h, w = t.x[:4]; return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2

    def step(self, f: int, t: float, dets: list[Det], sigs: list[np.ndarray], M: np.ndarray) -> None:
        for tr in self.live:
            x, y = warp(M, tr.x[0], tr.x[1]); s = float(np.hypot(M[0, 0], M[1, 0]))
            tr.x[:2] = x, y; tr.x[2:] *= s
            k = .92 ** tr.miss
            tr.x[0] += tr.x[4] * k; tr.x[1] += tr.x[5] * k
        D = [i for i, d in enumerate(dets) if d.score >= self.lo and d.h >= self.min_h]
        boxes = np.array([dets[i].box for i in D]) if D else np.zeros((0, 4))
        occ = cover(boxes)
        hi = [k for k, i in enumerate(D) if dets[i].score >= self.hi]
        lo = [k for k, i in enumerate(D) if dets[i].score < self.hi]
        free = list(range(len(self.live)))
        m1 = self._match(free, hi, boxes, [sigs[i] for i in D], .9)
        free = [i for i in free if i not in {a for a, _ in m1}]
        m2 = self._match([i for i in free if self.live[i].miss <= 2], lo, boxes, [sigs[i] for i in D], .6, strict=True)
        used = set()
        for a, k in m1 + m2:
            used.add(k); self._update(self.live[a], f, t, dets[D[k]], sigs[D[k]], float(occ[k]), M)
        hit = {a for a, _ in m1 + m2}
        for i, tr in enumerate(self.live):
            if i not in hit: tr.miss += 1
        for k in hi:
            if k in used: continue
            d = dets[D[k]]
            # A box nested in a matched one is usually a duplicate, not a new person.
            if used and max(iou_matrix(boxes[[k]], boxes[list(used)])[0]) > .7: continue
            self.n += 1
            tr = Track(self.n, self.shot, x=np.array([d.cx, d.cy, d.h, d.w, 0., 0.]), sig=sigs[D[k]].copy())
            tr.obs.append(Obs(f, t, d.box, d.score, sigs[D[k]], float(occ[k]))); self.live.append(tr)
        self._risks(f)
        keep = []
        for tr in self.live: (self.done if tr.miss > self.max_gap else keep).append(tr)
        self.live = keep

    def _match(self, ti, dk, boxes, sigs, gate, strict=False):
        if not ti or not dk: return []
        P = np.array([self._pbox(self.live[i]) for i in ti]); B = boxes[dk]
        I = iou_matrix(P, B); C = np.full(I.shape, 9.)
        for a, i in enumerate(ti):
            tr = self.live[i]; h = tr.x[2]; r = (.35 + .12 * min(tr.miss, 8)) * h
            for b, k in enumerate(dk):
                bx = boxes[k]; dx, dy = (bx[0] + bx[2]) / 2 - tr.x[0], (bx[1] + bx[3]) / 2 - tr.x[1]
                dist = np.hypot(dx, dy); hr = (bx[3] - bx[1]) / (h + 1e-6)
                if I[a, b] < .05 and dist > r: continue
                if not .55 < hr < 1.7: continue
                sd = sig_distance(tr.sig, sigs[k]); sd = 12. if np.isnan(sd) else sd
                if sd > 38: continue
                C[a, b] = .55 * (1 - I[a, b]) + .25 * min(1, dist / (r + 1e-6)) + .35 * min(1, sd / 30)
                if strict and I[a, b] < .35: C[a, b] = 9.
        r, c = linear_sum_assignment(C)
        return [(ti[a], dk[b]) for a, b in zip(r, c) if C[a, b] < gate]

    def _update(self, tr: Track, f, t, d: Det, sig, occ, M) -> None:
        g = .55 if d.score > .6 and occ < .3 else .3
        px, py = tr.x[0], tr.x[1]
        ix, iy = d.cx - px, d.cy - py; n = tr.miss + 1
        tr.x[0] += .75 * ix; tr.x[1] += .75 * iy
        lim = .22 * tr.x[2]
        tr.x[4] = np.clip(tr.x[4] + g * ix / n, -lim, lim); tr.x[5] = np.clip(tr.x[5] + g * iy / n, -lim, lim)
        if occ < .5: tr.x[2] += .35 * (d.h - tr.x[2]); tr.x[3] += .35 * (d.w - tr.x[3])
        tr.miss = 0
        if occ < .25:
            new = np.where(np.isnan(tr.sig), sig, tr.sig); tr.sig = np.where(np.isnan(sig), new, .93 * new + .07 * sig)
        tr.obs.append(Obs(f, t, d.box, d.score, sig, occ))

    def _risks(self, f: int) -> None:
        """Record a risk when two tracks come apart after overlapping heavily (or one vanished)."""
        L = self.live
        if len(L) < 2: return
        B = np.array([self._pbox(t) for t in L]); I = iou_matrix(B, B)
        for a in range(len(L)):
            for b in range(a + 1, len(L)):
                ta, tb = L[a], L[b]; key = tb.tid
                if I[a, b] > .42 or ((ta.miss or tb.miss) and I[a, b] > .2):
                    ta.touching[key] = f
                elif key in ta.touching and I[a, b] < .12:
                    s, e = ta.touching.pop(key), f; cd = sig_distance(ta.sig, tb.sig); mid = (s + e) // 2
                    ta.risks.append((mid, tb.tid, cd)); tb.risks.append((mid, ta.tid, cd))

    def finish(self) -> list[Track]:
        self.done += self.live; self.live = []
        return [t for t in self.done if len(t.obs) >= 3]
