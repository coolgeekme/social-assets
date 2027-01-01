"""Video probing and streaming decode. Frames are piped, never written to disk."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Iterator

import numpy as np


class VideoError(Exception):
    """The file cannot be analysed; message is safe to show the athlete."""


@dataclass
class Probe:
    width: int
    height: int
    fps: float
    duration: float
    codec: str
    size: int


def probe(path: str) -> Probe:
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,avg_frame_rate,codec_name,duration:format=duration,size:stream_side_data=rotation",
                        "-of", "json", path], capture_output=True, text=True)
    try:
        j = json.loads(p.stdout or "{}"); s = j["streams"][0]
    except (ValueError, KeyError, IndexError):
        raise VideoError("This file has no readable video stream. Re-export it as MP4 (H.264) and try again.") from None
    n, d = (s.get("avg_frame_rate") or "0/1").split("/")
    dur = float(j.get("format", {}).get("duration") or s.get("duration") or 0)
    w, h = int(s["width"]), int(s["height"])
    if any(abs(int(x.get("rotation", 0))) in (90, 270) for x in s.get("side_data_list", [])):
        w, h = h, w
    if dur <= 0 or not w:
        raise VideoError("The recording looks truncated: no duration was found.")
    return Probe(w, h, float(n) / max(1., float(d)), dur, s.get("codec_name", "?"), int(j["format"].get("size", 0)))


def frames(path: str, fps: float, size: tuple[int, int], start: float = 0., dur: float | None = None) -> Iterator[tuple[float, np.ndarray]]:
    """Yield (time_s, BGR frame) at a constant `fps`, scaled to `size`."""
    w, h = size
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{start:.3f}", "-i", path]
    if dur is not None:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-an", "-sn", "-vf", f"fps={fps}:round=up,scale={w}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=w * h * 3 * 2)
    n, k = w * h * 3, 0
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield start + k / fps, np.frombuffer(b, np.uint8).reshape(h, w, 3)
            k += 1
        p.wait()
        if k == 0:
            msg = p.stderr.read().decode(errors="ignore").strip().splitlines()
            raise VideoError(f"The video could not be decoded ({msg[-1][:160] if msg else 'no frames'}).")
    finally:
        if p.poll() is None:
            p.kill(); p.wait()
        p.stdout.close(); p.stderr.close()


def work_size(pr: Probe, max_w: int = 1280) -> tuple[int, int]:
    s = min(1., max_w / pr.width)
    return int(pr.width * s) // 2 * 2, int(pr.height * s) // 2 * 2
