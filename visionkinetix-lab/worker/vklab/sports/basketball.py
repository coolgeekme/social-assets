"""Basketball events for one confirmed athlete.

Distances are in body heights (h), which cancels zoom and is meaningful without a court
homography. Every rule can return "unknown"; an outcome is only stated when the ball is
actually seen going through or coming off the rim.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from ..ball import Rim, handlers, margins, link_ball, people_by_frame, reach, rim_tracks
from ..camera import warp
from ..identity import CONFIRMED, Segment
from ..perceive import Percept
from .base import Observation


BASKET_MEMORY_S = 10      # camera motion adds up small errors, so a basket's spot is trusted this long after it was last seen
MIN_TALL = .0625      # 80 px in a 1280-wide frame. Below this the ball is a dozen pixels and hands can't be told apart
GUARDING = 1.         # body heights. Farther off than this it's often the help defender, and the man on the ball is someone else
CLEAR_S = 2.2         # a possession shorter than this is too easy to misread to count
DEPTH = 1.8      # from a normal stand, one step toward the camera moves the feet about 1/1.8 as far as one step sideways


def feet(b) -> tuple[float, float]: return (b[0] + b[2]) / 2, b[3]


@dataclass
class Run:
    tid: int; a: int; b: int   # inclusive frame range


@dataclass
class Shot:
    tid: int; f_rel: int; f_rim: int | None; outcome: str; conf: float; dist_h: float; near_rim: bool


def wrong_basket(shots: list[tuple[int | None, int, float]]) -> dict[int, int]:
    """Shots (basket, team, time) that go against the basket each team is attacking, as {index: team}. Teams switch at half,
    so only shots within six minutes vote, and at least three must."""
    odd = {}
    for i, (b, tm, t) in enumerate(shots):
        if b is None or tm not in (0, 1): continue
        v = [1 if (tm2 == tm) == (b2 == b) else -1 for j, (b2, tm2, t2) in enumerate(shots) if j != i and b2 is not None and tm2 in (0, 1) and abs(t2 - t) < 360]
        if len(v) >= 3 and sum(v) <= -.5 * len(v): odd[i] = tm
    return odd


class Ctx:
    def __init__(self, P: Percept, segs: list[Segment]):
        self.P, self.fps = P, P.fps
        self.people = people_by_frame(P); self.rims = rim_tracks(P)
        self.ball = link_ball(P, self.people); self.own = handlers(P, self.people, self.ball); self.margin = margins(P, self.people, self.ball, self.own)
        F = len(P.t); self.target = np.full(F, -1); self.team: dict[tuple[int, int], int] = {}
        self.box: dict[int, dict[int, tuple]] = {}
        self._team = {}
        for s in segs:
            for o in s.obs:
                self.box.setdefault(s.track.tid, {})[o.f] = o.box
                self._team.setdefault(s.track.tid, {})[o.f] = s.team
                if s.status == CONFIRMED: self.target[o.f] = s.track.tid
        self.vel = self._velocities(); self.baskets = self._baskets(); self.shots = self._shots(); self.runs = self._runs()      # a shot also settles who had the ball
        self.goals = self._goals()
        if self._wrong_way(): self.goals = self._goals()

    # -- geometry helpers
    def team_of(self, tid: int, f: int) -> int:
        d = self._team.get(tid, {})
        if f in d: return d[f]
        k = min(d, key=lambda g: abs(g - f), default=None); return d[k] if k is not None else -1

    def bx(self, tid: int, f: int, tol: int = 5):
        d = self.box.get(tid, {})
        for k in range(tol + 1):
            for g in (f - k, f + k):
                if g in d: return d[g]
        return None

    def compose(self, a: int, b: int) -> np.ndarray:
        M = np.eye(3)
        for f in range(a + 1, b + 1): M = np.vstack([self.P.M[f], [0, 0, 1]]) @ M
        return M

    def _velocities(self) -> dict[int, dict[int, tuple[float, float]]]:
        """Court-relative velocity (body heights / s), foot point, camera motion removed."""
        k = max(2, round(self.fps / 3)); v: dict = {}
        cum = [np.eye(3)]
        for f in range(1, len(self.P.t)): cum.append(np.vstack([self.P.M[f], [0, 0, 1]]) @ cum[-1])
        self.cum = cum; self.inv = [np.linalg.inv(m) for m in cum]
        for tid, d in self.box.items():
            fs = sorted(d); S = set(fs); o = {}
            for f in fs:
                g = f - k
                if g not in S or any(self.P.cut[g + 1:f + 1]): continue
                M = cum[f] @ np.linalg.inv(cum[g]); a, b = d[g], d[f]; h = b[3] - b[1]
                px, py = warp(M, (a[0] + a[2]) / 2, a[3]); o[f] = (((b[0] + b[2]) / 2 - px) / h * self.fps / k, (b[3] - py) / h * self.fps / k)
            v[tid] = o
        return v

    def speed(self, tid: int, a: int, b: int) -> float:
        d = self.vel.get(tid, {}); x = [math.hypot(d[f][0], 1.6 * d[f][1]) for f in range(a, b + 1) if f in d]
        return float(np.median(x)) if len(x) >= max(3, .3 * (b - a + 1)) else float("nan")

    # -- ball control
    def _runs(self) -> list[Run]:
        R: list[Run] = []
        for f, i in enumerate(self.own):
            if i < 0: continue
            if R and R[-1].tid == i and f - R[-1].b <= self.fps * .5 and not any(self.P.cut[R[-1].b + 1:f + 1]): R[-1].b = f
            else: R.append(Run(int(i), f, f))
        R = [r for r in R if (r.b - r.a + 1) >= max(3, .2 * self.fps)]
        out: list[Run] = []
        for r in R:
            if out and out[-1].tid == r.tid and r.a - out[-1].b <= self.fps * .5: out[-1].b = r.b
            else: out.append(r)
        # Blue, red for a moment, blue again: the red defender was standing in front of the ball. Two steals in two seconds is not a thing.
        team = lambda r: self.team_of(r.tid, (r.a + r.b) // 2); i = 1
        while i + 1 < len(out):
            p, r, n = out[i - 1:i + 2]; lim = 1.2 * self.fps
            if team(p) == team(n) != team(r) and (r.b - r.a) < 2.5 * self.fps and r.a - p.b < lim and n.a - r.b < lim and not any(self.P.cut[p.b + 1:n.a + 1]) and not any(p.a < s.f_rel < n.a for s in self.shots):
                if p.tid == n.tid: out[i - 1:i + 2] = [Run(p.tid, p.a, n.b)]; continue
                out.pop(i); p.b = min(r.b, max((f for f in range(p.b, r.b + 1) if f in self.box.get(p.tid, {})), default=p.b)); continue
            i += 1
        return out

    # -- shots
    def rim_near(self, f: int, x: float):
        return min(self.rims[f], key=lambda r: abs(r.x - x), default=None) if 0 <= f < len(self.rims) else None

    def _baskets(self) -> list[dict[int, Rim]]:
        """Every basket seen in this stretch of film, for every frame, even while it's out of view: its last or next
        known spot carried along by camera motion. Key 0 is the left basket, 1 the right one."""
        F = len(self.P.t); seg = np.cumsum(self.P.cut); out: list[dict[int, Rim]] = [{} for _ in range(F)]; inv = self.inv; H = [b[3] - b[1] for p in self.people for _, b, _ in p]; h = float(np.median(H)) if H else 120.
        for g in np.unique(seg):
            fs = np.flatnonzero(seg == g); K: list[list] = []          # clusters: [[frame, Rim in court coordinates], ...]
            for f in fs:
                for r in self.rims[f]:
                    x, y = warp(inv[f], r.x, r.y); k = min(K, key=lambda k: abs(k[-1][1].x - x), default=None); e = Rim(x, y, r.w * math.sqrt(abs(np.linalg.det(inv[f][:2, :2]))), r.score, r.n)
                    if k is not None and abs(k[-1][1].x - x) < 5 * h: k.append([f, e])
                    else: K.append([[f, e]])
            K = sorted((k for k in K if len(k) >= .5 * self.fps), key=lambda k: k[-1][1].x); K = [K[0], K[-1]] if len(K) > 1 else K
            for i, k in enumerate(K):
                at = np.array([e[0] for e in k])
                for f in fs:
                    j = int(np.argmin(abs(at - f)))
                    if abs(at[j] - f) < BASKET_MEMORY_S * self.fps: r = k[j][1]; x, y = warp(self.cum[f], r.x, r.y); out[f][i if len(K) > 1 else -1] = Rim(x, y, r.w * math.sqrt(abs(np.linalg.det(self.cum[f][:2, :2]))), r.score, r.n)
        return out

    def _wrong_way(self) -> bool:
        """A possession headed for the basket its team defends means the ball was really with the player guarding him.

        Hand it to the nearest player of the other team, and never count it: we got there by elimination."""
        S = [(self._side(s.f_rim), self.team_of(s.tid, s.f_rel), self.P.t[s.f_rel]) for s in self.shots if s.tid >= 0]; S = [x for x in S if x[0] is not None and x[1] in (0, 1)]; changed = False
        for r, g in zip(self.runs, self.goals):
            tm = self.team_of(r.tid, (r.a + r.b) // 2); t = self.P.t[r.a]; v = [1 if (b == g) == (q == tm) else -1 for b, q, u in S if abs(u - t) < 360]
            if g not in (0, 1) or tm not in (0, 1) or len(v) < 3 or sum(v) > -.5 * len(v): continue
            C: dict[int, list[float]] = {}
            for f in range(r.a, r.b + 1):
                if np.isnan(self.ball[f][0]): continue
                for i, b, _ in self.people[f]:
                    if i != r.tid and self.team_of(i, f) == 1 - tm: C.setdefault(i, []).append(min(3., reach(self.ball[f], b)))
            best = min((i for i in C if len(C[i]) > .5 * (r.b - r.a)), key=lambda i: np.mean(C[i]), default=None); self.margin[r.a:r.b + 1] = 0.
            if best is not None and np.mean(C[best]) < 1.5: r.tid = best; changed = True
        return changed

    def _goals(self) -> list[int | None]:
        """Which basket each spell of ball control is going toward: where it ends in a shot, or else the way the ball moves."""
        out: list[int | None] = [None] * len(self.runs); i = 0; team = lambda r: self.team_of(r.tid, (r.a + r.b) // 2)
        while i < len(self.runs):
            j = i
            ended = lambda r: any(r.a - 2 <= s.f_rel <= r.b + .4 * self.fps for s in self.shots)
            while j + 1 < len(self.runs) and not ended(self.runs[j]) and team(self.runs[j + 1]) == team(self.runs[i]) and self.runs[j + 1].a - self.runs[j].b < 2.5 * self.fps and not any(self.P.cut[self.runs[j].b + 1:self.runs[j + 1].a + 1]): j += 1
            a, z = self.runs[i].a, self.runs[j].b; B = self.baskets[z]; shot = next((s for s in self.shots if a - 2 <= s.f_rel <= z + .4 * self.fps), None); A, Z = self.bx(self.runs[i].tid, a), self.bx(self.runs[j].tid, z); g = None
            if shot is not None and self.baskets[shot.f_rim]: x = self.ball[shot.f_rim][0]; g = min(self.baskets[shot.f_rim], key=lambda k: abs(self.baskets[shot.f_rim][k].x - x))
            elif B and A and Z:
                x = feet(Z)[0]; go = (x - warp(self.cum[z] @ self.inv[a], *feet(A))[0]) / (Z[3] - Z[1]); near = min(B, key=lambda k: abs(B[k].x - x))
                ahead = [k for k in B if (B[k].x - x) * go > 0] if abs(go) > 2 else [near]
                g = ahead[0] if ahead else None
            for q in range(i, j + 1): out[q] = g
            i = j + 1
        return out

    def goal(self, r: Run, f: int) -> Rim | None:
        i = next((k for k, q in enumerate(self.runs) if q is r or (q.tid == r.tid and q.a == r.a)), None); g = self.goals[i] if i is not None else None
        return self.baskets[f].get(g) if g is not None and 0 <= f < len(self.baskets) else None

    @staticmethod
    def to_rim(foot: tuple[float, float], rim, h: float) -> float:
        """Distance along the floor to the spot under the rim, in body heights. A rim is .457 m wide and 3.05 m up, which
        gives that spot (6.67 widths down, less when seen from above). Both constants were fitted on the dev games."""
        return math.hypot(foot[0] - rim.x, 2.6 * (foot[1] - (rim.y + 5.7 * rim.w))) / h

    def whole(self, b) -> bool:
        """False when the frame edge cuts off the feet, so there is no floor position to measure."""
        return b is not None and b[3] < self.P.size[1] - 4

    def parked(self, tid: int, a: int, z: int, least: float = 8.) -> bool:
        """Hasn't left one spot for `least` seconds or more around these frames: on the bench, hurt, or the clock is stopped. Not a habit to grade."""
        d = self.box.get(tid, {}); k = int(4 * self.fps); seg = [f for f in range(max(0, a - k), min(len(self.P.t), z + k)) if f in d]
        for f in range(a, max(-1, a - k), -1):
            if f in d and self.P.cut[f]: seg = [g for g in seg if g >= f]; break
        if len(seg) < 2 or seg[-1] - seg[0] < least * self.fps: return False
        p = np.array([warp(self.inv[f], *feet(d[f])) for f in seg[::3]]); h = np.median([d[f][3] - d[f][1] for f in seg])
        return float(np.ptp(np.percentile(p[:, 0], [5, 95]))) < 1. * h

    def subbing(self, tid: int, a: int, z: int) -> bool:
        """Came from the bench or is headed to it: starts or ends this stretch beside someone who's been sitting there, or stays put there for 8 seconds."""
        d = self.box.get(tid, {}); w, k = int(8 * self.fps), int(1.5 * self.fps)
        for lo, hi, at in ((a - w, a, range(a, a - k, -1)), (z, z + w, range(z, z + k))):
            seg = [f for f in range(max(0, lo), min(len(self.P.t), hi)) if f in d]
            if len(seg) > .8 * w and not any(self.P.cut[seg[0] + 1:seg[-1] + 1]):
                p = np.array([warp(self.inv[f], *feet(d[f])) for f in seg[::3]])
                if np.ptp(np.percentile(p[:, 0], [5, 95])) < np.median([d[f][3] - d[f][1] for f in seg]): return True
            f = next((f for f in at if f in d), None)
            if f is None: continue
            b = d[f]; h = b[3] - b[1]
            for i, q, _ in self.people[f]:
                if i != tid and math.hypot((b[0] + b[2] - q[0] - q[2]) / 2, 2.6 * (b[3] - q[3])) < 2.1 * h and self.parked(i, f, f, 5.): return True
        return False

    def both_seen(self, a: int, b: int, lo: int, hi: int) -> bool:
        """Two tracks are surely two people only if both were on screen at the same time."""
        A, B = self.box.get(a, {}), self.box.get(b, {}); return any(f in A and f in B for f in range(lo, hi + 1))

    def sure(self, *runs: Run | None, need: float = 4.5) -> bool:
        """Was it clear-cut who had the ball in all of these, and were they big enough on screen to tell?"""
        return all(r is not None and float(np.median(self.margin[r.a:r.b + 1])) >= need and self.big(r.tid, r.a, r.b) for r in runs)

    def big(self, tid: int, a: int, b: int) -> bool:
        d = self.box.get(tid, {}); h = [d[f][3] - d[f][1] for f in range(a, b + 1) if f in d]
        return bool(h) and float(np.median(h)) >= MIN_TALL * self.P.size[0]

    def sure_shot(self, s: Shot) -> bool:
        """Was it clear-cut who let it go, and was the ball in view for most of its flight?"""
        k = int(.5 * self.fps); z = s.f_rim or s.f_rel
        return s.tid >= 0 and self.big(s.tid, max(0, s.f_rel - k), s.f_rel) and float(np.median(self.margin[max(0, s.f_rel - k):s.f_rel] if s.f_rel else [0.])) >= 3 and np.mean([not np.isnan(b[0]) and b[3] > 0 for b in self.ball[s.f_rel:z + 1]]) >= .5

    def flight(self, r: Run, n: Run) -> float:
        """How far the ball travelled from one player's hands to another's, in body heights. 0 unless it was really seen
        going: two people on screen together, a believable speed, and the ball out of both players' reach on the way."""
        k = int(.5 * self.fps); a, z = self.bx(r.tid, r.b), self.bx(n.tid, n.a)
        if not a or not z or not self.both_seen(r.tid, n.tid, r.b - k, n.a + k): return 0.
        gap = math.dist(warp(self.cum[n.a] @ self.inv[r.b], *feet(a)), feet(z)) / (a[3] - a[1])
        if gap > 9 * (n.a - r.b + 1) / self.fps: return 0.
        for f in range(r.b + 1, n.a):
            A, Z = self.bx(r.tid, f), self.bx(n.tid, f)
            if not np.isnan(self.ball[f][0]) and A and Z and min(reach(self.ball[f], A), reach(self.ball[f], Z)) > .9: return gap
        return 0.

    def _shots(self) -> list[Shot]:
        """Start from the ball arriving at a rim, go back up its arc to the top, then down to the hands it left."""
        out: list[Shot] = []; arg: dict = {}; fps = self.fps; F = len(self.P.t); Q = np.full(F, 9.); R: list = [None] * F
        for f in range(F):
            if np.isnan(self.ball[f][0]): continue
            for rm in self.rims[f]:
                q = math.hypot(self.ball[f][0] - rm.x, self.ball[f][1] - rm.y) / rm.w
                if q < Q[f]: Q[f], R[f] = q, rm
        f = 0
        while f < F:
            if Q[f] > 1.7: f += 1; continue
            z = f
            while z + 1 < F and z - f < 1.2 * fps and Q[z + 1:z + 4].min(initial=9.) <= 1.7: z += 1
            fc = f + int(np.argmin(Q[f:z + 1])); s = self._trace(fc, Q[fc], R[fc], out[-1].f_rim if out else -1)
            if s: out.append(s); arg[id(s)] = (fc, Q[fc], R[fc], out[-2].f_rim if len(out) > 1 else -1)
            f = z + 1
        fix = list(out); odd = wrong_basket([(self._side(s.f_rim), self.team_of(s.tid, s.f_rel) if s.tid >= 0 else -1, self.P.t[s.f_rel]) for s in out])
        for i, tm in odd.items(): fix[i] = self._trace(*arg[id(out[i])], team=1 - tm) or replace(out[i], tid=-1)
        return fix

    def _side(self, f: int) -> int | None:
        B = self.baskets[f]; x = self.ball[f][0]; return min(B, key=lambda k: abs(B[k].x - x)) if len(B) == 2 and not np.isnan(x) else None

    def _trace(self, fc: int, q: float, rim, after: int, team: int | None = None) -> Shot | None:
        fps = self.fps; lo = fc
        while lo > max(0, after, fc - int(1.9 * fps)) and not self.P.cut[lo]: lo -= 1
        Y = {}                                             # height in the image at fc's camera position, so panning doesn't matter
        for f in range(lo, fc + 1):
            if not np.isnan(self.ball[f][0]): Y[f] = warp(self.cum[fc] @ self.inv[f], *self.ball[f][:2])[1]
        if len(Y) < 4: return None
        top = min(Y, key=Y.get)                            # the top of the arc
        C = {f: {tid: c for tid, b, _ in self.people[f] if (team is None or self.team_of(tid, f) == team) and (c := reach(self.ball[f], b)) < 1.3} for f in Y if f <= top}
        held = [f for f in C if C[f]]
        if not held: return None
        # The ball also passes over defenders on its way up. The shooter is whoever had it longest just before it left.
        end = max(held); w = int(.6 * fps); S: dict[int, float] = {}
        for g in range(end - w, end + 1):
            for tid, c in C.get(g, {}).items(): S[tid] = S.get(tid, 0.) + 1.3 - c + (.4 if self.own[g] == tid else 0.)
        tid = max(S, key=S.get); rest = sorted(S.values())[-2] if len(S) > 1 else 0.; fr = max(g for g in range(end - w, end + 1) if tid in C.get(g, {}))
        box = self.bx(tid, fr)
        if box is None or S[tid] < 1.5: return None
        h = box[3] - box[1]; over = (warp(self.cum[fc] @ self.inv[fr], box[0], box[1])[1] - Y[top]) / h
        if fc - fr < 2 or (over < .12 and q > .9): return None      # never rose: a pass or a dribble in front of the rim
        rm = self.rim_near(fr, (box[0] + box[2]) / 2) or rim; dist = self.to_rim(feet(box), rm, h); oc, cf = self._outcome(fc)
        if rest > .75 * S[tid]: tid = -1                   # too close to call: someone shot, but nobody gets the credit or the blame
        else:
            for g in range(end - w, fr + 1):
                if tid in C.get(g, {}): self.own[g] = tid
        return Shot(tid, fr, fc, oc, cf, dist, dist < .95 and (fc - fr) / fps < .95)

    def _outcome(self, fc: int) -> tuple[str, float]:
        fps = self.fps; a, z = max(0, fc - int(.45 * fps)), min(len(self.P.t) - 1, fc + int(1.0 * fps)); S = []
        for f in range(a, z + 1):
            if self.P.cut[f] and f > fc: break
            x, y, d, c = self.ball[f]; rm = self.rim_near(f, x if not np.isnan(x) else self.ball[fc][0])
            if np.isnan(x) or rm is None: continue
            S.append((f, (x - rm.x) / rm.w, (y - rm.y) / rm.w, c))
        real = [s for s in S if s[3] > 0]
        above = [s for s in real if s[2] < -.12 and abs(s[1]) < 1.6]
        if len(real) < 4 or not above: return "unknown", 0.
        f0 = max(s[0] for s in above if s[0] <= fc + .35 * fps) if any(s[0] <= fc + .35 * fps for s in above) else above[-1][0]
        aft = [s for s in S if s[0] > f0][:int(.75 * fps)]
        ra = [s for s in aft if s[3] > 0]
        if not ra: return "unknown", 0.
        u0 = next(s for s in S if s[0] == f0)
        # Crossing point of the rim plane, by interpolation.
        below = next((s for s in aft if s[2] >= 0), None); pv = max((s for s in S if s[0] < below[0]), key=lambda s: s[0]) if below else None
        if below is not None and pv is not None:
            k = (0 - pv[2]) / (below[2] - pv[2] + 1e-9) if below[2] != pv[2] else 0.; uc = pv[1] + (below[1] - pv[1]) * min(1, max(0, k))
            net = [s for s in aft if .25 < s[2] < 1.7]; inside = [s for s in net if abs(s[1]) < .5]
            if abs(uc) < .5 and len([s for s in net if s[3] > 0]) >= 1 and len(inside) == len(net):
                mono = all(q[2] >= p[2] - .12 for p, q in zip(net, net[1:]))
                if mono: return "made", round(min(.95, .62 + .1 * len([s for s in inside if s[3] > 0]) + .2 * (.5 - abs(uc))), 2)
            out = [s for s in ra if s[2] < 2.2 and abs(s[1]) > .72]
            if len(out) >= 2 or (out and abs(uc) > .6): return "missed", round(min(.95, .6 + .09 * len(out) + .15 * min(1, max(0, abs(uc) - .4))), 2)
        else:
            out = [s for s in ra if abs(s[1]) > .9]
            if len(out) >= 2: return "missed", .68
        return "unknown", 0.


class Basketball:
    name = "basketball"

    def observe(self, c: Ctx) -> list[Observation]:
        obs: list[Observation] = []; T = c.P.t; fps = c.fps
        is_t = lambda tid, f: any(0 <= g < len(T) and c.target[g] == tid for g in range(f - 4, f + 5))
        shot_by_run = {}
        for s in c.shots:
            for r in c.runs:
                if r.tid == s.tid and r.a - 2 <= s.f_rel <= r.b + int(.4 * fps): shot_by_run[id(r)] = s
        for n, r in enumerate(c.runs):
            mine = is_t(r.tid, r.b) and is_t(r.tid, (r.a + r.b) // 2)
            s = shot_by_run.get(id(r)); nx = next((q for q in c.runs[n + 1:] if q.tid != r.tid), None); pv = next((q for q in reversed(c.runs[:n]) if q.tid != r.tid), None)
            if mine:
                obs += self._touch(c, r, s, nx, pv)
            elif c.team_of(r.tid, (r.a + r.b) // 2) == 1:
                obs += self._defense(c, r, s)
            elif c.team_of(r.tid, (r.a + r.b) // 2) == 0:
                obs += self._offball(c, r, n)
        obs += self._transition(c)
        return sorted(obs, key=lambda o: o.t0)

    # -- athlete has the ball
    def _touch(self, c: Ctx, r: Run, s: Shot | None, nx, pv) -> list[Observation]:
        T, fps, out = c.P.t, c.fps, []
        b = c.bx(r.tid, r.a); dur = (r.b - r.a) / fps; bounces = self._dribbles(c, r)
        drive = self._drive(c, r)
        if pv is not None and c.team_of(pv.tid, pv.b) == 0 and .0 < (r.a - pv.b) / fps < 1.3 and c.both_seen(r.tid, pv.tid, pv.b - int(.5 * fps), r.a + int(.5 * fps)):
            out.append(Observation("catch", T[pv.b], T[r.a], "off_ball", 0, .6, detail={"from_tid": pv.tid}, note="Received a pass", clear=c.sure(pv, r)))
        if bounces >= 2:
            lost = nx is not None and s is None and c.team_of(nx.tid, nx.a) == 1 and (nx.a - r.b) / fps < 1.2 and not any(q.f_rel >= r.a and q.f_rel <= nx.a for q in c.shots)
            out.append(Observation("dribble", T[r.a], T[r.b], "ball_handling", -1 if lost else 1, .55 if lost else .6,
                                   "lost" if lost else "kept", {"bounces": bounces, "seconds": round(dur, 1)},
                                   f"{bounces} dribbles, " + ("possession went to the other team" if lost else "kept control"), clear=dur >= CLEAR_S and c.sure(r) and (not lost or c.sure(nx))))
        if drive: out.append(Observation("drive", T[drive[0]], T[drive[1]], "finishing" if s and s.near_rim else "decision_making", 0, .6, detail={"gain_h": round(drive[2], 2)}, note="Attacked the rim off the dribble", clear=c.sure(r)))
        if s is not None:
            k = "finishing" if s.near_rim else "shooting"; w = {"made": 1, "missed": -1}.get(s.outcome, 0)
            g = self._contest(c, r.tid, s.f_rel); d = dict(dist_h=round(s.dist_h, 2), contest_h=g, after_dribbles=bounces)
            out.append(Observation("shot", T[s.f_rel], T[s.f_rim] if s.f_rim else T[s.f_rel], k, w, s.conf if w else .5, s.outcome, d,
                                   ("Shot at the rim" if s.near_rim else "Jump shot") + {"made": " went in", "missed": " missed", "unknown": ", result not visible"}[s.outcome], clear=c.sure_shot(s)))
            if g is not None and not s.near_rim:
                good = g > 1.0
                out.append(Observation("shot_selection", T[s.f_rel], T[s.f_rel], "decision_making", 1 if good else -1, .5 if .8 < g < 1.2 else .6, "open" if good else "contested", {"contest_h": g}, "Took an open look" if good else "Shot with a defender close", clear=c.sure_shot(s) and (self._alone(c, r.tid, s.f_rel) if good else g <= .8)))
        elif nx is not None and (nx.a - r.b) / fps < 1.4 and not any(c.P.cut[r.b:nx.a + 1]) and not any(r.b - .6 * fps <= q.f_rel <= nx.a for q in c.shots):
            gap = c.flight(r, nx)
            tm = c.team_of(nx.tid, nx.a)
            if gap > .8 and tm == 0: out.append(Observation("pass", T[r.b], T[nx.a], "passing", 1, .65, "completed", {"gap_h": round(gap, 2), "after_drive": bool(drive)}, "Completed a pass" + (" out of a drive" if drive else ""), clear=c.sure(r, nx)))
            elif gap > 1.0 and tm == 1: out.append(Observation("turnover", T[r.b], T[nx.a], "passing", -1, .5, "intercepted", {"gap_h": round(gap, 2)}, "Ball went from the athlete to an opponent", clear=c.sure(r, nx)))
        return out

    @staticmethod
    def _dribbles(c: Ctx, r: Run) -> int:
        y = []
        for f in range(r.a, r.b + 1):
            b = c.bx(r.tid, f, 2)
            if b is not None and not np.isnan(c.ball[f][0]): y.append((b[3] - c.ball[f][1]) / (b[3] - b[1]))
        n, low = 0, False
        for v in y:
            if v < .2 and not low: n += 1; low = True
            elif v > .32: low = False
        return n

    @staticmethod
    def _drive(c: Ctx, r: Run):
        w = int(1.6 * c.fps); best = None
        for a in range(r.a, max(r.a + 1, r.b - int(.5 * c.fps)), 3):
            z = min(r.b, a + w); ba, bz = c.bx(r.tid, a), c.bx(r.tid, z)
            if ba is None or bz is None or any(c.P.cut[a + 1:z + 1]): continue
            rm = c.goal(r, z)
            if rm is None: continue
            M = c.cum[z] @ c.inv[a]; h = bz[3] - bz[1]; e = c.to_rim(feet(bz), rm, h); g = c.to_rim(warp(M, *feet(ba)), rm, h) - e
            if g > 1.35 and e < 2.2 and (best is None or g > best[2]): best = (a, z, g)
        return best

    @staticmethod
    def _contest(c: Ctx, tid: int, f: int):
        b = c.bx(tid, f)
        if not c.whole(b): return None
        h = b[3] - b[1]; d = [math.hypot((b[0] + b[2] - q[0] - q[2]) / 2, DEPTH * (b[3] - q[3])) / h for i, q, _ in c.people[f] if i != tid and c.whole(q) and c.team_of(i, f) == 1]
        return round(min(d), 2) if d else None

    @staticmethod
    def _alone(c: Ctx, tid: int, f: int) -> bool:
        """Nobody but known teammates near the shooter for half a second around the release. A defender can be hidden for a frame."""
        for q in range(f - int(.5 * c.fps), f + int(.25 * c.fps) + 1):
            b = c.bx(tid, q)
            if b is None: continue
            h = b[3] - b[1]
            if any(i != tid and math.hypot((b[0] + b[2] - z[0] - z[2]) / 2, DEPTH * (b[3] - z[3])) / h < 1.2 and c.team_of(i, q) != 0 for i, z, _ in c.people[q]): return False
        return True

    # -- opponent has the ball
    def _defense(self, c: Ctx, r: Run, s: Shot | None) -> list[Observation]:
        T, fps = c.P.t, c.fps; G, side, low = [], [], []
        for f in range(r.a, r.b + 1):
            tid = c.target[f]
            if tid < 0: continue
            b, o = c.bx(tid, f, 0), c.bx(r.tid, f, 2)
            if b is None or o is None: continue
            h = o[3] - o[1]; dist = lambda q: math.hypot((q[0] + q[2] - o[0] - o[2]) / 2, DEPTH * (q[3] - o[3])) / h
            mates = [dist(q) for i, q, _ in c.people[f] if i != tid and i != r.tid and c.team_of(i, f) != 1]      # an unreadable uniform could be a teammate
            d = dist(b); near = not mates or d <= min(mates) + .05; G.append((f, d, near))
            rm = c.goal(r, f)
            if rm is not None and c.whole(b) and c.whole(o): side.append(c.to_rim(feet(b), rm, h) <= c.to_rim(feet(o), rm, h) + .1)
        on = [g for g in G if g[2] and g[1] < 1.7]
        if len(on) < max(1.5 * fps, .5 * len(G)) or not G: return []
        t0, t1 = T[on[0][0]], T[on[-1][0]]; gap = float(np.median([g[1] for g in on])); rs = float(np.mean(side)) if len(side) > .5 * fps else None
        out = []; d = dict(gap_h=round(gap, 2), rim_side=None if rs is None else round(rs, 2), seconds=round(t1 - t0, 1))
        if rs is not None:
            good = rs >= .7
            if good or rs <= .45:
                out.append(Observation("on_ball_defense", t0, t1, "defense", 1 if good else -1, .6, "contained" if good else "beaten", d, "Stayed between the ball and the rim" if good else "Ball handler got to the rim side", clear=t1 - t0 >= CLEAR_S and .15 <= gap <= GUARDING and c.sure(r)))
        if s is not None and c.target[s.f_rel] >= 0:
            b, o = c.bx(c.target[s.f_rel], s.f_rel), c.bx(r.tid, s.f_rel)
            if c.whole(b) and c.whole(o):
                g = math.hypot((b[0] + b[2] - o[0] - o[2]) / 2, DEPTH * (b[3] - o[3])) / (o[3] - o[1]); ok = g < .95
                out.append(Observation("contest", T[s.f_rel], T[s.f_rim or s.f_rel], "defense", 1 if ok else -1, .6, "contested" if ok else "late", dict(gap_h=round(g, 2), opponent_shot=s.outcome), "Contested the shot" if ok else "Closed out late on the shot", clear=c.sure_shot(s) and not .8 < g < 1.1))
        return out

    # -- a teammate has the ball
    def _offball(self, c: Ctx, r: Run, n: int) -> list[Observation]:
        T, fps = c.P.t, c.fps; z = c.runs[n + 1].a if n + 1 < len(c.runs) and c.runs[n + 1].a - r.b < 1.5 * fps else r.b
        fs = [f for f in range(r.a, z + 1) if c.target[f] >= 0]
        if len(fs) < 1.8 * fps: return []
        out = []; tid = int(c.target[fs[len(fs) // 2]]); fs = [f for f in fs if c.target[f] == tid]
        if c.parked(tid, fs[0], fs[-1]): return []
        cut = None; w = int(1.5 * fps)
        for a in range(fs[0], fs[-1] - w + 1, 3):
            ba, bz = c.bx(tid, a), c.bx(tid, a + w)
            if ba is None or bz is None or any(c.P.cut[a + 1:a + w + 1]): continue
            rm = c.goal(r, a + w)
            if rm is None: continue
            M = c.cum[a + w] @ c.inv[a]; h = bz[3] - bz[1]; e = c.to_rim(feet(bz), rm, h); g = c.to_rim(warp(M, *feet(ba)), rm, h) - e
            if g > 1.3 and e < 1.9 and (cut is None or g > cut[1]): cut = (a, g)
        if cut: out.append(Observation("cut", T[cut[0]], T[min(len(T) - 1, cut[0] + w)], "off_ball", 1, .6, detail={"gain_h": round(cut[1], 2)}, note="Cut hard to the rim without the ball", clear=c.sure(r)))
        k = int(2.6 * fps); v = c.vel.get(tid, {}); sp = np.array([math.hypot(v[f][0], 1.6 * v[f][1]) if f in v else np.nan for f in range(fs[0], fs[-1] + 1)])
        a = 0
        while a + k <= len(sp):
            q = sp[a:a + k]
            if np.isfinite(q).mean() > .7 and np.nanpercentile(q, 85) < .42:
                e = a + k
                while e < len(sp) and not sp[e] > .6: e += 1
                if not cut: out.append(Observation("static", T[fs[0] + a], T[min(len(T) - 1, fs[0] + e - 1)], "off_ball", -1, .6, detail={"seconds": round((e - a) / fps, 1)}, note=f"Stood still off the ball for {(e - a) / fps:.1f}s", clear=c.sure(r)))
                break
            a += 3
        return out

    # -- both teams running
    def _transition(self, c: Ctx) -> list[Observation]:
        T, fps = c.P.t, c.fps; F = len(T); flow = np.zeros(F)
        for f in range(F):
            vx = [c.vel[i][f][0] for i, _, _ in c.people[f] if f in c.vel.get(i, {})]
            if len(vx) >= 5: m = np.median(vx); flow[f] = m if np.mean(np.sign(vx) == np.sign(m)) > .65 else 0
        out, f = [], 0; k = np.ones(int(.5 * fps)) / int(.5 * fps); fl = np.convolve(flow, k, "same")
        while f < F:
            if abs(fl[f]) < .9: f += 1; continue
            g = f
            while g < F and fl[g] * fl[f] > 0 and abs(fl[g]) > .55 and not (g > f and c.P.cut[g]): g += 1
            if (g - f) / fps >= 1.1:
                mine, oth = [], []
                for q in range(f, g):
                    sg = np.sign(fl[f]); tid = c.target[q]
                    if tid >= 0 and q in c.vel.get(tid, {}):
                        mine.append(c.vel[tid][q][0] * sg)
                        oth += [c.vel[i][q][0] * sg for i, _, _ in c.people[q] if i != tid and q in c.vel.get(i, {})]
                if len(mine) > .6 * (g - f) and oth and not c.parked(int(c.target[(f + g) // 2]), f, g):
                    m, o = float(np.mean(mine)), float(np.mean(oth)); ratio = m / (o + 1e-6)
                    if ratio > 1.05 or .15 < ratio < .7 and not c.subbing(int(c.target[g - 1] if c.target[g - 1] >= 0 else c.target[f]), f, g): out.append(Observation("transition", T[f], T[g - 1], "transition", 1 if ratio > 1.05 else -1, .55, "ahead" if ratio > 1.05 else "trailing", {"pace_ratio": round(ratio, 2)}, "Ran the floor faster than the group" if ratio > 1.05 else "Ran slower than the group in transition"))
            f = g + 1
        return out
