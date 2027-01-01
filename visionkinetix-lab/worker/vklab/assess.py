"""Observations -> skill assessment. Counts evidence, never invents a rating.

A level is only given when the interval around the success rate is clearly on one side of the
target, and only from event types that passed the benchmark (reliability.json). web/src/lib/assess.ts
mirrors `level`; both are tested against sports/fixtures/assess_vectors.json.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from .sports.base import Observation

ROOT = Path(os.environ.get("VK_SPORTS", Path(__file__).resolve().parents[2] / "sports"))
RELIABILITY = json.loads((Path(__file__).parent / "reliability.json").read_text())
Z = 1.2816          # 80% interval: one game is a small sample, and 95% would withhold almost everything


def sport(name: str) -> dict:
    return json.loads((ROOT / f"{name}.json").read_text())


def wilson(good: float, n: float, z: float = Z) -> tuple[float, float]:
    if n <= 0: return 0., 1.
    p = good / n; d = 1 + z * z / n; c = p + z * z / (2 * n); m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0., (c - m) / d), min(1., (c + m) / d)


def level(good: float, bad: float, minimum: float, target: float, mean_conf: float) -> dict:
    """insufficient | priority | developing | strength, plus how sure we are."""
    n = good + bad
    lo, hi = wilson(good, n)
    if n < minimum: return dict(level="insufficient", confidence="none", rate=None, lo=None, hi=None)
    r = good / n
    lv = "strength" if r > target and lo >= target - .10 else "priority" if r < target and hi <= target + .10 else "developing"
    width = hi - lo
    cf = "high" if n >= 25 and width < .2 and mean_conf >= .75 else "medium" if n >= 12 and width < .3 and mean_conf >= .6 else "low"
    return dict(level=lv, confidence=cf, rate=round(r, 3), lo=round(lo, 3), hi=round(hi, 3))


def status(o: Observation) -> str:
    """Counts only if this kind of call passed the benchmark and this one was clear-cut."""
    return RELIABILITY.get(o.type, {}).get("status", "experimental") if o.clear else "experimental"


def measured(o: Observation) -> float:
    """How often this kind of call was right on the test games. Zero for anything that doesn't count: there is no number to give."""
    return float(RELIABILITY.get(o.type, {}).get("rate") or 0.) if status(o) == "tested" else 0.


def assess(obs: list[Observation], coverage: dict, sport_name: str) -> dict:
    cfg = sport(sport_name); skills = []
    for s in cfg["skills"]:
        mine = [o for o in obs if o.skill == s["id"]]
        use = [o for o in mine if o.polarity and status(o) == "tested"]
        good, bad = sum(o.polarity > 0 for o in use), sum(o.polarity < 0 for o in use)
        conf = sum(measured(o) for o in use) / len(use) if use else 0.
        L = level(good, bad, s["min"], s["target"], conf)
        need = max(0, s["min"] - good - bad)
        unk = sum(o.polarity == 0 and o.type == "shot" for o in mine)
        ex = sum(o.polarity != 0 and status(o) != "tested" for o in mine)
        if L["level"] == "insufficient":
            why = f"Not enough yet: {good + bad} of the {s['min']} {s['unit']} it takes to say anything."
        else:
            why = f"{good} of {good + bad} {s['unit']} {s['good']}."
        if unk: why += f" {unk} more had no visible result and are not counted."
        skills.append(dict(id=s["id"], label=s["label"], good=good, bad=bad, unknown=unk, experimental=ex, mean_conf=round(conf, 3), need=need, target=s["target"], summary=why, blind=s["blind"], **L))
    rows = []
    for o in obs: rows.append({**o.json(), "conf": round(measured(o), 2), "status": status(o)})
    tracked = coverage.get("confirmed_s", 0.)
    withheld = tracked < 20 or coverage.get("number_reads", 0) + coverage.get("human", 0) == 0
    if withheld:
        for s in skills: s.update(level="insufficient", confidence="none", rate=None, lo=None, hi=None)
    return dict(sport=sport_name, coverage=coverage, skills=skills, observations=rows, withheld=withheld,
                strengths=[s["id"] for s in skills if s["level"] == "strength"],
                priorities=[s["id"] for s in sorted(skills, key=lambda s: (s["rate"] or 0) - s["target"]) if s["level"] == "priority"])
