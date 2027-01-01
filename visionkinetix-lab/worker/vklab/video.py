"""Video probing and streaming decode. Frames are piped, never written to disk."""
from __future__ import annotations

import json
import os
import subprocess
import threading
from dataclasses import dataclass
from typing import Iterator

import numpy as np


class VideoError(Exception):
    """The file cannot be analysed; message is safe to show the athlete."""


# Anyone can upload a file, so ffmpeg is told exactly what it may open. Without the format list, a text file
# posing as a video can list other files or addresses on this machine, and their frames end up in the report.
FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg"
CODECS = {"h264", "hevc", "av1", "vp8", "vp9", "mpeg4", "mpeg2video", "mpeg1video", "mjpeg", "prores", "dnxhd", "h263", "msmpeg4v3", "wmv2"}
MAX_HOURS = float(os.environ.get("VK_MAX_FILM_HOURS", 4))
STALL_S = float(os.environ.get("VK_STALL_S", 180))          # no frame for this long means the file or the connection is stuck


def _safe(path: str) -> list[str]:
    remote = path.startswith(("https://", "http://"))       # only ever our own storage; see storage.py
    return ["-protocol_whitelist", "https,http,tls,tcp,httpproxy" if remote else "file", "-format_whitelist", FORMATS]


def _env() -> dict:
    """ffmpeg never needs the database address or storage keys, so it doesn't get them."""
    return {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LD_LIBRARY_PATH", "SSL_CERT_FILE", "SSL_CERT_DIR") or k.lower() in ("https_proxy", "http_proxy", "no_proxy")}


@dataclass
class Probe:
    width: int
    height: int
    fps: float
    duration: float
    codec: str
    size: int


def probe(path: str) -> Probe:
    try: p = subprocess.run(["ffprobe", "-v", "error", *_safe(path), "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,avg_frame_rate,codec_name,duration:format=duration,size:stream_side_data=rotation",
                        "-of", "json", path], capture_output=True, text=True, timeout=STALL_S, env=_env())
    except subprocess.TimeoutExpired: raise VideoError("This file took too long to open. Re-export it as MP4 (H.264) and try again.") from None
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
    if s.get("codec_name") not in CODECS: raise VideoError("We can't read this kind of video. Re-export it as MP4 (H.264) and try again.")
    if dur > MAX_HOURS * 3600: raise VideoError(f"This recording is over {MAX_HOURS:g} hours. Split it and add the game in parts.")
    if max(w, h) > 8192: raise VideoError("This video is larger than 8K. Export it at 1080p or 4K and try again.")
    return Probe(w, h, float(n) / max(1., float(d)), dur, s.get("codec_name", "?"), int(j["format"].get("size", 0)))


def frames(path: str, fps: float, size: tuple[int, int], start: float = 0., dur: float | None = None) -> Iterator[tuple[float, np.ndarray]]:
    """Yield (time_s, BGR frame) at a constant `fps`, scaled to `size`."""
    w, h = size
    cmd = ["ffmpeg", "-v", "error", "-nostdin", *_safe(path), "-ss", f"{start:.3f}", "-i", path]
    if dur is not None:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-an", "-sn", "-vf", f"fps={fps}:round=up,scale={w}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=w * h * 3 * 2, env=_env())
    n, k, stuck = w * h * 3, 0, threading.Event()
    try:
        while True:
            dog = threading.Timer(STALL_S, lambda: (stuck.set(), p.kill())); dog.daemon = True; dog.start()   # runs only while we wait on ffmpeg
            try: b = p.stdout.read(n)
            finally: dog.cancel()
            if stuck.is_set(): raise OSError("the video stopped sending frames")                             # retried later, from the last finished minute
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
