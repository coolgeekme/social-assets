"""Jersey-number OCR on upper-body crops (RapidOCR / PP-OCRv4, Apache-2.0, weights ship in the wheel).

Measured on hand-labelled CC BY photos (bench/real): ~50% recall per legible crop, near-zero
misreads. Single reads are therefore weak on recall but strong as evidence, so the
identity stage gathers many reads over time rather than trusting or demanding any one.
"""
from __future__ import annotations

import os
import re

import cv2
import numpy as np


class JerseyReader:
    def __init__(self, min_conf: float = .5, threads: int | None = None):
        from rapidocr_onnxruntime import RapidOCR
        self.e = RapidOCR(intra_op_num_threads=threads or int(os.environ.get("VK_THREADS", os.cpu_count() or 4)),
                          det_limit_side_len=640, det_limit_type="max",
                          det_box_thresh=.3, det_unclip_ratio=2.0, use_cls=False)
        self.min_conf = min_conf

    def read(self, crop: np.ndarray) -> tuple[str, float] | None:
        """`crop` is a full-body crop; returns (digits, confidence) or None."""
        h = crop.shape[0]
        q = crop[int(.08 * h):int(.68 * h)]
        if q.shape[0] < 24 or q.shape[1] < 14:
            return None
        s = min(8., 560 / max(q.shape[:2]))
        q = cv2.resize(q, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        r, _ = self.e(q, use_cls=False)
        best = None
        for _, t, sc in r or []:
            t = t.strip().translate(str.maketrans("OoQDIl|SB", "000011158"))
            if re.fullmatch(r"\d{1,2}", t) and float(sc) >= self.min_conf and (best is None or float(sc) > best[1]):
                best = (t, float(sc))
        return best


def sharpness(crop: np.ndarray) -> float:
    h = crop.shape[0]
    g = cv2.cvtColor(crop[int(.12 * h):int(.55 * h)], cv2.COLOR_BGR2GRAY) if h > 20 else None
    return float(cv2.Laplacian(g, cv2.CV_32F).var()) if g is not None and g.size else 0.
