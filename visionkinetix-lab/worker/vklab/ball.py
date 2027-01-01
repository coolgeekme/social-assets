"""Ball path, rim position and ball-handler over time, from noisy per-frame detections."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .camera import warp
from .perceive import Percept


@dataclass
class Rim:
    x: float; y: float; w: float; score: float; n: int; miss: int = 0


def rim_tracks(P: Percept) -> list[list[Rim]]:
    """Rims per frame, carried through short occlusions by camera motion.

    Judged after the fact: a real rim is steady, seen again and again, and above half the heads or more. Backboard corners,
    sponsor boards and raised hands trigger the detector too, and a false rim would mean a false shot.
    """
    people = people_by_frame(P); live: list[list] = []; done: list[list] = []
    for f in range(len(P.t)):                       # a track is [Rim, [(frame, x, y, w)], [share of heads below it]]
        if P.cut[f]: done += live; live = []
        for r, *_ in live: r.x, r.y = warp(P.M[f], r.x, r.y); r.miss += 1
        for x, y, w, s in sorted(P.rim[f].tolist(), key=lambda a: -a[3]):
            k = min(live, key=lambda k: math.hypot(k[0].x - x, k[0].y - y), default=None)
            if k and math.hypot(k[0].x - x, k[0].y - y) < .9 * k[0].w:
                m = k[0]
                if m.miss: m.x += .5 * (x - m.x); m.y += .5 * (y - m.y); m.w += .2 * (w - m.w); m.score += .1 * (s - m.score); m.n += 1; m.miss = 0
            elif s >= .55: live.append([Rim(x, y, w, s, 1), [], []])
        keep = []
        for k in live:
            r = k[0]; ok = r.miss < P.fps * (1.6 if r.n > 6 else .25) and -r.w < r.x < P.size[0] + r.w
            if ok: k[1].append((f, r.x, r.y, r.w, r.score, r.n, r.miss))
            if ok and not r.miss and people[f]: k[2].append(np.mean([r.y < b[1] + .25 * (b[3] - b[1]) for _, b, _ in people[f]]))
            (keep if ok else done).append(k)
        live = keep
    good = [k for k in done + live if k[0].n >= max(5, .6 * P.fps) and k[0].score > .5 and k[0].n >= .3 * len(k[1]) and (not k[2] or np.median(k[2]) >= .5)]
    out: list[list[Rim]] = [[] for _ in P.t]
    for k in sorted(good, key=lambda k: -k[0].n):   # strongest first; a second "rim" on the same backboard is dropped
        for f, x, y, w, s, n, miss in k[1]:
            if not any(math.hypot(o.x - x, o.y - y) < 2.2 * max(o.w, w) for o in out[f]): out[f].append(Rim(x, y, w, s, n, miss))
    return out


def people_by_frame(P: Percept) -> list[list[tuple[int, tuple, float]]]:
    out: list[list] = [[] for _ in P.t]
    for tr in P.tracks:
        for o in tr.obs: out[o.f].append((tr.tid, o.box, o.occ))
    return out


def clutter(P: Percept, reach_s: float = .8) -> list[np.ndarray]:
    """How motionless each candidate is, 0..1. A logo or a shirt in the stands sits on the same
    court point for seconds; a ball, even a held one, does not."""
    F = len(P.t); n = max(3, int(reach_s * P.fps)); cum = [np.eye(3)]
    for f in range(1, F): cum.append(np.vstack([P.M[f], [0, 0, 1]]) @ cum[-1])
    inv = [np.linalg.inv(m) for m in cum]; W = []
    for f in range(F): a = P.ball[f]; W.append((np.c_[a[:, :2], np.ones(len(a))] @ inv[f].T)[:, :2] if len(a) else np.zeros((0, 2)))
    out = [np.zeros(len(a)) for a in P.ball]; seg = np.cumsum(P.cut)
    for f in range(F):
        if not len(W[f]): continue
        near = [g for g in range(max(0, f - n), min(F, f + n + 1)) if g != f and seg[g] == seg[f]]
        r = np.maximum(2.5, .16 * P.ball[f][:, 2]); hit = np.zeros(len(W[f]))
        for g in near:
            if len(W[g]): hit += (np.linalg.norm(W[f][:, None] - W[g][None], axis=2) < r[:, None]).any(1)
        out[f] = np.clip((hit / max(1, len(near)) - .3) / .3, 0, 1) if len(near) >= n else out[f]
    return out


def link_ball(P: Percept, people, max_gap_s: float = 1.1) -> np.ndarray:
    """(F, 4) cx, cy, d, conf. NaN where the ball is not located; conf 0 marks interpolation.

    Dynamic programming over candidates: one globally consistent path beats per-frame maxima,
    which jump to shoes, knees and logos.
    """
    F = len(P.t); G = max(2, int(max_gap_s * P.fps)); out = np.full((F, 4), np.nan)
    H = np.array([np.median([b[3] - b[1] for _, b, _ in p]) if p else np.nan for p in people])
    med = np.nanmedian(H) if np.isfinite(H).any() else 120.
    C = []; still = clutter(P)
    for f in range(F):
        rows = []
        for (x, y, d, s), q in zip(P.ball[f].tolist(), still[f]):
            near = min(people[f], key=lambda p: abs((p[1][0] + p[1][2]) / 2 - x) + .5 * abs((p[1][1] + p[1][3]) / 2 - y), default=None)
            h = near[1][3] - near[1][1] if near else med; r = d / (.13 * h + 1e-6)
            pen = .35 * max(0., abs(math.log(max(r, .05))) - .55)
            rows.append((x, y, d, s, s - .22 - pen - 1.2 * q, h))
        rows.sort(key=lambda a: -a[4]); C.append(rows[:5])
    best: list[list[tuple[float, int, int]]] = []
    for f in range(F):
        cur = []
        for x, y, d, s, g, near_h in C[f]:
            b = (g, -1, -1); M = np.eye(3)
            for k in range(1, G + 1):
                e = f - k
                if e < 0 or P.cut[e + 1]: break
                M = M @ np.vstack([P.M[e + 1], [0, 0, 1]])
                far = H[e] if np.isfinite(H[e]) else med
                for j, c in enumerate(C[e]):
                    h = max(far, .5 * (near_h + c[5])); lim = 7.5 * h / P.fps * k + .08 * h      # near the camera everything moves faster
                    px, py = warp(M, c[0], c[1]); dist = math.hypot(x - px, y - py)
                    if dist > lim: continue
                    v = best[e][j][0] + g - .9 * (dist / lim) ** 2 - .05 * (k - 1)
                    if v > b[0]: b = (v, e, j)
            cur.append(b)
        best.append(cur)
    # Backtrack greedily from the best-scoring ends, over disjoint time spans.
    ends = sorted(((best[f][j][0], f, j) for f in range(F) for j in range(len(C[f]))), reverse=True)
    used = np.zeros(F, bool)
    for v, f, j in ends:
        if v < .5: break
        if used[f]: continue
        path = []
        while f >= 0 and not used[f]: path.append((f, j)); _, f2, j = best[f][j]; f = f2
        if len(path) < 3: continue
        used[path[-1][0]:path[0][0] + 1] = True
        for a, k in path: out[a] = C[a][k][:4]
        for (b, _), (a, _) in zip(path, path[1:]):
            if b - a < 2: continue
            M = [np.eye(3)]                          # a -> q camera motion, so the gap is filled in court coordinates
            for q in range(a + 1, b + 1): M.append(np.vstack([P.M[q], [0, 0, 1]]) @ M[-1])
            h = H[a] if np.isfinite(H[a]) else med; ex, ey = warp(np.linalg.inv(M[-1]), *out[b, :2]); T = (b - a) / P.fps
            # A ball that crosses more than a body height unseen was in the air: gravity bends its path.
            fall = .5 * 5.2 * h if math.hypot(ex - out[a, 0], ey - out[a, 1]) > h and T > .15 else 0.
            for q in range(a + 1, b):
                u = (q - a) / (b - a); x, y = out[a, 0] * (1 - u) + ex * u, out[a, 1] * (1 - u) + ey * u - fall * T * T * u * (1 - u)
                out[q] = [*warp(M[q - a], x, y), out[a, 2] * (1 - u) + out[b, 2] * u, 0.]
    return out


def bounces(P: Percept, ball: np.ndarray, H: np.ndarray, med: float) -> dict[int, float]:
    """frame -> floor height (image y) where the ball hit the floor. The one moment a ball's depth is known exactly."""
    F = len(P.t); k = max(2, round(.14 * P.fps)); out = {}
    for f in range(k, F - k):
        w = ball[f - k:f + k + 1]
        if np.isnan(w[:, 1]).any() or any(P.cut[f - k + 1:f + k + 1]) or not ball[f, 3] > 0: continue
        h = H[f] if np.isfinite(H[f]) else med; y = ball[f, 1]
        if y >= w[:, 1].max() - 1e-6 and y - w[:k, 1].min() > .09 * h and y - w[k + 1:, 1].min() > .09 * h: out[f] = y + ball[f, 2] / 2
    return out


def reach(ball, box) -> float:
    """0 when the ball is in this person's hands, about 1.3 at the edge of their reach, and quickly more beyond it."""
    x1, y1, x2, y2 = box; h = y2 - y1; cx = (x1 + x2) / 2; core = max(.16 * h, .36 * (x2 - x1))
    dx = max(0., abs(ball[0] - cx) - core) / h; up = max(0., y1 - ball[1]) / h; dn = max(0., ball[1] - y2) / h
    size = .5 * max(0., abs(math.log(max(ball[2], 1) / (.125 * h))) - .45)       # ball far too big or small for this person's distance
    return dx / .16 + (up / .22) ** 2 + dn / .08 + .25 * abs(ball[0] - cx) / h + size


LEAVE, TAKE, SWAP, IDLE, FLOOR = 5., 5., 14., 1.3, .8       # fitted on the tuning games


def _holding(P: Percept, people, ball: np.ndarray, idle: float, floor: float) -> list[tuple[dict[int, float], float]]:
    """Per frame: what it costs to say each person has the ball (-1: nobody), and the cost for anyone not listed."""
    H = np.array([np.median([b[3] - b[1] for _, b, _ in p]) if p else np.nan for p in people]); med = np.nanmedian(H) if np.isfinite(H).any() else 120.
    hit = bounces(P, ball, H, med); near: dict[int, float] = {}; out = []
    for f, y in hit.items():
        for g in range(f - 4, f + 5): near.setdefault(g, y) if g != f else near.__setitem__(g, y)
    for f in range(len(P.t)):
        b = ball[f]; em: dict[int, float] = {}; seen = not np.isnan(b[0])
        if seen:
            for tid, box, _ in people[f]:
                c = reach(b, box)
                if f in near: c += floor * min(1.2, max(0., abs(near[f] - box[3]) / (box[3] - box[1]) - .05) / .12 * .6)
                if c < 1.9: em[tid] = c
        em[-1] = .45 if not seen else idle if em and min(em.values()) < 1.1 else .6; out.append((em, 2.2 if seen and b[3] > 0 else .8))
    return out


def handlers(P: Percept, people, ball: np.ndarray, leave: float = LEAVE, take: float = TAKE, swap: float = SWAP, idle: float = IDLE, floor: float = FLOOR) -> np.ndarray:
    """(F,) track id controlling the ball, or -1. Viterbi over who could be holding it.

    A defender in front of the ball handler is as close to the ball on screen as the handler is.
    Two things separate them: the ball has to travel to change hands, so a direct swap is expensive,
    and a bounce lands beside the handler's feet, not the defender's.
    """
    F = len(P.t); own = np.full(F, -1); prev: dict[int, float] = {-1: 0.}; back: list[dict[int, int]] = []; E = _holding(P, people, ball, idle, floor)
    for f in range(F):
        if P.cut[f]: prev = {-1: min(prev.values())}
        em, out = E[f]
        ids = set(em) | set(prev); pb = min((i for i in prev if i != -1), key=prev.get, default=None); pn = prev.get(-1, 1e9); cur, bk = {}, {}
        for i in ids:
            opt = [(prev.get(i, 1e9), i)]
            if i == -1: opt += [(prev[pb] + leave, pb)] if pb is not None else []
            else: opt += [(pn + take, -1)] + ([(prev[pb] + swap, pb)] if pb is not None else [])
            v, j = min(opt); cur[i], bk[i] = v + em.get(i, out), j
        m = min(cur.values()); prev = {i: v - m for i, v in cur.items() if v - m < 14}; back.append(bk)
        if -1 not in prev: prev[-1] = 14.
    i = min(prev, key=prev.get)
    for f in range(F - 1, -1, -1):
        own[f] = i; i = back[f].get(i, -1)
        if P.cut[f] and f: i = i if i in back[f - 1] else -1
    return own


def margins(P: Percept, people, ball: np.ndarray, own: np.ndarray) -> np.ndarray:
    """(F,) how much worse the whole possession story gets if someone else, or nobody, had the ball in this frame.

    Near zero means it was a coin flip. Only calls with a wide margin are allowed to count toward a skill.
    """
    F = len(P.t); E = _holding(P, people, ball, IDLE, FLOOR); out = np.zeros(F)
    def sweep(order, restart):
        prev: dict[int, float] = {-1: 0.}; got: list = [None] * F
        for f in order:
            if restart(f): prev = {-1: min(prev.values())}
            em, other = E[f]; pb = min((v for i, v in prev.items() if i != -1), default=1e9); pn = prev.get(-1, 1e9)
            into = {i: min(prev.get(i, 1e9), pb + LEAVE if i == -1 else min(pn + TAKE, pb + SWAP)) for i in set(em) | set(prev)}
            cur = {i: v + em.get(i, other) for i, v in into.items()}; m = min(cur.values()); got[f] = (into, cur, m); prev = {i: v - m for i, v in cur.items() if v - m < 30}
        return got
    fw = sweep(range(F), lambda f: P.cut[f]); bw = sweep(range(F - 1, -1, -1), lambda f: f + 1 < F and P.cut[f + 1])
    for f in range(F):
        A, C = fw[f][1], bw[f][0]; fa, fc = max(A.values()) + 30, max(C.values()) + 30; D = {i: A.get(i, fa) + C.get(i, fc) for i in set(A) | set(C)}; o = int(own[f])
        out[f] = min((v for i, v in D.items() if i != o), default=fa + fc) - D.get(o, fa + fc)
    return np.clip(out, -30, 30)
