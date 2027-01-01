"""Scores pipeline output against a synthetic game's exact ground truth.

The game is rebuilt from its seed, so truth comes from the script's court positions in metres,
not from pixels and not from anything the pipeline produced. Observation truth uses the same
definitions the analyzer claims to measure, applied to true positions and true possession.
"""
from __future__ import annotations

from functools import lru_cache

import copy
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent / "worker"), str(HERE / "synthetic")]
from vklab.identity import CONFIRMED, PROBABLE   # noqa: E402
from vklab.track import iou_matrix                                  # noqa: E402

BH = 1.9        # metres per body height


class Truth:
    def __init__(self, G: dict, possessions: int):
        from game import Game, rim
        from render import build
        self.G, self.s = G, build(G["preset"], G["seed"], possessions); self.g = Game(self.s, {}, {}, G["duration"]); self.dur = G["duration"]
        self.fps = G["fps"]; self.F = G["frames"]; self.target = G["target"]; self.team = {p.pid: p.team for p in self.s.players.values()}; self.rim = rim
        self.hold: list[list] = []                       # [t0, t1, pid, dribbled seconds]
        for seg in sorted(self.s.ball, key=lambda x: x[0]):
            if seg[2] not in ("dribble", "hold"): continue
            d = seg[1] - seg[0] if seg[2] == "dribble" else 0
            if self.hold and self.hold[-1][2] == seg[3] and seg[0] - self.hold[-1][1] < .05: self.hold[-1][1] = seg[1]; self.hold[-1][3] += d
            else: self.hold.append([seg[0], seg[1], seg[3], d])
        self.ev = self.s.events

    def pos(self, pid, t): return self.g.pos[pid][self.g.i(t)]
    def on(self, t): return [p.pid for p in self.s.players.values() if not any(a <= t < b for a, b in p.bench)]
    def frame(self, t): return self.F[min(len(self.F) - 1, max(0, round(t * self.fps)))]

    def seen(self, pid, t, vis=.45):
        p = next((p for p in self.frame(t)["players"] if p["pid"] == pid), None); return bool(p and not p["bench"] and p["vis"] >= vis and p["infrm"] >= .6)

    def seen_frac(self, pid, a, b): return float(np.mean([self.seen(pid, t) for t in np.arange(a, b + .01, .2)]))
    def rim_in(self, t, sgn):  return any((h["side"] > 0) == (sgn > 0) if isinstance(h["side"], (int, float)) else True for h in self.frame(t)["hoops"])

    @lru_cache(None)
    def observations(self, pid: int) -> list[dict]:
        """What a perfect observer using this analyzer's definitions would log for one player."""
        out = []; me = self.team[pid]; D = self.s.dir; add = lambda type_, t0, t1, pol, **k: out.append(dict(type=type_, t0=float(t0), t1=float(t1), pol=pol, **k))
        R = lambda team: self.rim(D[team])[:2]
        for e in self.ev:
            if e["type"] == "shot" and e["pid"] == pid:
                add("shot", e["t"], e["t_rim"], 1 if e["made"] else -1, outcome="made" if e["made"] else "missed", near=e["kind"] == "layup")
                opp = [np.linalg.norm(self.pos(q, e["t"]) - self.pos(pid, e["t"])) / BH for q in self.on(e["t"]) if self.team[q] != me]; add("shot_selection", e["t"], e["t"], 1 if min(opp) > 1 else -1, margin=abs(min(opp) - 1))
            if e["type"] == "pass" and e["pid"] == pid: add("turnover" if e.get("stolen") else "pass", e["t"], e["t_catch"], -1 if e.get("stolen") else 1)
            if e["type"] == "catch" and e["pid"] == pid: add("catch", e["t"] - .5, e["t"], 0)
            if e["type"] == "shot" and self.team[e["pid"]] != me and pid in self.on(e["t"]):
                d = {q: np.linalg.norm(self.pos(q, e["t"]) - self.pos(e["pid"], e["t"])) / BH for q in self.on(e["t"]) if self.team[q] == me}
                if min(d, key=d.get) == pid: add("contest", e["t"], e["t_rim"], 1 if d[pid] < .95 else -1, margin=abs(d[pid] - .95))
        lost = {(e["frm"], round(e["t"], 1)) for e in self.ev if e["type"] == "steal" and e["kind"] == "strip"}
        for a, b, who, drib in self.hold:
            T = np.arange(a, b, .1)
            if len(T) < 5: continue
            if who == pid and drib >= 1.2: add("dribble", a, b, -1 if any(f == pid and b <= t <= b + .6 for f, t in lost) else 1)
            if who == pid:
                g = [(np.linalg.norm(self.pos(pid, t) - R(me)) - np.linalg.norm(self.pos(pid, min(b, t + 1.6)) - R(me)), t) for t in T if np.linalg.norm(self.pos(pid, min(b, t + 1.6)) - R(me)) < 2.2 * BH]
                if g and max(g)[0] > 1.35 * BH: add("drive", max(g)[1], min(b, max(g)[1] + 1.6), 0)
            if self.team[who] != me:
                T2 = [t for t in T if pid in self.on(t)]; S, near = [], []
                for t in T2:
                    d = {q: np.linalg.norm(self.pos(q, t) - self.pos(who, t)) for q in self.on(t) if self.team[q] == me}
                    if min(d, key=d.get) == pid and d[pid] < 1.7 * BH: near.append(t); S.append(np.linalg.norm(self.pos(pid, t) - R(self.team[who])) <= np.linalg.norm(self.pos(who, t) - R(self.team[who])) + .1 * BH)
                if len(near) > max(9, .5 * len(T2)):
                    m = float(np.mean(S)); add("on_ball_defense", near[0], near[-1], 1 if m >= .7 else -1 if m <= .45 else 0, margin=min(abs(m - .7), abs(m - .45)))
            if self.team[who] == me and who != pid and pid in self.on((a + b) / 2):
                z = b + .8; T3 = np.arange(a, z, .1); r = R(me)
                g = [(np.linalg.norm(self.pos(pid, t) - r) - np.linalg.norm(self.pos(pid, t + 1.5) - r), t) for t in T3 if t + 1.5 <= z and np.linalg.norm(self.pos(pid, t + 1.5) - r) < 1.9 * BH]; cut = bool(g) and max(g)[0] > 1.3 * BH
                if cut: add("cut", max(g)[1], max(g)[1] + 1.5, 1)
                sp = self.g.speed[pid]; run = 0.
                for t in T3:
                    run = run + .1 if sp[self.g.i(t)] < .55 * BH * .8 else 0.
                    if run >= 2.6 and not cut: add("static", t - run, t, -1); break
        # transition: most players travelling the same way at speed
        P = np.arange(0, self.dur - .2, .1); V = {q.pid: np.gradient(self.g.pos[q.pid][[self.g.i(t) for t in P]][:, 0], .1) for q in self.s.players.values()}
        k = 0
        while k < len(P):
            on = self.on(P[k]); m = np.median([V[q][k] for q in on])
            if abs(m) < .9 * BH: k += 1; continue
            j = k
            while j < len(P) and np.median([V[q][j] for q in on]) * m > 0 and abs(np.median([V[q][j] for q in on])) > .55 * BH: j += 1
            if P[min(j, len(P) - 1)] - P[k] >= 1.1 and pid in on:
                r = np.mean(V[pid][k:j]) / np.mean([V[q][k:j] for q in on if q != pid])
                add("transition", P[k], P[j - 1], 1 if r > 1.05 else -1 if r < .7 else 0, margin=float(min(abs(r - 1.05), abs(r - .7))))
            k = j + 1
        return [o for o in out if o["t1"] <= self.dur and self.seen_frac(pid, o["t0"], o["t1"]) >= .5]        # can't be blamed for what the camera never showed


def match_players(T: Truth, P) -> dict[int, dict[int, int]]:
    """tid -> {frame: true pid}, by box overlap, best match first."""
    out: dict[int, dict[int, int]] = defaultdict(dict); by = defaultdict(list)
    for tr in P.tracks:
        for o in tr.obs: by[o.f].append((tr.tid, o.box))
    for f, L in by.items():
        g = [p for p in T.frame(P.t[f])["players"] if p["infrm"] > .2 and p["vis"] > .1]
        if not g: continue
        I = iou_matrix(np.array([b for _, b in L], float), np.array([p["box"] for p in g], float))
        while I.size and I.max() > .35:
            a, b = np.unravel_index(I.argmax(), I.shape); out[L[a][0]][f] = g[b]["pid"]; I[a] = 0; I[:, b] = 0
    return out


def identity(T: Truth, P, segs, M) -> dict:
    """Seconds the athlete was really visible, and what the system said during them."""
    dt = 1 / P.fps; tg = T.target; vis = {f for f, t in enumerate(P.t) if T.seen(tg, t)}; r = Counter(); wrong, wsegs = 0, 0; got = set(); prob = set()
    for s in segs:
        fs = [o.f for o in s.obs]; w = sum(M.get(s.track.tid, {}).get(f) not in (tg, None) for f in fs); none = sum(M.get(s.track.tid, {}).get(f) is None for f in fs)
        if s.status == CONFIRMED:
            wrong += w; r["unmatched"] += none; wsegs += w > .2 * len(fs); got |= {f for f in fs if M.get(s.track.tid, {}).get(f) == tg}
        elif s.status == PROBABLE: prob |= {f for f in fs if M.get(s.track.tid, {}).get(f) == tg}; r["prob_wrong"] += w
    tot = sum(len(s.obs) for s in segs if s.status == CONFIRMED)
    # A silent switch: one unbroken segment (no recorded risk point) holding two different people for half a second each.
    sw = 0
    for s in segs:
        c = Counter(M.get(s.track.tid, {}).get(o.f) for o in s.obs); c.pop(None, None)
        if len(c) > 1 and c.most_common(2)[1][1] >= .5 * P.fps: sw += 1
    return dict(visible_s=len(vis) * dt, confirmed_s=tot * dt, confirmed_right_s=len(got) * dt, wrong_player_s=wrong * dt, wrong_segments=wsegs, missed_s=len(vis - got) * dt, probable_right_s=len(prob - got) * dt, mixed_segments=sw,
                recall=len(vis & got) / max(1, len(vis)), precision=1 - wrong / max(1, tot))


def perception(T: Truth, P, c) -> dict:
    n = hit = bn = bh = bc = bw = rn = rh = 0
    for f, t in enumerate(P.t):
        fr = T.frame(t); B = np.array([b for _, b, _ in c.people[f]], float).reshape(-1, 4)
        g = [p for p in fr["players"] if not p["bench"] and p["vis"] >= .45 and p["infrm"] > .6]; n += len(g)
        if len(g) and len(B): hit += int((iou_matrix(np.array([p["box"] for p in g], float), B).max(1) > .45).sum())
        b = fr.get("ball"); q = c.ball[f]
        if b and b["vis"] > .5:
            bn += 1; bh += bool(not np.isnan(q[0]) and math.hypot(q[0] - b["xyr"][0], q[1] - b["xyr"][1]) < max(14, 2.2 * b["xyr"][2]))
        if not np.isnan(q[0]):
            bc += 1; bw += not (b and math.hypot(q[0] - b["xyr"][0], q[1] - b["xyr"][1]) < max(22, 3.5 * b["xyr"][2]))
        for h in fr["hoops"]:
            x = (h["box"][0] + h["box"][2]) / 2
            if 15 < x < P.size[0] - 15 and h["box"][1] > 5: rn += 1; rh += any(abs(r.x - x) < 16 and abs(r.y - (h["box"][1] + h["box"][3]) / 2) < 16 for r in c.rims[f])
    return dict(person_recall=hit / max(1, n), ball_recall=bh / max(1, bn), ball_wrong=bw / max(1, bc), rim_recall=rh / max(1, rn), persons=n, balls=bn, rims=rn)


def oracle(base, segs, M, pid: int, teams: dict, target: int):
    """The same tracks with true identity for one player, so event logic can be scored on every player, not just one.
    Ball, runs and shots don't depend on who the athlete is, so they are computed once."""
    c = copy.copy(base); c.target = np.full(len(base.P.t), -1); flip = teams[pid] != teams[target]
    for s in segs:
        k = Counter(M.get(s.track.tid, {}).get(o.f) for o in s.obs); k.pop(None, None)
        if k and k.most_common(1)[0][0] == pid:
            for o in s.obs: c.target[o.f] = s.track.tid
    if flip: c._team = {t: {f: 1 - v if v in (0, 1) else v for f, v in d.items()} for t, d in base._team.items()}
    return c


TOL = 1.0
SPAN = {"dribble", "on_ball_defense", "static", "transition"}


def match(truth: list[dict], obs: list) -> dict[str, Counter]:
    """Greedy one-to-one matching per type. tp/fp/fn for detection; right/wrong/unknown for the call itself."""
    R: dict[str, Counter] = defaultdict(Counter)
    for k in {o["type"] for o in truth} | {o.type for o in obs}:
        t = [o for o in truth if o["type"] == k]; used = set()
        for o in sorted([o for o in obs if o.type == k], key=lambda o: o.t0):
            def gap(x): return max(0., max(o.t0, x["t0"]) - min(o.t1, x["t1"])) if k in SPAN else abs(o.t0 - x["t0"])
            j = min((i for i in range(len(t)) if i not in used and gap(t[i]) <= (.3 if k in SPAN else TOL)), key=lambda i: gap(t[i]), default=None)
            way = {1: "good", -1: "bad"}.get(o.polarity)
            if j is None: R[k]["fp"] += 1; R[k]["fp_called"] += o.polarity != 0; R[k][f"{way}_calls"] += way is not None; continue
            used.add(j); R[k]["tp"] += 1; x = t[j]
            if x["pol"] == 0 and o.polarity == 0: continue
            if o.polarity == 0: R[k]["unknown"] += 1
            elif x["pol"] == o.polarity: R[k]["right"] += 1; R[k][f"{way}_right"] += 1; R[k][f"{way}_calls"] += 1
            elif x.get("margin", 1) < .12 or x["pol"] == 0: R[k]["borderline"] += 1        # truth itself sits on the threshold
            else: R[k]["wrong"] += 1; R[k][f"{way}_calls"] += 1
        for i, x in enumerate(t):
            if i not in used: R[k]["fn"] += 1
    return R


def events_all(T: Truth, P, segs, M, base=None) -> dict[str, Counter]:
    from vklab.sports.basketball import Basketball, Ctx
    R: dict[str, Counter] = defaultdict(Counter); base = base or Ctx(P, segs)
    for p in T.s.players.values():
        if not any(T.seen(p.pid, t) for t in np.arange(0, T.dur, 1.)): continue
        c = oracle(base, segs, M, p.pid, T.team, T.target)
        truth, obs = T.observations(p.pid), Basketball().observe(c)
        for k, v in match(truth, obs).items(): R[k] += v
        for k, v in match(truth, [o for o in obs if o.clear]).items(): R[k] += Counter({"clear_" + n: x for n, x in v.items()})      # the only calls the product counts
    return R


def table(R: dict[str, Counter]) -> str:
    L = [f"{'type':17} {'truth':>5} {'found':>5} {'miss':>5} {'false':>5}  {'call right':>10} {'wrong':>5} {'edge':>5} {'unknown':>7}"]
    for k, c in sorted(R.items()): L.append(f"{k:17} {c['tp'] + c['fn']:5} {c['tp']:5} {c['fn']:5} {c['fp']:5}  {c['right']:10} {c['wrong']:5} {c['borderline']:5} {c['unknown']:7}")
    return "\n".join(L)
