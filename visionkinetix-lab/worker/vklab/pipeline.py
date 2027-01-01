"""Film in, evidence-backed assessment out. No network, no third-party AI: everything runs in this process."""
from __future__ import annotations

import pickle
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from . import __version__, models
from .assess import assess
from .identify import candidates, gather
from .identity import CONFIRMED, PROBABLE, Profile, explain, resolve
from .perceive import perceive
from .sports import get
from .sports.basketball import Ctx
from .video import probe

# share of total time each stage takes, so the progress bar moves at a steady pace
STAGES = {"probe": .01, "perceive": .80, "identify": .14, "events": .04, "assess": .01}
LABEL = {"probe": "Checking the video", "perceive": "Finding players, ball and rim", "identify": "Reading jersey numbers", "events": "Working out what happened", "assess": "Scoring the evidence"}


@dataclass
class Hooks:
    progress: Callable[[str, float, str], None] = lambda stage, p, msg: None
    stop: Callable[[], bool] = lambda: False


@dataclass
class Result:
    needs_confirmation: bool = False
    candidates: list[dict] = field(default_factory=list)
    report: dict | None = None
    timings: dict = field(default_factory=dict)
    duration_s: float = 0.
    segs: list = field(default_factory=list)
    ctx: Ctx | None = None


def spans(frames: np.ndarray, t: list[float], gap: float = 1.5) -> list[list[float]]:
    out: list[list[float]] = []
    for f in np.flatnonzero(frames):
        if out and t[f] - out[-1][1] <= gap: out[-1][1] = t[f]
        else: out.append([t[f], t[f]])
    return [[round(a, 1), round(b, 1)] for a, b in out if b - a >= .5]


def coverage(c: Ctx, segs, prof: Profile, duration: float) -> dict:
    P = c.P; ok = c.target >= 0; dt = 1 / P.fps; prob = np.zeros(len(P.t), bool)
    for s in segs:
        if s.status == PROBABLE:
            for o in s.obs: prob[o.f] = True
    conf = [s for s in segs if s.status == CONFIRMED]
    reads = sum(sum(n == prof.number for _, n, _ in s.reads) for s in conf); human = sum(s.human > 0 for s in conf)
    rim, ball = float(np.mean([bool(r) for r in c.rims])), float(np.mean(~np.isnan(c.ball[:, 0])))
    h = [o.box[3] - o.box[1] for s in conf for o in s.obs]; W = []
    tot = ok.sum() * dt
    if tot < 60: W.append(f"The athlete was confirmed for only {tot:.0f} seconds. Treat this as a first look.")
    if rim < .25: W.append("The rim is out of frame most of the time, so many shot results can't be seen.")
    if ball < .35: W.append("The ball is hard to see in this film. Some plays were skipped.")
    if h and np.median(h) < 70: W.append("Players look small in this film. Zooming in or filming closer would catch more.")
    if prof.number and not reads: W.append(f"Number {prof.number} was never clearly readable on the athlete. Identity rests on your confirmation.")
    clash = [s for s in conf if s.human > 0 and s.why.get("number_conflict", 0) < -3]
    if clash: W.append("A photo you picked shows a different jersey number. Check the number in the profile.")
    W.append("Accuracy was measured on computer-generated games. Real gym film will likely have more mistakes, so check the plays that matter.")
    return dict(duration_s=round(duration, 1), analyzed_s=round(len(P.t) * dt, 1), confirmed_s=round(float(tot), 1), probable_s=round(float((prob & ~ok).sum() * dt), 1), number_reads=int(reads), human=int(human),
                cuts=int(sum(P.cut)), rim_s=round(rim * len(P.t) * dt, 1), ball_s=round(ball * len(P.t) * dt, 1), player_px=round(float(np.median(h)), 0) if h else None, spans=spans(ok, P.t), warnings=W)


def enough(segs, fps: float, duration: float) -> bool:
    """Is automatic identification solid enough to skip asking a person?"""
    s = sum(len(x.obs) for x in segs if x.status == CONFIRMED) / fps
    return s >= max(8., .06 * duration)


def run(path: str, prof: Profile, sport: str, work: Path, fps: float = 15., hooks: Hooks = Hooks(), verdicts: dict[int, int] | None = None,
        ask: bool = True, threads: int | None = None) -> Result:
    analyzer = get(sport); R = Result(); base = 0.; work.mkdir(parents=True, exist_ok=True)

    def stage(name: str):
        nonlocal base
        b = base; base += STAGES[name]; hooks.progress(name, b, LABEL[name]); t0 = time.time()
        def done(): R.timings[name] = round(time.time() - t0, 1)
        return (lambda p, msg=None: hooks.progress(name, b + STAGES[name] * min(1., p), msg or LABEL[name])), done

    _, done = stage("probe"); pr = probe(path); R.duration_s = pr.duration; done()
    tick, done = stage("perceive")
    P, crops = perceive(path, pr, models.detector(1), work, fps, shoe_color=prof.shoe_color, progress=tick, should_stop=hooks.stop, threads=threads); done()
    tick, done = stage("identify"); ck = work / "segs.pkl"
    if ck.exists(): segs = pickle.loads(ck.read_bytes())
    else:
        segs = gather(P, crops, prof, progress=tick, should_stop=hooks.stop, threads=threads)
        ck.with_suffix(".tmp").write_bytes(pickle.dumps(segs)); ck.with_suffix(".tmp").replace(ck)
    if verdicts:
        for s in segs: s.human = verdicts.get(s.sid, 0)
        segs = resolve(segs, prof, P.fps)
    done()
    if verdicts is None and ask and not enough(segs, P.fps, pr.duration):
        R.candidates = candidates(segs, crops); R.needs_confirmation = bool(R.candidates); R.segs = segs
        if R.needs_confirmation: return R
    _, done = stage("events"); c = Ctx(P, segs); obs = analyzer.observe(c); done()
    _, done = stage("assess"); R.report = assess(obs, coverage(c, segs, prof, pr.duration), sport)
    R.report["pipeline"] = __version__
    R.report["identity"] = [dict(t0=round(s.t0, 1), t1=round(s.t1, 1), p=round(s.p, 3), status=s.status, why=explain(s)) for s in segs if s.status in (CONFIRMED, PROBABLE)]
    done(); R.segs, R.ctx = segs, c
    return R
