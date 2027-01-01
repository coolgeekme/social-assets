"""Who is who. Turns tracklets + evidence into per-moment belief that a tracklet is the athlete.

Rules this module guarantees (see tests/test_identity.py):
  1. Uniform colour, shoes or sleeves alone can never confirm the athlete; a jersey number read,
     or an explicit human confirmation, must anchor every confirmed chain.
  2. After any overlap where a swap was possible, belief decays and must be re-earned.
  3. Two simultaneous tracklets are never both the athlete; if it's close, neither is confirmed.
  4. Camera cuts reset continuity completely.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .appearance import NAMED, sig_distance
from .track import Track

CONFIRMED, PROBABLE, UNKNOWN, REJECTED = "confirmed", "probable", "unknown", "rejected"
PRIOR = math.log(.1 / .9)
P_CONF, P_PROB = .95, .70


@dataclass
class Profile:
    number: str | None = None
    team_color: str | None = None
    opponent_color: str | None = None
    shoe_color: str | None = None
    sleeve: str | None = None          # "left" | "right" | "both"
    sleeve_color: str | None = None


@dataclass
class Segment:
    """A stretch of one track between possible-swap points."""
    sid: int
    track: Track
    i0: int
    i1: int                            # obs slice [i0, i1)
    reads: list[tuple[float, str, float]] = field(default_factory=list)   # (t, number, conf)
    shoe: float = float("nan")
    sleeve: float = float("nan")       # P(declared sleeve present), nan = not measured
    human: int = 0                     # +1 confirmed by a person, -1 rejected by a person
    llr: float = 0.
    why: dict = field(default_factory=dict)
    p: float = 0.
    status: str = UNKNOWN
    team: int = -1

    @property
    def obs(self): return self.track.obs[self.i0:self.i1]
    @property
    def t0(self): return self.track.obs[self.i0].t
    @property
    def t1(self): return self.track.obs[self.i1 - 1].t

    def sig(self) -> np.ndarray:
        s = np.array([o.sig for o in self.obs if o.occ < .3] or [o.sig for o in self.obs])
        with np.errstate(all="ignore"):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore"); return np.nanmedian(s, 0)


def split(tracks: list[Track]) -> list[Segment]:
    out: list[Segment] = []
    for tr in tracks:
        fs = [o.f for o in tr.obs]
        cuts = sorted({int(np.searchsorted(fs, f)) for f, _, _ in tr.risks})
        b = [0] + [c for c in cuts if 0 < c < len(fs)] + [len(fs)]
        for a, z in zip(b, b[1:]):
            if z > a: out.append(Segment(len(out), tr, a, z))
    return out


NEITHER = 20.                           # farther than this from both teams' colors: a referee or a coach. 99 in 100 players stay under 19
BACKDROP = np.array([56., 9., 25.])     # wood floor and skin: what gets into a chest crop when a player crouches or turns
_W = np.array([.5, 1., 1.])             # lightness counts half, because shadows change it


def _mix(X: np.ndarray, U: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How far each color sample is from "some of uniform U, some backdrop", and how much of it is backdrop."""
    d = (BACKDROP - U) * _W; x = (X - U) * _W; m = np.clip(x @ d / (d @ d + 1e-6), 0, .9)
    return np.linalg.norm(x - m[:, None] * d, axis=1), m


def assign_teams(segs: list[Segment], prof: Profile) -> dict:
    """Team 0 = the athlete's uniform, 1 = the opponent's, -1 = can't tell or neither (referees).

    Averaging a chest crop turns dark blue and black into the same brown once floor and skin get in. So every sample is judged as
    a mix of uniform and backdrop, mostly-backdrop samples hardly count, and the evidence is added up over the whole segment."""
    if prof.team_color not in NAMED: return {}
    X = []
    for s in segs:
        clean = [o.sig[:3] for o in s.obs if o.occ < .3]; v = np.array(clean if len(clean) >= 3 else [o.sig[:3] for o in s.obs], float).reshape(-1, 3)
        X.append(v[~np.isnan(v).any(1)])
    n = np.array([len(x) for x in X]); A = np.concatenate(X) if X else np.zeros((0, 3)); of = np.repeat(np.arange(len(segs)), n)
    if (n > 0).sum() < 4 or len(A) < 40: return {}
    U = [np.array(NAMED[prof.team_color], float), np.array(NAMED[prof.opponent_color], float) if prof.opponent_color in NAMED and prof.opponent_color != prof.team_color else _other_uniform(A, np.array(NAMED[prof.team_color], float))]
    for turn in range(6):
        (r0, m0), (r1, m1) = _mix(A, U[0]), _mix(A, U[1]); own = np.where(r0 < r1, m0, m1)
        ev = np.bincount(of, np.clip((r1 ** 2 - r0 ** 2) / 162, -2, 2) * (1 - own), len(segs)) / np.sqrt(np.maximum(n, 1))
        if turn == 5: break
        for k, (r, m) in enumerate(((r0, m0), (r1, m1))):        # learn the real shade from the cleanest samples
            pick = (ev[of] > 0 if k == 0 else ev[of] < 0) & (m < .25) & (r < 30)
            if pick.sum() > 50: U[k] = np.median(A[pick], 0)
    if np.linalg.norm((U[0] - U[1]) * _W) < 6: return dict(centers=np.array(U))        # matching uniforms: color can't help
    for i, s in enumerate(segs):
        if not n[i]: continue
        neither = float(np.median(np.minimum(r0, r1)[of == i])) > NEITHER
        s.team = -1 if neither or abs(ev[i]) < 1 else int(ev[i] < 0); s.why["_teamd"] = -3. if neither else float(ev[i])
    return dict(centers=np.array(U), mine=0)


def _other_uniform(A: np.ndarray, mine: np.ndarray) -> np.ndarray:
    """The opponent's color when nobody told us: the biggest group that fits neither the athlete's uniform nor the backdrop."""
    from scipy.cluster.vq import kmeans2
    c, l = kmeans2(A * _W, 4, minit="++", seed=0); c = c / _W; size = np.bincount(l, minlength=4) / len(A); r, _ = _mix(c, A[np.linalg.norm((A - mine) * _W, axis=1).argsort()[:max(20, len(A) // 20)]].mean(0))
    return c[int(np.argmax(np.where(size > .08, r, -1)))]


def _unary(s: Segment, prof: Profile) -> float:
    w: dict[str, float] = {}
    if s.human: w["human"] = 14. * s.human
    if prof.number:
        # Reads closer than 0.35 s see the same view, so they are not independent evidence.
        last, kept = -9., []
        for t, n, cf in sorted(s.reads):
            if t - last >= .35: kept.append((n, cf)); last = t
            elif kept and cf > kept[-1][1]: kept[-1] = (n, cf)
        pos = [cf for n, cf in kept if n == prof.number]
        neg = [cf for n, cf in kept if n != prof.number and not (len(n) < len(prof.number) and n in prof.number)]
        part = [cf for n, cf in kept if len(n) < len(prof.number) and n in prof.number]
        if pos: w["number_match"] = min(10., sum(3.2 + 1.6 * (cf - .5) for cf in pos))
        if neg: w["number_conflict"] = -min(14., sum(3.6 + 1.2 * (cf - .5) for cf in neg))
        if part: w["number_partial"] = -.2 * min(3, len(part))
    if "_teamd" in s.why:
        e = s.why["_teamd"]; w["uniform"] = .7 * min(1, e / 3) if e > 0 else max(-6., 1.5 * e)
    if not math.isnan(s.shoe): w["shoes"] = 1.1 if s.shoe >= .22 else (.3 if s.shoe >= .1 else -.7)
    if not math.isnan(s.sleeve): w["sleeve"] = 1.0 if s.sleeve >= .6 else (-.7 if s.sleeve <= .25 else 0.)
    s.why = {**{k: v for k, v in s.why.items() if k.startswith("_")}, **w}
    return _total(s)


WEAK = ("uniform", "shoes", "sleeve", "look")      # teammates can share all of these


def _total(s: Segment) -> float:
    """Weak cues can rule someone out, but together they add at most 1.0, which isn't enough to
    carry belief across an overlap with a same-uniform teammate (0.80 -> 0.92, short of 0.95)."""
    weak = sum(s.why.get(k, 0.) for k in WEAK)
    return min(1., weak) + sum(v for k, v in s.why.items() if not k.startswith("_") and k not in WEAK)


def _links(segs: list[Segment], fps: float) -> dict[int, tuple[int, float, str]]:
    """successor map: sid -> (next sid, P(same person across the boundary), reason)."""
    nxt: dict[int, tuple[int, float, str]] = {}
    by: dict[int, list[Segment]] = {}
    for s in segs: by.setdefault(s.track.tid, []).append(s)
    for L in by.values():
        L.sort(key=lambda s: s.i0)
        for a, b in zip(L, L[1:]):
            f = a.track.obs[b.i0].f
            cd = min((c for g, _, c in a.track.risks if abs(g - f) <= fps), default=20.)
            sd = sig_distance(a.sig(), b.sig())
            # Different uniforms make a swap obvious; same uniforms make it nearly invisible.
            p = .97 if (cd > 24 and not (sd > 16)) else (.90 if cd > 14 else .80)
            if sd > 22: p = .5
            nxt[a.sid] = (b.sid, p, "overlap")
    starts = [L[0] for L in by.values()]; ends = [L[-1] for L in by.values()]
    cand: dict[int, list] = {}
    for e in ends:
        oe = e.track.last; h = oe.box[3] - oe.box[1]; cx, cy = (oe.box[0] + oe.box[2]) / 2, oe.box[3]
        for s in starts:
            if s.track.tid == e.track.tid or s.track.shot != e.track.shot: continue
            os = s.track.obs[0]; g = os.t - oe.t
            if not 0 < g < 1.6: continue
            d = math.hypot((os.box[0] + os.box[2]) / 2 - cx, os.box[3] - cy) / (h + 1e-6)
            sd = sig_distance(e.sig(), s.sig())
            if d < .5 + 1.5 * g and not sd > 18: cand.setdefault(e.sid, []).append((d + sd / 30, s.sid))
    inv: dict[int, list] = {}
    for e, L in cand.items():
        for c, s in L: inv.setdefault(s, []).append((c, e))
    for e, L in cand.items():
        L.sort(); c, s = L[0]; I = sorted(inv[s])
        if I[0][1] != e: continue
        amb = (len(L) > 1 and L[1][0] - c < .35) or (len(I) > 1 and I[1][0] - I[0][0] < .35)
        nxt[e] = (s, .6 if amb else .88, "reappeared")
    return nxt


def resolve(segs: list[Segment], prof: Profile, fps: float) -> list[Segment]:
    assign_teams(segs, prof)
    for s in segs: s.llr = _unary(s, prof)
    _propagate(segs, fps)
    # Second pass: with anchors known, compare the unsure same-uniform segments to confirmed looks.
    anchors = [s for s in segs if s.p > .97 and (s.why.get("number_match", 0) > 3 or s.human > 0) and len(s.obs) >= 8]
    if anchors:
        A = np.array([s.sig() for s in anchors]); own = np.nanmedian(A, 0)
        others = [s.sig() for s in segs if s.why.get("number_conflict", 0) < -3 and s.team == 0]
        for s in segs:
            if s in anchors or s.human: continue
            d = sig_distance(s.sig(), own)
            if np.isnan(d): continue
            do = min((sig_distance(s.sig(), o) for o in others), default=14.)
            s.why["look"] = float(np.clip((do - d) / 6, -1.5, 1.)); s.llr = _total(s)
        _propagate(segs, fps)
    _exclusive(segs)
    return segs


def _propagate(segs: list[Segment], fps: float) -> None:
    nxt = _links(segs, fps); S = {s.sid: s for s in segs}; has_prev = {v[0] for v in nxt.values()}
    for s in segs: s.why["_anchor"] = s.why.get("number_match", 0) > 3 or s.human > 0
    seen = set()
    for s in segs:
        if s.sid in has_prev or s.sid in seen: continue
        chain, stay = [s], []
        while chain[-1].sid in nxt and nxt[chain[-1].sid][0] not in seen:
            n, p, _ = nxt[chain[-1].sid]
            if S[n] in chain: break
            stay.append(p); chain.append(S[n])
        seen |= {c.sid for c in chain}
        n = len(chain); e = np.array([[1., math.exp(np.clip(c.llr, -30, 30))] for c in chain]); e /= e.sum(1, keepdims=True)
        pi = np.array([.9, .1]); fw = np.zeros((n, 2)); bw = np.ones((n, 2))
        T = lambda p: np.array([[1 - (1 - p) / 9, (1 - p) / 9], [1 - p, p]])
        fw[0] = pi * e[0]; fw[0] /= fw[0].sum()
        for i in range(1, n): fw[i] = (fw[i - 1] @ T(stay[i - 1])) * e[i]; fw[i] /= fw[i].sum()
        for i in range(n - 2, -1, -1): bw[i] = T(stay[i]) @ (e[i + 1] * bw[i + 1]); bw[i] /= bw[i].sum()
        g = fw * bw; g /= g.sum(1, keepdims=True)
        anc = any(c.why["_anchor"] for c in chain)
        for c, v in zip(chain, g[:, 1]):
            c.p = float(v)
            c.status = CONFIRMED if v >= P_CONF and anc else PROBABLE if v >= P_PROB else REJECTED if v < .05 else UNKNOWN


def _exclusive(segs: list[Segment]) -> None:
    C = sorted([s for s in segs if s.status == CONFIRMED], key=lambda s: -s.llr)
    kept: list[Segment] = []
    for s in C:
        clash = [k for k in kept if min(k.t1, s.t1) - max(k.t0, s.t0) > .25]
        if not clash: kept.append(s); continue
        for k in clash:
            if k.llr - s.llr < 3 and not k.human > 0:     # too close to call: trust neither
                k.status = PROBABLE; k.why["conflict"] = -1.
                kept = [x for x in kept if x is not k]
        s.status = PROBABLE; s.why["conflict"] = -1.


def explain(s: Segment) -> dict:
    """Human-readable evidence, stored with the assessment."""
    return {k: round(float(v), 2) for k, v in s.why.items() if not k.startswith("_")}
