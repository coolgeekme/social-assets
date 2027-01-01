"""Skinned human bodies driven by real basketball motion capture.

Body:   MakeHuman base mesh + default rig weights (CC0 1.0).
Motion: CMU Graphics Lab mocap, BVH conversion by B. Hahne (free for any use).
The CMU skeleton is retargeted by *global* joint rotation: each rigid part takes the mocap
joint's rotation relative to its T-pose, after aligning the mesh's rest limb direction.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

# part -> (parent, [mesh-rig bone prefixes], pivot bone, child part used for limb alignment)
PARTS = {
    "Hips": (None, ["root", "pelvis"], "root", None),
    "LowerBack": ("Hips", ["spine05", "spine04"], "spine05", None),
    "Spine": ("LowerBack", ["spine03"], "spine03", None),
    "Spine1": ("Spine", ["spine02", "spine01", "breast"], "spine02", None),
    "Neck": ("Spine1", ["neck"], "neck01", None),
    "Head": ("Neck", ["head", "jaw", "tongue", "eye", "oris", "levator", "risorius", "temporalis",
                      "orbicularis", "special", "oculi"], "head", None),
}
for s, n in (("L", "Left"), ("R", "Right")):
    PARTS |= {
        f"{n}Shoulder": ("Spine1", [f"clavicle.{s}", f"shoulder01.{s}"], f"clavicle.{s}", None),
        f"{n}Arm": (f"{n}Shoulder", [f"upperarm01.{s}", f"upperarm02.{s}"], f"upperarm01.{s}", f"{n}ForeArm"),
        f"{n}ForeArm": (f"{n}Arm", [f"lowerarm01.{s}", f"lowerarm02.{s}"], f"lowerarm01.{s}", f"{n}Hand"),
        f"{n}Hand": (f"{n}ForeArm", [f"wrist.{s}", "finger", "metacarpal"], f"wrist.{s}", None),
        f"{n}UpLeg": ("Hips", [f"upperleg01.{s}", f"upperleg02.{s}"], f"upperleg01.{s}", f"{n}Leg"),
        f"{n}Leg": (f"{n}UpLeg", [f"lowerleg01.{s}", f"lowerleg02.{s}"], f"lowerleg01.{s}", f"{n}Foot"),
        f"{n}Foot": (f"{n}Leg", [f"foot.{s}"], f"foot.{s}", None),
        f"{n}ToeBase": (f"{n}Foot", ["toe"], f"toe1-1.{s}", None),
    }
NAMES = list(PARTS)
IDX = {n: i for i, n in enumerate(NAMES)}
PARENT = np.array([IDX[PARTS[n][0]] if PARTS[n][0] else -1 for n in NAMES])


# ---------------------------------------------------------------- motion capture
@dataclass
class Clip:
    name: str
    fps: float
    q: np.ndarray      # (T, J, 4) global rotation relative to T-pose, yaw removed
    hip: np.ndarray    # (T,) hip height / standing hip height
    wrist: np.ndarray  # (T, 2) wrist height above standing hip, in standing-hip units

    @property
    def dur(self) -> float: return (len(self.q) - 1) / self.fps


def load_bvh(path: Path, t0: float = 0.1, t1: float | None = None) -> Clip:
    names, parents, offs, chans, stack = [], [], [], [], []
    lines = path.read_text().splitlines()
    i = 0
    while not lines[i].startswith("MOTION"):
        w = lines[i].split()
        if w and w[0] in ("ROOT", "JOINT"):
            names.append(w[1]); parents.append(stack[-1] if stack else -1); stack.append(len(names) - 1)
        elif w and w[0] == "End":
            stack.append(-2)
        elif w and w[0] == "OFFSET" and stack[-1] >= 0:
            offs.append([float(v) for v in w[1:]])
        elif w and w[0] == "CHANNELS":
            chans.append(w[2:])
        elif w and w[0] == "}":
            stack.pop()
        i += 1
    n = int(lines[i + 1].split()[1]); dt = float(lines[i + 2].split()[2])
    data = np.array([[float(v) for v in l.split()] for l in lines[i + 3:i + 3 + n]])
    off = np.array(offs)
    G, P, c = [None] * len(names), [None] * len(names), 0
    for j, ch in enumerate(chans):
        pos = off[j][None].repeat(n, 0)
        rot = R.identity(n)
        axes, ang = "", []
        for k, nm in enumerate(ch):
            v = data[:, c + k]
            if nm.endswith("position"):
                pos = pos.copy(); pos[:, "XYZ".index(nm[0])] = v
            else:
                axes += nm[0]; ang.append(v)
        rot = R.from_euler(axes, np.stack(ang, 1), degrees=True)
        c += len(ch)
        p = parents[j]
        G[j] = rot if p < 0 else G[p] * rot
        P[j] = pos if p < 0 else P[p] + G[p].apply(pos)
    jn = {nm: k for k, nm in enumerate(names)}
    fps = 1 / dt
    a, b = int(t0 * fps) + 1, n if t1 is None else min(n, int(t1 * fps))
    hips = jn["Hips"]
    rest_hip = P[hips][0, 1] - min(P[jn["LeftToeBase"]][0, 1], P[jn["RightToeBase"]][0, 1])
    floor = np.percentile(np.minimum(P[jn["LeftToeBase"]][a:b, 1], P[jn["RightToeBase"]][a:b, 1]), 3)
    fwd = (G[hips] * G[hips][0].inv()).apply([0, 0, 1])[a:b]
    yaw = np.unwrap(np.arctan2(fwd[:, 0], fwd[:, 2]))
    k = max(1, int(fps * .6)) | 1
    yaw = np.convolve(np.pad(yaw, k // 2, mode="edge"), np.ones(k) / k, "valid")
    unyaw = R.from_rotvec(np.outer(-yaw, [0., 1., 0.]))
    q = np.stack([(unyaw * (G[jn[nm]] * G[jn[nm]][0].inv())[a:b]).as_quat() for nm in NAMES], 1)
    for t in range(1, len(q)):
        flip = (q[t] * q[t - 1]).sum(-1) < 0
        q[t][flip] *= -1
    step = max(1, round(fps / 60))
    w = np.stack([P[jn[f"{s}Hand"]][a:b, 1] - floor - rest_hip for s in ("Left", "Right")], 1) / rest_hip
    clip = Clip(path.stem, fps / step, q[::step].astype(np.float32),
                ((P[hips][a:b, 1] - floor) / rest_hip)[::step].astype(np.float32), w[::step].astype(np.float32))
    clip.tpose_dir = {}
    for nm in NAMES:
        ch = PARTS[nm][3]
        if ch:
            d = P[jn[ch]][0] - P[jn[nm]][0]
            clip.tpose_dir[nm] = d / np.linalg.norm(d)
    return clip


# ---------------------------------------------------------------- body
SKIN, HAIR, JERSEY, SHORTS, SHOE, SOCK, SLEEVE_L, SLEEVE_R, BAND_L, BAND_R = range(10)


class Body:
    def __init__(self, mh: Path, tpose_dir: dict, height: float, build: str = "caucasian-male-young", bulk: float = 1.0):
        v, groups, cur = [], {}, None
        for ln in (mh / "3dobjs/base.obj").read_text().splitlines():
            if ln.startswith("v "):
                v.append([float(x) for x in ln.split()[1:4]])
            elif ln.startswith("g "):
                cur = ln.split()[1]
            elif ln.startswith("f ") and cur == "body":
                groups.setdefault(cur, []).append([int(x.split("/")[0]) - 1 for x in ln.split()[1:]])
        v = np.array(v)
        for t in (build, ):
            p = mh / f"targets/macrodetails/{t}.target"
            for ln in p.read_text().splitlines():
                if ln and ln[0] != "#":
                    k, *d = ln.split(); v[int(k)] += [float(x) for x in d]
        quads = np.array([f if len(f) == 4 else f + [f[-1]] for f in groups["body"]])
        tris = np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
        skel = json.loads((mh / "rigs/default.mhskel").read_text())
        wts = json.loads((mh / "rigs/default_weights.mhw").read_text())["weights"]
        nb = quads.max() + 1
        joint = lambda b: v[skel["joints"][skel["bones"][b]["head"]]].mean(0)
        piv = np.array([joint(PARTS[n][2]) for n in NAMES])
        W = np.zeros((nb, len(NAMES)))
        for bone, lst in wts.items():
            j = self._part(bone)
            for k, w in lst:
                if k < nb: W[k, j] += w
        W /= W.sum(1, keepdims=True) + 1e-9
        ys = v[:nb, 1]
        sc = height / (ys.max() - ys.min())
        self.v = (v[:nb] - [0, ys.min(), 0]) * sc
        self.piv = (piv - [0, ys.min(), 0]) * sc
        self.hip_h = self.piv[0, 1]
        order = np.argsort(-W, 1)[:, :3]
        w3 = np.take_along_axis(W, order, 1); self.w = (w3 / w3.sum(1, keepdims=True)).astype(np.float32)
        self.wi = order
        self.tris = tris[(tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])]
        self.align = [R.identity()] * len(NAMES)
        for n in NAMES:
            ch = PARTS[n][3]
            if ch:
                d = self.piv[IDX[ch]] - self.piv[IDX[n]]; d /= np.linalg.norm(d)
                t = tpose_dir[n]; ax = np.cross(d, t); s = np.linalg.norm(ax)
                self.align[IDX[n]] = R.from_rotvec(ax / (s + 1e-9) * np.arctan2(s, d @ t))
        for s in ("Left", "Right"):
            self.align[IDX[f"{s}Hand"]] = self.align[IDX[f"{s}ForeArm"]]
        self._dress(bulk)
        fn = np.cross(self.v[self.tris[:, 1]] - self.v[self.tris[:, 0]], self.v[self.tris[:, 2]] - self.v[self.tris[:, 0]])
        nn = np.zeros_like(self.v)
        for k in range(3): np.add.at(nn, self.tris[:, k], fn)
        self.n = nn / (np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9)
        self.al_q = np.stack([a.as_quat() for a in self.align])

    @staticmethod
    def _part(bone: str) -> int:
        side = "Left" if bone.endswith(".L") else "Right"
        for n, (_, pre, _, _) in PARTS.items():
            for p in pre:
                if bone.startswith(p):
                    if p in ("finger", "metacarpal"): return IDX[f"{side}Hand"]
                    if p == "toe": return IDX[f"{side}ToeBase"]
                    return IDX[n]
        return IDX["Head"]

    def _dress(self, bulk: float) -> None:
        v, dom = self.v, self.wi[:, 0]
        H = v[:, 1].max()
        names = np.array(NAMES)[dom]
        mat = np.full(len(v), SKIN)
        knee, hip = self.piv[IDX["LeftLeg"], 1], self.piv[IDX["LeftUpLeg"], 1]
        sh = self.piv[IDX["LeftArm"]]
        torso = np.isin(names, ["Hips", "LowerBack", "Spine", "Spine1", "LeftShoulder", "RightShoulder"])
        neck = self.piv[IDX["Neck"], 1]
        waist = self.piv[IDX["LowerBack"], 1] - .02
        mat[torso & (v[:, 1] >= waist) & (np.abs(v[:, 0]) < abs(sh[0]) * .97) & (v[:, 1] < neck + .015)] = JERSEY
        legs = np.isin(names, ["LeftUpLeg", "RightUpLeg", "Hips"])
        mat[(legs | torso) & (v[:, 1] < waist) & (v[:, 1] > knee + .03)] = SHORTS
        ank = self.piv[IDX["LeftFoot"], 1]
        mat[np.isin(names, ["LeftLeg", "RightLeg"]) & (v[:, 1] < ank + .13)] = SOCK
        mat[np.isin(names, ["LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase"]) | (v[:, 1] < ank + .02)] = SHOE
        head = names == "Head"
        hy, hz = self.piv[IDX["Head"]][1], self.piv[IDX["Head"]][2]
        mat[head & ((v[:, 1] > H - .055) | ((v[:, 2] < hz + .01) & (v[:, 1] > hy + .045)))] = HAIR
        for s, sl, bd in (("Left", SLEEVE_L, BAND_L), ("Right", SLEEVE_R, BAND_R)):
            e, w = self.piv[IDX[f"{s}ForeArm"]], self.piv[IDX[f"{s}Hand"]]
            d = (w - e) / np.linalg.norm(w - e); u = (v - e) @ d / np.linalg.norm(w - e)
            arm = np.isin(names, [f"{s}ForeArm", f"{s}Arm"])
            mat[arm & (u > -.35) & (u < .92)] = sl
            mat[(np.isin(names, [f"{s}ForeArm", f"{s}Hand"])) & (u > .78) & (u < 1.02)] = bd
        self.mat = mat
        # Loosen clothing along normals.
        fn = np.cross(v[self.tris[:, 1]] - v[self.tris[:, 0]], v[self.tris[:, 2]] - v[self.tris[:, 0]])
        nn = np.zeros_like(v)
        for k in range(3): np.add.at(nn, self.tris[:, k], fn)
        nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9
        push = np.select([mat == JERSEY, mat == SHORTS, mat == SHOE, mat == HAIR], [.018 * bulk, .035 * bulk, .012, .02], 0.)
        self.v = v + nn * push[:, None]
        self.fmat = np.where((mat[self.tris] == mat[self.tris[:, [0]]]).all(1), mat[self.tris[:, 0]],
                             np.max(np.where(np.isin(mat[self.tris], (JERSEY, SHORTS, SHOE)), mat[self.tris], 0), 1))
        j = mat == JERSEY
        self.uv = np.stack([(v[:, 0]) / (abs(sh[0]) * 2) + .5, (v[:, 1].clip(waist, neck) - waist) / (neck - waist)], 1)
        del j

    def pose(self, q: np.ndarray, hip: float, xy: np.ndarray, heading: float, lift: float = 0.):
        """World vertices/normals (z up) and part positions for a blended pose `q` (J,4)."""
        yaw = R.from_euler("Y", heading)
        G = (yaw * R.from_quat(q) * R.from_quat(self.al_q)).as_matrix()
        pos = np.zeros((len(NAMES), 3))
        pos[0] = [0, self.hip_h * hip + lift, 0]
        for j in range(1, len(NAMES)):
            p = PARENT[j]; pos[j] = pos[p] + G[p] @ (self.piv[j] - self.piv[p])
        T = pos - np.einsum("jab,jb->ja", G, self.piv)
        V = np.zeros_like(self.v); N = np.zeros_like(self.v)
        for k in range(self.wi.shape[1]):
            g = G[self.wi[:, k]]; w = self.w[:, [k]]
            V += w * (np.einsum("nab,nb->na", g, self.v) + T[self.wi[:, k]])
            N += w * np.einsum("nab,nb->na", g, self.n)
        low = V[:, 1].min()
        if low < 0 and lift == 0: V[:, 1] -= low; pos[:, 1] -= low
        # y-up (x right, z forward) -> z-up court frame
        f = lambda a: np.stack([a[:, 0], -a[:, 2], a[:, 1]], 1)
        o = np.array([xy[0], xy[1], 0.])
        return f(V) + o, f(N), f(pos) + o
