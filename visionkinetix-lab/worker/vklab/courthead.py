"""Ball + rim head: a two-layer MLP over frozen YOLOX-S features.

COCO has no hoop class and its "sports ball" is weak on small, motion-blurred basketballs.
Trained by bench/train_head.py on synthetic frames plus hand-labelled CC BY 2.0 photos;
no athlete footage is involved.
"""
from __future__ import annotations

import numpy as np

from .detect import BALL, RIM


class CourtHead:
    MAX = {BALL: 64., RIM: 110.}      # px at 640 input

    def __init__(self, path: str, ball_thr: float = 0.25, rim_thr: float = 0.4):
        z = np.load(path)
        self.z = {k: z[k].astype(np.float32) for k in z.files}
        self.thr = {BALL: ball_thr, RIM: rim_thr}
        n = 80
        xv, yv = np.meshgrid(np.arange(n), np.arange(n))
        self.centers = np.stack((xv, yv), 2).reshape(-1, 2).astype(np.float32) * 8 + 4

    @staticmethod
    def _mlp(x: np.ndarray, z: dict, p: str) -> np.ndarray:
        h = np.maximum(x @ z[f"{p}w0"] + z[f"{p}b0"], 0)
        return h @ z[f"{p}w1"] + z[f"{p}b1"]

    def heat(self, feats: np.ndarray) -> np.ndarray:
        x = (feats - self.z["mu"]) / self.z["sd"]
        return 1 / (1 + np.exp(-np.clip(self._mlp(x, self.z, "c_"), -30, 30)))

    def fuse(self, src: str, dst: str, feats: list[str]) -> None:
        """Write this head into the YOLOX graph as two 1x1 convolutions, so nothing leaves ONNX Runtime but 8 numbers per cell."""
        import onnx
        from onnx import TensorProto, helper, numpy_helper as nh

        m = onnx.load(src); g = m.graph; z = self.z; W0, B0, W1, B1 = [], [], [], []
        for p, s, t in (("c_", 1., 0.), ("r0_", z["r0_s"], z["r0_m"]), ("r1_", z["r1_s"], z["r1_m"])):
            W0.append((z[p + "w0"] / z["sd"][:, None]).T); B0.append(z[p + "b0"] - (z["mu"] / z["sd"]) @ z[p + "w0"]); W1.append((z[p + "w1"] * s).T); B1.append(z[p + "b1"] * s + t)
        w0, n, k = np.concatenate(W0), sum(w.shape[1] for w in W1), 0; w1 = np.zeros((8, n), np.float32); r = 0
        for w in W1: w1[r:r + w.shape[0], k:k + w.shape[1]] = w; r += w.shape[0]; k += w.shape[1]
        for name, v in dict(ch_w0=w0[:, :, None, None], ch_b0=np.concatenate(B0), ch_w1=w1[:, :, None, None], ch_b1=np.concatenate(B1), ch_scale=np.array([1, 1, 2, 2]), ch_roi=np.zeros(0)).items():
            g.initializer.append(nh.from_array(np.ascontiguousarray(v, np.float32), name))
        N = helper.make_node
        g.node.extend([N("Concat", feats[:2], ["ch_a"], axis=1), N("Concat", feats[2:4], ["ch_b"], axis=1), N("Resize", ["ch_b", "ch_roi", "ch_scale"], ["ch_u"], mode="nearest", coordinate_transformation_mode="asymmetric", nearest_mode="floor"),
                       N("Concat", ["ch_a", "ch_u"], ["ch_x"], axis=1), N("Conv", ["ch_x", "ch_w0", "ch_b0"], ["ch_h"]), N("Relu", ["ch_h"], ["ch_r"]), N("Conv", ["ch_r", "ch_w1", "ch_b1"], ["court"])])
        while len(g.output) > 1: g.output.pop()
        g.output.append(helper.make_tensor_value_info("court", TensorProto.FLOAT, None)); onnx.save(m, dst)

    def __call__(self, feats: np.ndarray):
        x = (feats - self.z["mu"]) / self.z["sd"]
        return self.decode(self._mlp(x, self.z, "c_"), lambda k, m: self._mlp(x[m], self.z, f"r{k}_") * self.z[f"r{k}_s"] + self.z[f"r{k}_m"])

    def from_map(self, court: np.ndarray):
        a = court.reshape(8, -1).T
        return self.decode(a[:, :2], lambda k, m: a[m, 2 + 3 * k:5 + 3 * k])

    def decode(self, logit: np.ndarray, reg):
        p = 1 / (1 + np.exp(-np.clip(logit, -30, 30)))
        for k, cls in enumerate((BALL, RIM)):
            m = np.flatnonzero(p[:, k] >= self.thr[cls])
            if not len(m):
                continue
            r = reg(k, m)
            xy, d, s = self.centers[m] + r[:, :2] * 8, np.exp(np.clip(r[:, 2], -5, 9)), p[m, k]
            # The size regressor extrapolates wildly on false positives. An impossible size is itself a
            # rejection, and left in, one 250 px "ball" would suppress the real one beside it.
            ok = (d > 5) & (d < self.MAX[cls]) & (np.abs(r[:, :2]).max(1) < 2.5)
            xy, d, s = xy[ok], d[ok], s[ok]
            order = np.argsort(-s)
            used = np.zeros(len(s), bool)
            for i in order:
                if used[i]:
                    continue
                near = np.hypot(*(xy - xy[i]).T) < max(6., .7 * d[i])
                used |= near
                w = s[near] ** 2
                c = (xy[near] * w[:, None]).sum(0) / w.sum()
                yield float(c[0]), float(c[1]), float((d[near] * w).sum() / w.sum()), float(s[i]), cls
