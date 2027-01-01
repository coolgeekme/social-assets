"""Camera-cut detection and frame-to-frame camera motion.

Without motion compensation a panning camera makes a standing player look like a sprinter and
makes the tracker drop people, so every position change downstream is measured relative to it.
"""
from __future__ import annotations

import cv2
import numpy as np

I23 = np.array([[1., 0, 0], [0, 1, 0]])


class CameraMotion:
    def __init__(self, width: int):
        self.s = 480 / width
        self.prev = self.pts = self.thumb = self.hist = None

    def __call__(self, img: np.ndarray, boxes: list[tuple]) -> tuple[np.ndarray, bool, float]:
        """Returns (affine prev->current in full-res pixels, is_cut, inlier ratio)."""
        g = cv2.cvtColor(cv2.resize(img, None, fx=self.s, fy=self.s, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        th = cv2.resize(img, (48, 27), interpolation=cv2.INTER_AREA).astype(np.int16)
        hs = cv2.calcHist([cv2.cvtColor(th.astype(np.uint8), cv2.COLOR_BGR2HSV)], [0, 1, 2], None, [12, 4, 4], [0, 180, 0, 256, 0, 256]).ravel()
        hs /= hs.sum() + 1e-9
        M, cut, q = I23.copy(), False, 1.
        if self.prev is not None:
            n_ok = 0
            if self.pts is not None and len(self.pts) >= 12:
                nx, st, _ = cv2.calcOpticalFlowPyrLK(self.prev, g, self.pts, None, winSize=(21, 21), maxLevel=3)
                ok = st.ravel() == 1
                if ok.sum() >= 10:
                    A, inl = cv2.estimateAffinePartial2D(self.pts[ok], nx[ok], ransacReprojThreshold=1.5)
                    if A is not None:
                        n_ok = int(inl.sum()); M = A.astype(float); M[:, 2] /= self.s
                q = n_ok / max(1, len(self.pts))
            diff = float(np.abs(th - self.thumb).mean())
            bh = float(np.sqrt(hs * self.hist).sum())
            # A cut must look different *and* be unexplainable as camera motion.
            cut = (diff > 22 and q < .35) or (bh < .72 and q < .5) or (diff > 14 and q < .12)
            if cut:
                M = I23.copy()
        mask = np.full(g.shape, 255, np.uint8)
        for x1, y1, x2, y2 in boxes:
            cv2.rectangle(mask, (int(x1 * self.s) - 2, int(y1 * self.s) - 2), (int(x2 * self.s) + 2, int(y2 * self.s) + 2), 0, -1)
        self.pts = cv2.goodFeaturesToTrack(g, 220, .01, 9, mask=mask)
        self.prev, self.thumb, self.hist = g, th, hs
        return M, cut, q


def warp(M: np.ndarray, x: float, y: float) -> tuple[float, float]:
    return M[0, 0] * x + M[0, 1] * y + M[0, 2], M[1, 0] * x + M[1, 1] * y + M[1, 2]
