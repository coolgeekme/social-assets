"""Sport plug-in contract. A sport turns tracks of a *confirmed* athlete into observations.

To add pickleball or swimming: add sports/<name>.json (skills, cues, drills) at the repo root,
implement `SportAnalyzer`, and register it. Everything else (queue, identity, storage, feed) is shared.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Protocol


@dataclass
class Observation:
    type: str
    t0: float
    t1: float
    skill: str
    polarity: int                 # +1 did it well, -1 needs work, 0 neutral / outcome unknown
    conf: float
    outcome: str | None = None    # e.g. made / missed / unknown
    detail: dict = field(default_factory=dict)
    note: str = ""
    clear: bool = True            # False: the film left real doubt about who or what. Shown, never counted

    def json(self) -> dict:
        d = asdict(self); d["t0"], d["t1"], d["conf"], d["clear"] = round(float(self.t0), 2), round(float(self.t1), 2), round(float(self.conf), 2), bool(self.clear)      # numpy's own types can't be written as JSON
        return d


class SportAnalyzer(Protocol):
    name: str
    def observe(self, ctx) -> list[Observation]: ...
