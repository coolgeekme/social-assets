"""Uniform / skin / shoe colour signatures in CIELAB, and named-colour matching for athlete cues."""
from __future__ import annotations

import cv2
import numpy as np

NAMED = {  # L*, a*, b* (real units) for colours an athlete would name
    "white": (92, 0, 2), "gray": (58, 0, 0), "black": (16, 0, 0), "red": (42, 62, 42), "maroon": (26, 42, 22),
    "orange": (64, 42, 62), "yellow": (86, 2, 76), "gold": (72, 10, 58), "green": (52, -48, 40), "blue": (36, 14, -52),
    "navy": (15, 8, -24), "sky blue": (72, -12, -32), "purple": (32, 44, -44), "pink": (68, 50, -4),
}


def to_lab(bgr: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(bgr.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)


def region(img: np.ndarray, box, fy0: float, fy1: float, fx0: float = .28, fx1: float = .72) -> np.ndarray | None:
    x1, y1, x2, y2 = box; w, h = x2 - x1, y2 - y1
    a = img[int(max(0, y1 + fy0 * h)):int(y1 + fy1 * h), int(max(0, x1 + fx0 * w)):int(x1 + fx1 * w)]
    return a if a.size >= 30 else None


def _robust(a: np.ndarray | None) -> np.ndarray:
    if a is None:
        return np.full(3, np.nan, np.float32)
    p = to_lab(a).reshape(-1, 3)
    m = np.median(p, 0)
    d = np.linalg.norm(p - m, axis=1)
    return p[d <= np.percentile(d, 60)].mean(0).astype(np.float32)


def signature(img: np.ndarray, box) -> np.ndarray:
    """(9,) torso, shorts, head/skin Lab. NaN where the region is unusable."""
    return np.concatenate([_robust(region(img, box, .2, .45)), _robust(region(img, box, .5, .62)), _robust(region(img, box, .03, .12, .36, .64))])


def named_fraction(bgr: np.ndarray | None, name: str, tol: float = 30.) -> float:
    """Share of pixels close to a named colour. Chroma counts more than lightness (shadows)."""
    if bgr is None or name not in NAMED:
        return float("nan")
    p = to_lab(bgr).reshape(-1, 3); c = np.array(NAMED[name]); d = p - c
    if name in ("white", "gray", "black", "navy"):
        dist = np.sqrt((d[:, 0] * .8) ** 2 + (d[:, 1] * 1.3) ** 2 + (d[:, 2] * 1.1) ** 2)
    else:  # hue direction must match and the pixel must be saturated
        ch = np.hypot(p[:, 1], p[:, 2]); cos = (p[:, 1] * c[1] + p[:, 2] * c[2]) / (ch * np.hypot(c[1], c[2]) + 1e-6)
        dist = np.where((ch > 24) & (cos > .87), np.abs(d[:, 0]) * .35, 99.)
    return float((dist < tol).mean())


def color_distance(lab: np.ndarray, name: str) -> float:
    if name not in NAMED or np.isnan(lab).any():
        return float("nan")
    d = (lab - np.array(NAMED[name])) * (.55, 1, 1)
    return float(np.linalg.norm(d))


def sig_distance(a: np.ndarray, b: np.ndarray) -> float:
    d = (a - b) * np.tile([.5, 1, 1], 3); m = ~np.isnan(d)
    return float(np.sqrt((d[m] ** 2).mean())) if m.any() else float("nan")
