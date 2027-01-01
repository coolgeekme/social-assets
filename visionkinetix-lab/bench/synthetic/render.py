"""Render a scripted synthetic basketball game to H.264 + ground-truth JSON.

  python render.py --preset follow --seed 11 --possessions 8 --out out/follow11
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("NUMBA_NUM_THREADS", "1")
sys.path.insert(0, str(Path(__file__).parent))
import cv2
import numpy as np

import raster as rs
from game import L, RIM_H, RIM_R, RIM_X, WID, Game, Player, Script, rim
from human import (BAND_L, BAND_R, HAIR, IDX, JERSEY, SHOE, SHORTS, SKIN, SLEEVE_L, SLEEVE_R, SOCK, Body, load_bvh)

SKINS = [(120, 160, 205), (70, 105, 160), (45, 65, 105), (95, 135, 190), (55, 80, 130)]
TEAMS = {"A": dict(base=(238, 238, 238), num=(110, 30, 20), name="HAWKS"), "B": dict(base=(40, 32, 176), num=(245, 245, 245), name="RIVERS")}
TEAMS_ALT = {"A": dict(base=(150, 78, 22), num=(70, 215, 255), name="STORM"), "B": dict(base=(36, 36, 36), num=(235, 235, 235), name="COBRAS")}


def font(px):
    from PIL import ImageFont
    import matplotlib
    return ImageFont.truetype(str(Path(matplotlib.__file__).parent / "mpl-data/fonts/ttf/DejaVuSans-Bold.ttf"), px)


def jersey(team, number, back):
    from PIL import Image, ImageDraw
    c = TEAMS[team]; im = Image.new("RGB", (256, 256), c["base"][::-1]); d = ImageDraw.Draw(im)
    size = 138 if back else 104
    d.text((128, 128 if back else 150), str(number), font=font(size), fill=c["num"][::-1], anchor="mm")
    d.text((128, 40 if back else 72), c["name"] if not back else "", font=font(34), fill=c["num"][::-1], anchor="mm")
    d.rectangle([0, 0, 9, 255], fill=c["num"][::-1]); d.rectangle([246, 0, 255, 255], fill=c["num"][::-1])
    return np.array(im)[:, :, ::-1].astype(np.float32)


def floor_tex(rng):
    P = rs.FLOOR_PPM; W, H = int(rs.FLOOR_X * 2 * P), int(rs.FLOOR_Y * 2 * P)
    base = np.zeros((H, W, 3), np.float32); base[:] = (105, 160, 205)
    planks = rng.normal(0, 9, (H // 6 + 1, W // 60 + 1)); base += cv2.resize(planks.astype(np.float32), (W, H), interpolation=cv2.INTER_NEAREST)[..., None]
    base = np.ascontiguousarray(base + rng.normal(0, 3, (H, W, 1)).astype(np.float32))
    u = lambda x, y: (int((x + rs.FLOOR_X) * P), int((rs.FLOOR_Y - y) * P))
    ln = (250, 250, 250); th = 3
    for s in (-1, 1):
        cv2.rectangle(base, u(s * L / 2, 1.83), u(s * (L / 2 - 5.79), -1.83), (60, 50, 170), -1); cv2.rectangle(base, u(s * L / 2, 1.83), u(s * (L / 2 - 5.79), -1.83), ln, th)
        cv2.circle(base, u(s * (L / 2 - 5.79), 0), int(1.83 * P), ln, th)
        cv2.ellipse(base, u(s * RIM_X, 0), (int(6.02 * P), ) * 2, 90 if s > 0 else -90, 0, 180, ln, th)
    cv2.rectangle(base, u(-L / 2, WID / 2), u(L / 2, -WID / 2), ln, 5); cv2.line(base, u(0, WID / 2), u(0, -WID / 2), ln, th); cv2.circle(base, u(0, 0), int(1.83 * P), ln, th)
    return cv2.GaussianBlur(base, (3, 3), 0).clip(0, 255)


def wall_tex(rng, crowd):
    W, H = 1440, int(rs.WALL_H * 40); t = np.zeros((H, W, 3), np.float32); t[:] = (176, 186, 190); t += rng.normal(0, 2, (H, W, 1))
    for y in range(0, H, 20): t[y] *= .92
    t[H - 60:] = (70, 60, 52)
    if crowd:
        for row in range(5):  # bleacher rows of blurred spectators
            y = H - 62 - row * 26; t[y - 2:y + 4] = (90, 110, 130)
            for x in range(8, W, 15):
                if rng.random() < .55:
                    cv2.ellipse(t, (x + int(rng.integers(-3, 3)), y - 9), (6, 10), 0, 0, 360, tuple(float(v) for v in rng.integers(30, 220, 3)), -1)
                    cv2.circle(t, (x, y - 21), 4, tuple(float(v) for v in SKINS[rng.integers(5)]), -1)
        cv2.rectangle(t, (600, 30), (860, 110), (40, 30, 30), -1); u8 = t.clip(0, 255).astype(np.uint8); cv2.putText(u8, "HOME 38  AWAY 35", (612, 80), 0, .75, (60, 200, 255), 2); t = u8.astype(np.float32)
    return cv2.GaussianBlur(t, (3, 3), 0).clip(0, 255)


def cast(rng, target_number):
    shoes = [(240, 240, 240), (30, 30, 30), (40, 40, 220), (210, 120, 30), (60, 220, 90)]
    a = [target_number, 12, 32, 5, 11, 24]; b = [3, 10, 21, 33, 44, 15]
    a = [n if n != target_number or i == 0 else 41 for i, n in enumerate(a)]
    ps, pid = {}, 1
    for team, nums in (("A", a), ("B", b)):
        for k, n in enumerate(nums):
            tgt = team == "A" and k == 0
            ps[pid] = Player(pid, team, n, 1.88 if tgt else float(rng.uniform(1.78, 2.03)), SKINS[1] if tgt else SKINS[rng.integers(5)],
                             (20, 22, 28) if rng.random() < .8 else (50, 90, 140), shoes[4] if tgt else shoes[rng.integers(4)],
                             sleeve="right" if tgt else (str(rng.choice(["left", "right"])) if rng.random() < .15 else None),
                             wristband="left" if tgt else None)
            pid += 1
    return ps


def build(preset, seed, n_poss, target_number=23):
    rng = np.random.default_rng(seed)
    s = Script(seed, 1); s.players = cast(rng, target_number)
    tm = ["catch_shoot", "on_ball", "drive", "help", "pullup", "on_ball", "stand", "help", "cut", "on_ball", "drive_kick", "help", "pullup", "on_ball", "drive", "on_ball", "catch_shoot", "help"]
    if preset == "turnovers": tm = ["strip", "on_ball", "pick", "strip", "drive_kick", "pick", "strip", "help", "pick", "on_ball"]
    if preset == "mistakes": tm = ["blow_by", "open_catch", "on_ball", "blow_by", "open_pullup", "strip", "blow_by", "open_catch", "blow_by", "open_pullup"]
    made = [bool(rng.random() < .5) for _ in range(n_poss)]
    sub_at = {4: "out", 6: "in"} if n_poss >= 8 else {}
    for p in s.players.values():
        bench = p.pid in (6, 12)
        for g in range(2): p.keys.append((0. + g * .01, float(rng.uniform(-3, 3)) if not bench else -2. + p.pid * .3, float(rng.uniform(-3, 3)) if not bench else 9.6))
        if bench: p.bench.append((-1, 1e9))
    s.plan("A", tm[0])
    for k in range(n_poss):
        off = "A" if k % 2 == 0 else "B"
        t = s.t
        if sub_at.get(k) == "out":
            tg, sb = s.players[1], s.players[6]
            tg.bench.append((t - .01, 1e9)); sb.bench = [(-1, t - .01)]
            s.key(tg, t, *tg.keys[-1][1:], 0); s.key(tg, t + 4, -1., 9.5, 0); s.key(sb, t, -.2, 9.6, 0); s.ev("sub_out", t, tg)
        if sub_at.get(k) == "in":
            tg, sb = s.players[1], s.players[6]
            tg.bench[-1] = (tg.bench[-1][0], t - .01); sb.bench.append((t - .01, 1e9))
            s.key(tg, t, -1, 9.5, 0); s.key(sb, t, *sb.keys[-1][1:], 0); s.key(sb, t + 4, -.2, 9.6, 0); s.ev("sub_in", t, tg)
        if preset == "cuts" and k in (2, 5): s.cuts.append((t + 2.4, "corner+" if s.dir[off] > 0 else "corner-"))
        if preset == "cuts" and k in (3, 6): s.cuts.append((t, "side"))
        s.possession(off, tm[k % len(tm)], made[k])
        sub = sub_at.get(k + 1) if k % 2 else None          # the athlete's team has the ball on even possessions
        s.plan("B" if off == "A" else "A", tm[(k + 1) % len(tm)], *{"out": ((1,), (6,)), "in": ((6,), (1,))}.get(sub, ((), ()))); s.outlet()
    return s


class Renderer:
    def __init__(self, a):
        global TEAMS
        if a["seed"] % 2 == 0: TEAMS = TEAMS_ALT
        self.a = a; rng = np.random.default_rng(a["seed"] + 999)
        self.s = build(a["preset"], a["seed"], a["possessions"]); D = Path(a["mocap"])
        C = lambda f, **k: load_bvh(D / f"{f}.bvh", **k)
        clips = {"RUN": C("009/09_01"), "WALK": C("006/06_01"), "DRIB": C("006/06_02", t0=.6), "DRIB0": C("006/06_13", t0=2, t1=9), "SLIDE": C("102/102_27"),
                 "IDLE": C("124/124_04", t0=.3, t1=1.6), "JUMP": C("124/124_05"), "SHOOT": C("006/06_15"), "LAYUP": C("124/124_06")}
        self.dur = self.s.t + .6
        tp = clips["RUN"].tpose_dir; self.bodies = {p.pid: Body(Path(a["mh"]), tp, p.height, ["caucasian-male-young", "african-male-young"][p.pid % 2], 1.1) for p in self.s.players.values()}
        self.g = Game(self.s, clips, self.bodies, self.dur)
        self.floor, self.wall, self.side = floor_tex(rng), wall_tex(rng, True), wall_tex(rng, False)
        self.tex = np.stack([jersey(p.team, p.number, b) for p in self.s.players.values() for b in (False, True)])
        self.W, self.H = a["w"], a["h"]; self.SS = 1.5
        bx = np.interp(self.g.ts, self.g.ts[::6], self.g._ballxy[:, 0])
        from scipy.ndimage import gaussian_filter1d
        self.camx = gaussian_filter1d(bx, .9 / (1 / 60)).clip(-7.2, 7.2)
        self._hoops()

    def _hoops(self):
        V, F, Cc = [], [], []
        def add(v, f, c): F.append(np.array(f) + sum(len(x) for x in V)); V.append(np.array(v, float)); Cc.append(np.repeat(np.array([c], float), len(f), 0))
        def box(c, h, col):
            v = [[c[0] + x * h[0], c[1] + y * h[1], c[2] + z * h[2]] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
            add(v, [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]], col)
        for s in (-1, 1):
            X = s * (RIM_X + RIM_R + .15)
            box([X, 0, 3.43], [.02, .91, .53], (232, 232, 232))
            for dy in (-.3, .3): box([X - s * .025, dy, 3.28], [.006, .025, .225], (40, 40, 200))
            for dz in (3.06, 3.5): box([X - s * .025, 0, dz], [.006, .3, .025], (40, 40, 200))
            box([X + s * .8, 0, 3.4], [.8, .05, .05], (70, 70, 70)); box([X + s * 1.55, 0, 1.7], [.09, .09, 1.7], (70, 70, 70))
            a = np.linspace(0, 2 * np.pi, 33)[:-1]; c0 = np.array([s * RIM_X, 0, RIM_H]); rr = .016
            ring = [c0 + [(RIM_R + rr * np.cos(b)) * np.cos(t), (RIM_R + rr * np.cos(b)) * np.sin(t), rr * np.sin(b)] for t in a for b in np.linspace(0, 2 * np.pi, 7)[:-1]]
            f = [[i * 6 + j, ((i + 1) % 32) * 6 + j, i * 6 + (j + 1) % 6] for i in range(32) for j in range(6)] + [[((i + 1) % 32) * 6 + j, ((i + 1) % 32) * 6 + (j + 1) % 6, i * 6 + (j + 1) % 6] for i in range(32) for j in range(6)]
            add(ring, f, (30, 80, 235))
            for k in range(14):  # net strands
                for sg in (-1, 1):
                    t0 = 2 * np.pi * k / 14; p, q = [], []
                    for n in range(5):
                        r = RIM_R * (1 - .42 * n / 4); th = t0 + sg * n * .22; z = RIM_H - .1 * n
                        p.append(c0 * [1, 1, 0] + [r * np.cos(th), r * np.sin(th), z]); q.append(c0 * [1, 1, 0] + [r * np.cos(th + .05), r * np.sin(th + .05), z])
                    add(p + q, [x for n in range(4) for x in ([n, n + 1, n + 5], [n + 1, n + 6, n + 5])], (235, 235, 235))
        self.hv, self.hf, self.hc = np.concatenate(V), np.concatenate(F), np.concatenate(Cc)

    def camera(self, t):
        mode = [m for a, m in self.s.cuts if a <= t][-1]; w, h = int(self.W * self.SS), int(self.H * self.SS); k = w / 1280
        if self.a["preset"] == "wide": return mode, rs.Camera([0, -13.4, 5.6], [0, 1.2, .6], 700 * k, w, h)
        if mode.startswith("corner"):
            s = 1 if mode[-1] == "+" else -1; return mode, rs.Camera([s * 1.5, -11.5, 3.6], [s * 9.5, 1., 1.5], 1020 * k, w, h)
        x = self.camx[self.g.i(t)]; return mode, rs.Camera([x * .25, -13.4, 5.2], [x, .2, 1.45], 1130 * k, w, h)

    def frame(self, n, fps):
        t = n / fps; mode, cam = self.camera(t); w, h = int(self.W * self.SS), int(self.H * self.SS)
        out = np.zeros((h, w, 3), np.float32); zb = np.zeros((h, w), np.float32); ib = np.zeros((h, w), np.int32)
        sun = np.array([.25, -.35, .9]); sun /= np.linalg.norm(sun)
        Vs, Ns, parts, gt = [], [], {}, []
        for p in self.s.players.values():
            q, hip, lift = self.g.pose(p, t); V, N, P = self.bodies[p.pid].pose(q, hip, self.g.pos[p.pid][self.g.i(t)], self.g.head[p.pid][self.g.i(t)], lift)
            Vs.append(V); Ns.append(N); parts[p.pid] = P
        sh = np.array([[*P[0][:2], .42, .42] for P in parts.values()])
        rs.background(out, zb, cam.K, cam.R, cam.C, self.floor, self.wall, self.side, sh)
        def draw(V, N, F, col, tid, uv, pid):
            x, y, z = cam.project(V); s = .58 + .46 * np.clip(N @ sun, 0, 1) + .08 * N[:, 2]
            rs.triangles(out, zb, ib, x.astype(np.float32), y.astype(np.float32), z.astype(np.float32), F, s.astype(np.float32), uv.astype(np.float32), col.astype(np.float32), tid, np.full(len(F), pid, np.int32), self.tex); return x, y, z
        draw(self.hv, np.tile([0, -.3, .9], (len(self.hv), 1)), self.hf, self.hc, np.full(len(self.hf), -1), np.zeros((len(self.hv), 2)), 1000)
        for k, p in enumerate(self.s.players.values()):
            b = self.bodies[p.pid]; c = TEAMS[p.team]; pal = np.tile(np.array(p.skin, float), (10, 1))
            pal[HAIR] = p.hair; pal[JERSEY] = pal[SHORTS] = c["base"]; pal[SHOE] = p.shoe; pal[SOCK] = (235, 235, 235)
            if p.sleeve: pal[SLEEVE_L if p.sleeve == "left" else SLEEVE_R] = (25, 25, 25)
            if p.wristband: pal[BAND_L if p.wristband == "left" else BAND_R] = (60, 220, 90)
            else: pal[BAND_L], pal[BAND_R] = pal[SLEEVE_L], pal[SLEEVE_R]
            if not hasattr(b, "dec"):
                front = b.n[b.tris[:, 0], 2] > 0; isj = b.fmat == JERSEY; b.dec = np.where(isj, np.where(front, 0, 1), -1); uvb = b.uv.copy(); uvb[:, 0] = 1 - uvb[:, 0]; fr = b.n[:, 2] > 0; b.uvx = np.where(fr[:, None], b.uv, uvb)
            x, y, z = draw(Vs[k], Ns[k], b.tris, pal[b.fmat], np.where(b.dec >= 0, k * 2 + b.dec, -1), b.uvx, p.pid)
            x, y = x / self.SS, y / self.SS
            box = [x.min(), y.min(), x.max(), y.max()]; cl = [max(0, box[0]), max(0, box[1]), min(self.W, box[2]), min(self.H, box[3])]
            if cl[2] > cl[0] + 2 and cl[3] > cl[1] + 2 and z.min() > .3:
                J = parts[p.pid]; jx, jy, _ = cam.project(J)
                gt.append(dict(pid=p.pid, box=[round(float(v), 1) for v in cl], infrm=round(float((cl[2] - cl[0]) * (cl[3] - cl[1]) / ((box[2] - box[0]) * (box[3] - box[1]))), 3), _n=len(b.tris),
                               wr=[round(float(v) / self.SS, 1) for j in ("LeftHand", "RightHand") for v in (jx[IDX[j]], jy[IDX[j]])], bench=any(u <= t < v for u, v in p.bench)))
        vis = np.bincount(ib.ravel(), minlength=1001)
        for g_ in gt:
            # Visible fraction relative to the silhouette area the same body has when nothing is in front.
            bx = g_["box"]; g_["vis"] = round(min(1., vis[g_["pid"]] / (self.SS ** 2 * (bx[2] - bx[0]) * (bx[3] - bx[1]) * .42 + 1)), 2); del g_["_n"]
        cache = {}
        def hands(pid, tt):
            k = (pid, round(tt, 3))
            if k not in cache:
                p = self.s.players[pid]; q, hp, lf = self.g.pose(p, tt); i = self.g.i(tt)
                from human import NAMES, PARENT
                from scipy.spatial.transform import Rotation as R
                b = self.bodies[pid]; G = (R.from_euler("Y", self.g.head[pid][i]) * R.from_quat(q) * R.from_quat(b.al_q)).as_matrix(); P = np.zeros((len(NAMES), 3)); P[0] = [0, b.hip_h * hp + lf, 0]
                for j in range(1, len(NAMES)): P[j] = P[PARENT[j]] + G[PARENT[j]] @ (b.piv[j] - b.piv[PARENT[j]])
                out_ = []
                for sd in ("Left", "Right"):
                    e, wv = P[IDX[f"{sd}ForeArm"]], P[IDX[f"{sd}Hand"]]; m = wv + (wv - e) * .32; out_.append(np.array([m[0], -m[2], m[1]]) + [*self.g.pos[pid][i], 0])
                cache[k] = out_
            return [a.copy() for a in cache[k]]
        ball = None; acc = np.zeros((h, w), np.float32); shade = np.zeros((h, w), np.float32); M = 4
        for m in range(M):
            bp = self.g.ball_pos(t + (m - M / 2) * (1 / 120) / M, hands)
            if bp is None: continue
            x, y, z = (float(v) for v in cam.project(bp)); r = cam.K[0] * .121 / z
            if m == M // 2: ball = [round(x / self.SS, 1), round(y / self.SS, 1), round(r / self.SS, 2)]
            x0, x1, y0, y1 = int(max(0, x - r - 1)), int(min(w, x + r + 2)), int(max(0, y - r - 1)), int(min(h, y + r + 2))
            if x1 <= x0 or y1 <= y0: continue
            jj, ii = np.mgrid[y0:y1, x0:x1]; u, v = (ii + .5 - x) / r, (jj + .5 - y) / r; d = u * u + v * v
            ok = (d < 1) & (z - .12 * np.sqrt(np.clip(1 - d, 0, 1)) < zb[y0:y1, x0:x1]); acc[y0:y1, x0:x1] += ok
            sm = (np.abs(u) < .06) | (np.abs(v) < .06) | (np.abs(np.abs(u) - .62 - .25 * v * v) < .05); shade[y0:y1, x0:x1] += ok * (.62 + .45 * np.clip(-v * .8 + .3, 0, 1)) * np.where(sm, .35, 1)
        m = acc > 0; al = (acc / M)[m][:, None]; out[m] = out[m] * (1 - al) + np.array([38, 98, 214]) * (shade[m] / acc[m])[:, None] * al
        bvis = float(m.sum() / (np.pi * (ball[2] * self.SS) ** 2 + 1)) if ball else 0
        img = cv2.resize(out, (self.W, self.H), interpolation=cv2.INTER_AREA)
        rng = np.random.default_rng(n); img = cv2.GaussianBlur(img, (0, 0), .55) + rng.normal(0, 2.4, img.shape)
        hoops = []
        for s in (-1, 1):
            a = np.linspace(0, 2 * np.pi, 16); rp = np.stack([s * RIM_X + RIM_R * np.cos(a), RIM_R * np.sin(a), np.full(16, RIM_H)], 1); x, y, z = cam.project(rp)
            if (z > .3).all(): hoops.append(dict(side=s, box=[round(float(v) / self.SS, 1) for v in (x.min(), y.min(), x.max(), y.max())]))
        return img.clip(0, 255).astype(np.uint8), dict(f=n, t=round(t, 4), cam=mode, players=gt, ball=dict(xyr=ball, vis=round(min(1, bvis), 2)) if ball else None, hoops=[q for q in hoops if 0 < q["box"][0] < self.W and 0 < q["box"][1] < self.H])


def enc(path, w, h, fps, crf):
    return subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)


def work(j):
    a, k, lo, hi = j; r = Renderer(a); p = enc(f"{a['out']}.part{k}.mp4", a["w"], a["h"], a["fps"], 14); gt = []
    for n in range(lo, hi):
        img, g = r.frame(n, a["fps"]); p.stdin.write(img.tobytes()); gt.append(g)
    p.stdin.close(); p.wait(); return gt


def main():
    ap = argparse.ArgumentParser(); A = ap.add_argument
    cache = Path(os.environ.get("VK_BENCH_CACHE", Path.home() / ".cache/vklab-bench"))
    A("--preset", default="follow", choices=["follow", "wide", "cuts", "turnovers", "mistakes"]); A("--seed", type=int, default=11); A("--possessions", type=int, default=8); A("--fps", type=int, default=30)
    A("--w", type=int, default=1280); A("--h", type=int, default=720); A("--out", required=True); A("--procs", type=int, default=os.cpu_count()); A("--crf", type=int, default=25)
    A("--mh", default=str(cache / "makehuman/makehuman/data")); A("--mocap", default=str(cache / "cmu-mocap/data")); A("--still", type=float, nargs="*")
    a = vars(ap.parse_args()); Path(a["out"]).parent.mkdir(parents=True, exist_ok=True)
    if a["still"] is not None:
        r = Renderer(a); print("dur", r.dur)
        for t in a["still"]: img, g = r.frame(int(t * a["fps"]), a["fps"]); cv2.imwrite(f"{a['out']}_{t}.png", img)
        return
    s = build(a["preset"], a["seed"], a["possessions"]); N = int((s.t + .6) * a["fps"]); P = a["procs"]; e = np.linspace(0, N, P + 1).astype(int)
    with mp.get_context("spawn").Pool(P) as pool: gts = pool.map(work, [(a, k, e[k], e[k + 1]) for k in range(P)])
    Path(a["out"] + ".txt").write_text("".join(f"file '{Path(a['out']).resolve()}.part{k}.mp4'\n" for k in range(P)))
    subprocess.check_call(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", a["out"] + ".txt", "-c:v", "libx264", "-preset", "fast", "-crf", str(a["crf"]), "-pix_fmt", "yuv420p", "-movflags", "+faststart", a["out"] + ".mp4"])
    for k in range(P): os.remove(f"{a['out']}.part{k}.mp4")
    os.remove(a["out"] + ".txt")
    tg = s.players[s.target]
    json.dump(dict(preset=a["preset"], seed=a["seed"], fps=a["fps"], w=a["w"], h=a["h"], duration=N / a["fps"], target=s.target,
                   profile=dict(number=tg.number, team_color="white" if a["seed"] % 2 else "blue", opponent_color="red" if a["seed"] % 2 else "black", shoe_color="green", sleeve="right", wristband="left"),
                   players={p.pid: dict(team=p.team, number=p.number) for p in s.players.values()}, cuts=[c for c in s.cuts if c[0] > 0], events=sorted(s.events, key=lambda e: e["t"]), frames=[f for g in gts for f in g]), open(a["out"] + ".json", "w"))
    print(a["out"], N, "frames")


if __name__ == "__main__":
    main()
