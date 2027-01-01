"""Scripted basketball games with exact ground truth.

A `Script` lays out possessions as keyframes + ball segments; `Game.state(t)` evaluates every
player pose and the ball at time t. Ground-truth events come from the script, never from pixels.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation as R

L, WID, RIM_H, RIM_R = 25.6, 15.24, 3.05, 0.2286
RIM_X = L / 2 - 1.575
DT = 1 / 60


@dataclass
class Player:
    pid: int
    team: str
    number: int
    height: float
    skin: tuple
    hair: tuple
    shoe: tuple
    sleeve: str | None = None      # "left" / "right"
    wristband: str | None = None
    keys: list = field(default_factory=list)       # (t, x, y)
    acts: list = field(default_factory=list)       # (t_event, clip, t_ref_in_clip, pre, post, face_xy)
    guard: list = field(default_factory=list)      # (t0, t1, pid guarded)
    bench: list = field(default_factory=list)      # (t0, t1) off court


def rim(s): return np.array([s * RIM_X, 0., RIM_H])


class Script:
    SPOTS = {1: (8.6, 0.3), 2: (6.6, 5.3), 3: (6.9, -5.2), 4: (4.7, -2.0), 5: (1.9, 2.6)}

    def __init__(self, seed: int, target_pid: int = 2):
        self.rng = np.random.default_rng(seed)
        self.target = target_pid
        self.players: dict[int, Player] = {}
        self.ball: list[tuple] = []
        self.events: list[dict] = []
        self.cuts: list[tuple[float, str]] = [(0., "side")]
        self.t = 0.
        self.dir = {"A": 1, "B": -1}

    def team(self, name, oncourt=True):
        return [p for p in self.players.values() if p.team == name]

    def on(self, team, t):
        return [p for p in self.team(team) if not any(a <= t < b for a, b in p.bench)]

    def key(self, p: Player, t: float, x: float, y: float, jit: float = .25):
        j = self.rng.normal(0, jit, 2) if jit else (0, 0)
        p.keys.append((t, float(np.clip(x + j[0], -L / 2 + .3, L / 2 - .3)), float(np.clip(y + j[1], -WID / 2 + .3, WID / 2 - .3))))

    def ev(self, type_, t, p, **kw):
        self.events.append(dict(type=type_, t=round(float(t), 3), pid=p.pid, team=p.team, number=p.number, **kw))

    def hold(self, a, b, p, mode="dribble"): self.ball.append((a, b, mode, p.pid))

    def passes(self, t, a: Player, b: Player, d=.55):
        self.ball.append((t, t + d, "pass", a.pid, b.pid))
        a.acts.append((t, "PASS", 0, .3, .25, b.pid))
        self.ev("pass", t, a, to=b.pid, t_catch=round(t + d, 3)); self.ev("catch", t + d, b, frm=a.pid)
        return t + d

    def shoot(self, t, p: Player, s: int, made: bool, kind: str, dist: float):
        clip, ref, pre, post = {"jumper": ("JUMP", 3.33, 1.0, .9), "set": ("SHOOT", 2.80, .8, .8),
                                "layup": ("LAYUP", 3.33, .9, .8)}[kind]
        p.acts.append((t, clip, ref, pre, post, ("rim", s)))
        fl = .55 if kind == "layup" else .75 + .045 * dist
        off = self.rng.choice([-1, 1]) * self.rng.uniform(.17, .30), self.rng.choice([-1, 1]) * self.rng.uniform(.05, .22)
        if made: off = self.rng.normal(0, .03, 2)
        self.ball.append((t, t + fl, "shot", p.pid, s, made, tuple(float(o) for o in off)))
        self.ev("shot", t, p, made=bool(made), kind=kind, dist=round(dist, 2), t_rim=round(t + fl, 3))
        return t + fl

    def plan(self, off: str, tmpl: str, out: tuple[int, ...] = (), new: tuple[int, ...] = ()):
        """Cast the next possession before the outlet pass, so the ball goes to whoever brings it up."""
        rng, tg = self.rng, self.players[self.target]
        O = [p for p in self.team(off) if (p in self.on(off, self.t) or p.pid in new) and p.pid not in out]
        roles, pool = {}, [p for p in O if p is not tg]; rng.shuffle(pool)
        if tg in O:
            roles[{"pullup": 1, "drive": 1, "drive_kick": 1, "strip": 1, "pick": 1, "blow_by": 1, "open_pullup": 1}.get(tmpl) or int(rng.choice([2, 3]))] = tg
        for r in (5, 4, 3, 2, 1):          # a player walking on from the bench never starts with the ball
            if r not in roles: q = next((p for p in pool if p.pid in new), pool[-1]); pool.remove(q); roles[r] = q
        self.roles = roles

    def possession(self, off: str, tmpl: str, made: bool):
        deff = "B" if off == "A" else "A"
        s, rng, t0 = self.dir[off], self.rng, self.t
        O, D = self.on(off, t0 + .5), self.on(deff, t0 + .5)
        tg = self.players[self.target]
        has_t = tg in O
        roles = self.roles; assert set(p.pid for p in roles.values()) == set(p.pid for p in O)
        # Plays that go wrong for the defense: beaten off the dribble, or a shooter left alone.
        beat = tmpl == "blow_by"; loose: set[int] = {1} if tmpl == "open_pullup" else set(); alone = tmpl == "open_catch"
        tmpl = {"blow_by": "drive", "open_pullup": "pullup", "open_catch": "catch_shoot"}.get(tmpl, tmpl)
        bx = s * RIM_X
        pos = lambda r: (bx - s * self.SPOTS[r][0], self.SPOTS[r][1])
        h = roles[1]; start = h.keys[-1]
        # Bring-up
        self.hold(t0, t0 + 3.6, h)
        arrive = t0 + rng.uniform(2.9, 3.4)
        for r, p in roles.items():
            x, y = pos(r)
            self.key(p, arrive + (0.25 * (r > 3)), x, y)
        man = {}
        dd = list(D)
        if tg in dd:  # the target guards the ball in "on_ball", else a wing
            g = 1 if tmpl == "on_ball" else int(rng.choice([2, 3]))
            man[g] = tg; dd.remove(tg)
        rng.shuffle(dd)
        for r in (1, 2, 3, 4, 5):
            if r not in man: man[r] = dd.pop()
        for r, p in man.items():
            x, y = pos(r)
            v = np.array([bx - x, -y]); n = v / (np.linalg.norm(v) + 1e-6)
            if beat and r == 1:        # picks the ball up full court and trails it the whole way
                for u in (.3, .6, 1.): q = np.array(start[1:]) * (1 - u) + np.array([x, y]) * u; self.key(p, t0 + .1 + (arrive - t0) * u, q[0] - s * 1.15, q[1] + .45, .05)
                continue
            gap = 1.25 if r == 1 else 1.7
            self.key(p, arrive - .1, x + n[0] * gap, y + n[1] * gap, .15)
        t1 = t0 + 3.6
        shooter, kind, dist = None, "jumper", 5.
        end = t1

        def drift(t_, skip=()):
            for r, p in roles.items():
                if p not in skip: self.key(p, t_, *(np.array(pos(r)) + rng.normal(0, .5, 2)), .1)
            for r, p in man.items():
                if p in skip: continue
                o = roles[r]; ox, oy = (o.keys[-1][1:] if o.keys[-1][0] >= t_ - .6 else pos(r))
                v = np.array([bx - ox, -oy]); n = v / (np.linalg.norm(v) + 1e-6)
                g = 3.4 if r in loose else 1.35; self.key(p, t_ + .12, ox + n[0] * g, oy + n[1] * g, .1)

        if tmpl in ("pullup", "on_ball"):
            dist = rng.uniform(4.2, 6.4); ang = rng.uniform(-.7, .7)
            sp = np.array([bx - s * dist * np.cos(ang), dist * np.sin(ang)])
            self.hold(t1, t1 + 2.1, h); self.key(h, t1 + 1.0, sp[0] - s * 1.5, sp[1] - .8 * np.sign(ang or 1)); self.key(h, t1 + 2.0, *sp, 0)
            self.key(h, t1 + 3.4, *sp, 0); drift(t1 + 2.0, (h,))
            self.hold(t1 + 2.1, t1 + 2.7, h, "hold")
            shooter, end = h, self.shoot(t1 + 2.7, h, s, made, "jumper", dist)
        elif tmpl == "catch_shoot":
            r2 = next(r for r, p in roles.items() if p is tg) if has_t else int(rng.choice([2, 3]))
            if alone: loose.add(r2)
            sh = roles[r2]; self.hold(t1, t1 + 1.3, h); drift(t1 + 1.1)
            tc = self.passes(t1 + 1.3, h, sh)
            x, y = sh.keys[-1][1:]; self.key(sh, tc + 2.0, x, y, 0); self.hold(tc, tc + .75, sh, "hold")
            dist = float(np.hypot(bx - x, y)); shooter, kind = sh, "set"
            end = self.shoot(tc + .75, sh, s, made, "set", dist)
        elif tmpl == "drive":
            self.hold(t1, t1 + 2.1, h); side = rng.choice([-1, 1])
            self.key(h, t1 + 1.0, bx - s * 5.2, side * 2.4, .1); self.key(h, t1 + 2.25, bx - s * 1.15, side * .75, 0); self.key(h, t1 + 3.0, bx - s * .2, side * .9, 0)
            drift(t1 + 1.8, (h, man[1]) if beat else (h, )); self.hold(t1 + 2.1, t1 + 2.45, h, "hold")
            if beat:
                for t_, *q in h.keys[-3:]: self.key(man[1], t_ + .1, q[0] - s * 1.2, q[1] + .5, .05)
            shooter, kind, dist = h, "layup", 1.2; end = self.shoot(t1 + 2.45, h, s, made, "layup", 1.2)
        elif tmpl == "drive_kick":
            self.hold(t1, t1 + 1.7, h); self.key(h, t1 + 1.6, bx - s * 3.4, rng.choice([-1, 1]) * 1.6, .1); self.key(h, t1 + 2.6, bx - s * 3.1, 1.2, .1)
            sh = roles[int(rng.choice([2, 3]))]; drift(t1 + 1.3, (h, ))
            tc = self.passes(t1 + 1.7, h, sh); x, y = sh.keys[-1][1:]; self.key(sh, tc + 2., x, y, 0); self.hold(tc, tc + .7, sh, "hold")
            shooter, dist = sh, float(np.hypot(bx - x, y)); end = self.shoot(tc + .7, sh, s, made, "set", dist)
        elif tmpl in ("cut", "stand", "help"):
            r2 = next((r for r, p in roles.items() if p is tg), 2)
            wing = roles[3 if r2 == 2 else 2]
            self.hold(t1, t1 + 1.6, h)
            if tmpl == "cut" and has_t:
                sgn = np.sign(pos(r2)[1]); self.key(tg, t1 + .9, bx - s * 2.2, sgn * 1.4, .1); self.key(tg, t1 + 2.3, bx - s * 1.4, -sgn * 5.2, .1)
                self.ev("cut", t1 + .3, tg); drift(t1 + 1.4, (tg,))
            elif tmpl == "stand" and has_t:
                x, y = tg.keys[-1][1:]; self.key(tg, t1 + 3.6, x, y, .02); drift(t1 + 1.4, (tg,))
                self.ev("offball_static", t1, tg, t_end=round(t1 + 3.4, 3))
            else:
                drift(t1 + 1.4)
            tc = self.passes(t1 + 1.6, h, wing); x, y = wing.keys[-1][1:]; self.key(wing, tc + 2., x, y, 0); self.hold(tc, tc + .8, wing, "hold")
            shooter, dist = wing, float(np.hypot(bx - x, y)); end = self.shoot(tc + .8, wing, s, made, "set", dist)
        elif tmpl in ("strip", "pick"):
            # Turnovers: the on-ball defender takes the dribble, or a wing defender jumps the passing lane.
            if tmpl == "strip":
                th = man[1]; self.hold(t1, t1 + 1.3, h); tl, d = t1 + 1.3, .3
                x, y = pos(1); self.key(h, t1 + 1.2, x + s * .6, y, .1); self.key(th, tl, x + s * 1.0, y + .35, 0); drift(t1 + 1.1, (h, th))
            else:
                r2 = int(rng.choice([2, 3])); th = man[r2]; self.hold(t1, t1 + 1.4, h); tl, d = t1 + 1.4, .45; drift(t1 + 1.1, (th,))
                a, b = np.array(h.keys[-1][1:]), np.array(roles[r2].keys[-1][1:]); self.key(th, tl + d, *(a + (b - a) * .62), 0)
                h.acts.append((tl, "PASS", 0, .3, .25, th.pid)); self.ev("pass", tl, h, to=th.pid, t_catch=round(tl + d, 3), stolen=True)
            self.ball.append((tl, tl + d, "pass", h.pid, th.pid)); self.ev("steal", tl + d, th, frm=h.pid, kind=tmpl)
            bxy = np.array(th.keys[-1][1:]); self.key(th, tl + d + .9, bxy[0] - s * 1.6, bxy[1], .1)
            self.hold(tl + d, tl + d + 1.0, th, "hold"); end = tl + d
            self.t = end + 1.0; self._reb = th
            for r, q in man.items(): self.players[q.pid].guard.append((t0 + 2.6, end, roles[r].pid))
            for p in O + D: self.ev("on_court", t0, p, t_end=round(self.t, 3), offense=p in O)
            return
        # Contest, rebound, outlet
        reb = man[int(rng.choice([4, 5]))]
        self.key(reb, end + .25, bx - s * 1.3, rng.uniform(-1, 1), .1); self.key(reb, end + .9, bx - s * 1.5, rng.uniform(-1, 1), .1)
        self.ball.append((end, end + .85, "loose", reb.pid, s, made))
        self.ev("rebound" if not made else "inbound", end + .85, reb)
        for r, p in {**roles, **{k + 10: v for k, v in man.items()}}.items():
            if p not in (reb, shooter): self.key(p, end + .6, *(np.array(p.keys[-1][1:]) + rng.normal(0, .5, 2)), 0)
        self.hold(end + .85, end + 1.15, reb, "hold")
        self.t = end + 1.15
        self._reb = reb
        for r, d in man.items():
            self.players[d.pid].guard.append((t0 + 2.6, end + .3, roles[r].pid))
        for p in O + D:
            self.ev("on_court", t0, p, t_end=round(self.t, 3), offense=p in O)

    def outlet(self):
        """Rebounder finds the next ball handler so possessions chain continuously."""
        nxt = self.roles[1]
        if nxt is not self._reb:
            self.key(nxt, self.t + .5, *(np.array(self._reb.keys[-1][1:]) + [-np.sign(self._reb.keys[-1][1]) * 3.2, self.rng.uniform(-2, 2)]), .1)
            self.t = self.passes(self.t, self._reb, nxt)


class Game:
    def __init__(self, script: Script, clips: dict, bodies: dict, dur: float):
        self.s, self.clips, self.bodies, self.dur = script, clips, bodies, dur
        self.ts = np.arange(0, dur + 1, DT)
        self.pos, self.head, self.speed, self.phase = {}, {}, {}, {}
        for p in script.players.values():
            k = sorted(p.keys) or [(0, 0, 0)]
            # enforce strictly increasing keys
            kk = [k[0]]
            for a in k[1:]:
                if a[0] > kk[-1][0] + .05: kk.append(a)
            a = np.array(kk)
            xy = np.stack([np.interp(self.ts, a[:, 0], a[:, i]) for i in (1, 2)], 1)
            xy = gaussian_filter1d(xy, .16 / DT, axis=0)
            self.pos[p.pid] = xy
            v = np.gradient(xy, DT, axis=0); self.speed[p.pid] = gaussian_filter1d(np.linalg.norm(v, axis=1), .1 / DT)
            self.head[p.pid] = np.arctan2(v[:, 0], -v[:, 1])
            self.phase[p.pid] = np.cumsum(self.speed[p.pid]) * DT
        self._ballxy = np.array([self._ball_anchor(t) for t in self.ts[::6]])
        for p in script.players.values():
            self.head[p.pid] = self._heading(p)

    def i(self, t): return min(len(self.ts) - 1, max(0, int(round(t / DT))))

    def _ball_anchor(self, t):
        for seg in self.s.ball:
            if seg[0] <= t < seg[1]:
                if seg[2] in ("dribble", "hold"): return self.pos[seg[3]][self.i(t)]
                if seg[2] == "pass":
                    u = (t - seg[0]) / (seg[1] - seg[0]); return self.pos[seg[3]][self.i(t)] * (1 - u) + self.pos[seg[4]][self.i(t)] * u
                return rim(seg[4])[:2]
        return np.zeros(2)

    def _heading(self, p):
        """Face travel direction when running; face ball / man / rim when slow or acting."""
        v = np.stack([np.sin(self.head[p.pid]), -np.cos(self.head[p.pid])], 1)
        ball = np.stack([np.interp(self.ts, self.ts[::6], self._ballxy[:, k]) for k in (0, 1)], 1)
        xy = self.pos[p.pid]
        to = ball - xy
        far = np.linalg.norm(to, axis=1) > .5
        to[~far] = v[~far]
        for seg in self.s.ball:
            if seg[2] in ("dribble", "hold") and seg[3] == p.pid:
                a, b = self.i(seg[0]), self.i(seg[1]); r = rim(self.s.dir[p.team])[:2]; to[a:b] = r - xy[a:b]
        for a, b, g in p.guard:
            a, b = self.i(a), self.i(b); to[a:b] = self.pos[g][a:b] - xy[a:b]
        to = to / (np.linalg.norm(to, axis=1, keepdims=True) + 1e-9)
        w = np.clip((self.speed[p.pid] - 1.8) / 1.4, 0, 1)
        for a, b, _ in p.guard: w[self.i(a):self.i(b)] *= .35
        for t, _, _, pre, post, face in p.acts:
            a, b = self.i(t - pre), self.i(t + post)
            dst = rim(face[1])[:2] if isinstance(face, tuple) else self.pos[face][a:b]
            d = dst - xy[a:b]; to[a:b] = d / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-9); w[a:b] = 0
        m = gaussian_filter1d(v * w[:, None] + to * (1 - w[:, None]), .13 / DT, axis=0)
        return np.arctan2(m[:, 0], -m[:, 1])

    # ------------------------------------------------------------ pose blending
    def _clip(self, name, t, loop=True):
        c = self.clips[name]
        if loop:
            n = c.dur - .15; t = t % n
            q = self._samp(c, t)
            if t < .15: q = self._mix([(q, t / .15), (self._samp(c, t + n), 1 - t / .15)])
            return q, float(np.interp(t * c.fps, np.arange(len(c.hip)), c.hip))
        t = min(max(t, 0), c.dur)
        return self._samp(c, t), float(np.interp(t * c.fps, np.arange(len(c.hip)), c.hip))

    @staticmethod
    def _samp(c, t):
        f = min(t * c.fps, len(c.q) - 1.001); i = int(f); u = f - i
        q = c.q[i] * (1 - u) + c.q[i + 1] * u
        return q / np.linalg.norm(q, axis=-1, keepdims=True)

    @staticmethod
    def _mix(items):
        ref = items[int(np.argmax([w for _, w in items]))][0]; acc = np.zeros_like(ref)
        for q, w in items:
            s = np.where((q * ref).sum(-1, keepdims=True) < 0, -1, 1); acc += q * s * w
        return acc / (np.linalg.norm(acc, axis=-1, keepdims=True) + 1e-9)

    def has_ball(self, pid, t):
        for seg in self.s.ball:
            if seg[0] <= t < seg[1] and seg[2] in ("dribble", "hold") and seg[3] == pid: return seg[2]
        return None

    def pose(self, p: Player, t: float):
        from human import IDX
        i = self.i(t); sp = self.speed[p.pid][i]; ph = self.phase[p.pid][i] + p.pid * 1.37
        hb = self.has_ball(p.pid, t)
        guard = any(a <= t < b for a, b, _ in p.guard)
        run, walk = np.clip((sp - 1.7) / 1.2, 0, 1), np.clip((sp - .25) / .6, 0, 1)
        items = []
        idle = self._clip("SLIDE", t * .25 + p.pid, True) if guard else self._clip("IDLE", t * .3 + p.pid * .7)
        mv = self._clip("DRIB", ph / 1.9 + .01 * p.pid) if hb == "dribble" else (self._clip("SLIDE", ph / 1.6) if guard and sp < 2.6 else self._clip("WALK", ph / 1.35))
        rn = self._clip("DRIB", ph / 2.6) if hb == "dribble" else self._clip("RUN", ph / 3.9)
        if hb == "dribble": idle = self._clip("DRIB0", t)
        for (q, h), w in ((idle, 1 - walk), (mv, walk * (1 - run)), (rn, walk * run)):
            if w > .01: items.append((q, w, h))
        q = self._mix([(a, w) for a, w, _ in items]); hip = sum(w * h for _, w, h in items) / sum(w for _, w, _ in items)
        lift = 0.
        if hb == "hold":
            q = q.copy(); self._arms(q, IDX, 62, .75, 1)
        for te, clip, ref, pre, post, _ in p.acts:
            if te - pre <= t <= te + post:
                w = min(1, (t - te + pre) / .22, (te + post - t) / .22)
                if clip == "PASS":
                    q = q.copy(); self._arms(q, IDX, 84, .95, w)
                else:
                    a, h = self._clip(clip, ref + (t - te), False)
                    q = self._mix([(q, 1 - w), (a, w)]); hip = hip * (1 - w) + h * w
                    lift = max(0., (h - 1.06)) * w * .9
        return q, hip, lift

    @staticmethod
    def _arms(q, IDX, yaw, drop, w):
        """Both arms forward: a chest pass / held-ball pose."""
        for side, sg in (("Left", -1), ("Right", 1)):
            up = R.from_euler("ZY", [-sg * (-35) * (1 - drop) - sg * -22, sg * yaw], degrees=True).as_quat()
            for n, k in ((f"{side}Arm", 1.), (f"{side}ForeArm", 1.), (f"{side}Hand", 1.)):
                a = q[IDX[n]]; b = up if (a @ up) >= 0 else -up
                m = a * (1 - w * k) + b * w * k; q[IDX[n]] = m / np.linalg.norm(m)

    def ball_pos(self, t, hands):
        """Ball centre at time t. `hands(pid, t)` gives (left, right) hand positions."""
        seg = next((s for s in self.s.ball if s[0] <= t < s[1]), None)
        if seg is None: return None
        u = (t - seg[0]) / (seg[1] - seg[0]); k = seg[2]
        fwd = lambda pid: np.array([np.sin(self.head[pid][self.i(t)]), -np.cos(self.head[pid][self.i(t)]), 0])
        def held(pid, tt):
            l, r = hands(pid, tt); return (l + r) / 2 + fwd(pid) * .12
        if k == "hold": return held(seg[3], t)
        if k == "dribble":
            l, r = hands(seg[3], t); top = max(.55, r[2] - .12); c = abs(np.cos(np.pi * (t - seg[0]) / .62))
            b = r + fwd(seg[3]) * .14; b[2] = .12 + (top - .12) * (c if c > 0 else 0) ** .8
            return b
        if k == "pass":
            a, b = held(seg[3], seg[0]), held(seg[4], seg[1]); p = a * (1 - u) + b * u; p[2] += 4 * .28 * u * (1 - u); return p
        if k == "shot":
            a = held(seg[3], seg[0]); a[2] += .12; b = rim(seg[4]) + [seg[6][0], seg[6][1], .05 if not seg[5] else 0.]
            T = seg[1] - seg[0]; tt = t - seg[0]; vz = (b[2] - a[2] + .5 * 9.81 * T * T) / T
            p = a + (b - a) * u; p[2] = a[2] + vz * tt - .5 * 9.81 * tt * tt; return p
        if k == "loose":
            r0 = rim(seg[4]); e = held(seg[3], seg[1]); T = seg[1] - seg[0]; tt = t - seg[0]
            prev = next(s for s in self.s.ball if s[2] == "shot" and abs(s[1] - seg[0]) < 1e-6)
            if seg[5]:
                if tt < .45: return r0 + [0, 0, -2.2 * tt - .5 * 9.81 * tt * tt * .8]
                v = (tt - .45) / (T - .45); q = r0 + [0, 0, -2.2 * .45 - .5 * 9.81 * .45 ** 2 * .8]; return q * (1 - v) + e * v
            a = r0 + [prev[6][0], prev[6][1], .1]; vz = (e[2] - a[2] + .5 * 9.81 * T * T) / T
            p = a + (e - a) * u; p[2] = a[2] + vz * tt - .5 * 9.81 * tt * tt; return p
