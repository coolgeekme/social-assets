"""Model registry: where weights come from, their licence, and checksum. `python -m vklab models`."""
from __future__ import annotations

import hashlib
import os
import urllib.request
from pathlib import Path

from .courthead import CourtHead
from .detect import YoloxDetector, add_feature_outputs

HOME = Path(os.environ.get("VK_MODELS", Path.home() / ".cache/vklab/models"))
REG = {
    "yolox_s.onnx": ("https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx", "Apache-2.0", "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"),
}


def _get(p: Path, url: str, sha: str) -> Path:
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True); tmp = p.with_suffix(f".{os.getpid()}.part")
        urllib.request.urlretrieve(url, tmp); tmp.replace(p)
    if hashlib.sha256(p.read_bytes()).hexdigest() != sha: raise RuntimeError(f"{p.name}: checksum mismatch; delete {p} and retry")
    return p


def fetch(name: str) -> Path:
    url, _, sha = REG[name]; return _get(HOME / name, url, sha)


WEIGHTS = Path(__file__).parent / "weights_courthead_s.npz"


def detector(threads: int | None = None) -> YoloxDetector:
    """People, ball and rim in one graph. Built once from the two weight files, then cached."""
    dst = HOME / f"court_{hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()[:12]}.onnx"; head = CourtHead(str(WEIGHTS))
    if not dst.exists():
        feat = HOME / "yolox_s_feat.onnx"; names = add_feature_outputs(str(fetch("yolox_s.onnx")), str(feat)); tmp = dst.with_suffix(f".{os.getpid()}"); head.fuse(str(feat), str(tmp), names); tmp.replace(dst)
    d = YoloxDetector(str(dst), threads); d.head = head
    return d


def feature_detector(head: str | None = None, threads: int | None = None) -> YoloxDetector:
    """Exposes raw feature maps, for training and comparing heads."""
    dst = HOME / "yolox_s_feat.onnx"
    if not dst.exists(): add_feature_outputs(str(fetch("yolox_s.onnx")), str(dst))
    d = YoloxDetector(str(dst), threads); d.head = CourtHead(head) if head else None
    return d
