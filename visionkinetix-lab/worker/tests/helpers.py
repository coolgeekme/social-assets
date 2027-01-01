"""Builds small worlds of boxes so identity and event rules can be tested without video."""
import numpy as np

from vklab.identity import Profile, split
from vklab.perceive import Percept
from vklab.track import Obs, Track

WHITE = np.array([92, 0, 2] * 3, float); RED = np.array([42, 62, 42] * 3, float); FPS = 15
PROF = Profile("23", "white", "red", "green")


def track(tid, x, sig=WHITE, a=0, b=150, h=110., y=400., vx=0., shot=0, risks=(), occ=0.):
    """Player `tid` standing at x (or moving at vx px/frame) from frame a to b; y is the feet."""
    t = Track(tid, shot)
    for f in range(a, b):
        cx = x(f) if callable(x) else x + vx * (f - a)
        t.obs.append(Obs(f, f / FPS, (cx - 20, y - h, cx + 20, y), .9, sig.copy(), occ))
    t.risks = list(risks)
    return t


def world(tracks, F=150, ball=None, rim=None, cuts=()):
    P = Percept(FPS, (1280, 720))
    for f in range(F):
        P.t.append(f / FPS); P.M.append(np.eye(3)[:2]); P.cut.append(f in cuts)
        b = ball(f) if ball else None
        P.ball.append(np.array([[*b, 14., .95]], np.float32) if b else np.zeros((0, 4), np.float32))
        P.rim.append(np.array([[*rim, 30., .95]], np.float32) if rim else np.zeros((0, 4), np.float32))
    P.tracks = tracks
    return P


def crowd():
    """Filler players so team clustering has something to cluster."""
    return [track(100 + i, 100 + 90 * i, WHITE if i % 2 else RED, y=300.) for i in range(8)]


def segs(tracks, reads=None):
    S = split(tracks)
    for s in S:
        for tid, t, n, c in reads or []:
            if s.track.tid == tid and s.t0 <= t <= s.t1: s.reads.append((t, n, c))
    return S
