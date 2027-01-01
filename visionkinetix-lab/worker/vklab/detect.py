"""Person + ball detection with YOLOX (Apache-2.0, COCO weights) on ONNX Runtime.

Why YOLOX rather than the Ultralytics YOLO family: Ultralytics weights and code are
AGPL-3.0, which would force this product's source open or require a paid licence.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime as ort

PERSON, BALL = 0, 32  # COCO class indices
RIM = 100             # produced by CourtHead, not COCO


@dataclass(slots=True)
class Det:
    x1: float
    y1: float
    x2: float
    y2: float
    score: float
    cls: int

    @property
    def w(self) -> float: return self.x2 - self.x1
    @property
    def h(self) -> float: return self.y2 - self.y1
    @property
    def cx(self) -> float: return (self.x1 + self.x2) / 2
    @property
    def cy(self) -> float: return (self.y1 + self.y2) / 2
    @property
    def box(self) -> tuple[float, float, float, float]: return (self.x1, self.y1, self.x2, self.y2)


def nms(boxes: np.ndarray, scores: np.ndarray, thr: float) -> list[int]:
    if len(boxes) == 0:
        return []
    x1, y1, x2, y2 = boxes.T
    area = (x2 - x1) * (y2 - y1)
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size:
        i = order[0]
        keep.append(int(i))
        r = order[1:]
        iw = np.clip(np.minimum(x2[i], x2[r]) - np.maximum(x1[i], x1[r]), 0, None)
        ih = np.clip(np.minimum(y2[i], y2[r]) - np.maximum(y1[i], y1[r]), 0, None)
        inter = iw * ih
        order = r[inter / (area[i] + area[r] - inter + 1e-9) <= thr]
    return keep


def add_feature_outputs(src: str, dst: str) -> list[str]:
    """Expose the decoupled-head feature maps (strides 8 and 16) as extra graph outputs.

    `CourtHead` reuses them to find the ball and rim, so those come at near-zero extra cost.
    """
    import onnx
    from onnx import TensorProto, helper

    m = onnx.load(src)
    prod = {o: n for n in m.graph.node for o in n.output}
    feats: list[str] = []
    for n in m.graph.node:
        if n.op_type != "Concat" or len(n.input) != 3:
            continue
        convs = []
        for i in n.input:
            p = prod.get(i)
            while p is not None and p.op_type == "Sigmoid":
                p = prod.get(p.input[0])
            if p is not None and p.op_type == "Conv":
                convs.append(p.input[0])
        if len(convs) == 3 and convs[0] == convs[1] != convs[2]:
            feats += [convs[2], convs[0]]
    feats = feats[:4]
    for f in feats:
        m.graph.output.append(helper.make_tensor_value_info(f, TensorProto.FLOAT, None))
    onnx.save(m, dst)
    return feats


class YoloxDetector:
    """Runs one letterboxed full-frame pass, plus optional overlapping tiles.

    Full-court film puts far-side players at ~60 px tall and the ball at ~8 px; a single
    640 px pass destroys both. `tiles=(cols, rows)` trades compute for recall.
    """

    def __init__(self, model_path: str, threads: int | None = None):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads or int(os.environ.get("VK_THREADS", os.cpu_count() or 4))
        opts.log_severity_level = 3
        self.sess = ort.InferenceSession(model_path, opts, providers=ort.get_available_providers())
        inp = self.sess.get_inputs()[0]
        self.name = inp.name
        self.size = int(inp.shape[2])
        self.grid, self.stride = self._grids(self.size)
        self.has_features = len(self.sess.get_outputs()) >= 5
        self.head = None  # optional CourtHead

    @staticmethod
    def _grids(size: int) -> tuple[np.ndarray, np.ndarray]:
        grids, strides = [], []
        for s in (8, 16, 32):
            n = size // s
            xv, yv = np.meshgrid(np.arange(n), np.arange(n))
            grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
            strides.append(np.full((n * n, 1), s))
        return np.concatenate(grids).astype(np.float32), np.concatenate(strides).astype(np.float32)

    @staticmethod
    def stack_features(feats: list[np.ndarray]) -> np.ndarray:
        """(80*80, C) features: stride-8 maps plus nearest-upsampled stride-16 maps."""
        a = [f[0] for f in feats[:2]] + [f[0].repeat(2, 1).repeat(2, 2) for f in feats[2:4]]
        x = np.concatenate(a)
        return x.reshape(len(x), -1).T

    def _raw(self, img: np.ndarray, ball_thr: float, person_thr: float) -> np.ndarray:
        h, w = img.shape[:2]
        r = min(self.size / h, self.size / w)
        nh, nw = int(h * r), int(w * r)
        canvas = np.full((self.size, self.size, 3), 114, np.uint8)
        canvas[:nh, :nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if r < 1 else cv2.INTER_LINEAR)
        res = self.sess.run(None, {self.name: canvas.transpose(2, 0, 1)[None].astype(np.float32)})
        out = res[0][0]
        xy = (out[:, :2] + self.grid) * self.stride / r
        wh = np.exp(out[:, 2:4]) * self.stride / r
        rows = []
        for cls, thr in ((PERSON, person_thr), (BALL, ball_thr if self.head is None else 2.)):
            sc = out[:, 4] * out[:, 5 + cls]
            m = sc >= thr
            if m.any():
                rows.append(np.column_stack((xy[m] - wh[m] / 2, xy[m] + wh[m] / 2, sc[m], np.full(m.sum(), cls))))
        if self.head is not None:
            for x, y, d, p, c in self.head(self.stack_features(res[1:5])) if self.has_features else self.head.from_map(res[1]):
                rows.append(np.array([[(x - d / 2) / r, (y - d / 2) / r, (x + d / 2) / r, (y + d / 2) / r, p, c]]))
        return np.concatenate(rows) if rows else np.zeros((0, 6), np.float32)

    def __call__(self, img: np.ndarray, person_thr: float = 0.1, ball_thr: float = 0.05,
                 tiles: tuple[int, int] | None = None, overlap: float = 0.2, full: bool = True) -> list[Det]:
        h, w = img.shape[:2]
        parts = [self._raw(img, ball_thr, person_thr)] if full or not tiles else [np.zeros((0, 6), np.float32)]
        if tiles and tiles != (1, 1):
            c, rws = tiles
            tw, th = w / (c - (c - 1) * overlap), h / (rws - (rws - 1) * overlap)
            for j in range(rws):
                for i in range(c):
                    x0, y0 = int(i * tw * (1 - overlap)), int(j * th * (1 - overlap))
                    x1, y1 = min(w, int(x0 + tw + 1)), min(h, int(y0 + th + 1))
                    d = self._raw(img[y0:y1, x0:x1], ball_thr, person_thr)
                    if len(d):
                        # Drop boxes clipped by an interior tile border: they are partial people.
                        m = 4
                        cut = ((d[:, 0] < m) & (x0 > 0)) | ((d[:, 2] > x1 - x0 - m) & (x1 < w)) | \
                              ((d[:, 1] < m) & (y0 > 0)) | ((d[:, 3] > y1 - y0 - m) & (y1 < h))
                        d = d[~cut]
                        d[:, [0, 2]] += x0
                        d[:, [1, 3]] += y0
                        parts.append(d)
        a = np.concatenate(parts)
        out: list[Det] = []
        for cls, iou in ((PERSON, 0.6), (BALL, 0.3), (RIM, 0.2)):
            s = a[a[:, 5] == cls]
            for k in nms(s[:, :4], s[:, 4], iou):
                x1, y1, x2, y2, sc = (float(v) for v in s[k, :5])
                out.append(Det(max(0., x1), max(0., y1), min(float(w), x2), min(float(h), y2), sc, cls))
        return out
