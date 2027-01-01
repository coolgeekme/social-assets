import json

import pytest

from vklab import assess as A
from vklab.sports.base import Observation

VEC = json.loads((A.ROOT / "fixtures/assess_vectors.json").read_text())


@pytest.fixture(autouse=True)
def tested(monkeypatch): monkeypatch.setattr(A, "RELIABILITY", {k: dict(status="tested") for k in ("shot", "pass", "static")})


@pytest.mark.parametrize("v", VEC, ids=lambda v: f"{v['good']}-{v['bad']}")
def test_shared_vectors(v): assert A.level(v["good"], v["bad"], v["min"], v["target"], v["conf"]) == v["out"]


def shots(made, missed, unknown=0, skill="shooting"):
    return [Observation("shot", i, i + 1, skill, p, .8, o) for i, (p, o) in enumerate([(1, "made")] * made + [(-1, "missed")] * missed + [(0, "unknown")] * unknown)]


COV = dict(confirmed_s=300., number_reads=5, human=0)
def skill(r, k): return next(s for s in r["skills"] if s["id"] == k)


def test_too_few_plays_gives_no_level():
    s = skill(A.assess(shots(1, 2), COV, "basketball"), "shooting"); assert s["level"] == "insufficient" and s["rate"] is None and s["need"] == 1


def test_bad_shooting_night_is_a_priority(): assert "shooting" in A.assess(shots(1, 9), COV, "basketball")["priorities"]
def test_good_night_is_a_strength(): assert "shooting" in A.assess(shots(8, 3), COV, "basketball")["strengths"]


def test_unknown_results_are_reported_but_not_counted():
    s = skill(A.assess(shots(3, 2, 4), COV, "basketball"), "shooting"); assert (s["good"], s["bad"], s["unknown"]) == (3, 2, 4) and "4 more" in s["summary"]


def test_unproven_event_types_never_move_a_skill():
    O = [Observation("transition", i, i + 1, "transition", -1, .9) for i in range(12)]; r = A.assess(O, COV, "basketball"); s = skill(r, "transition")
    assert s["level"] == "insufficient" and s["experimental"] == 12 and all(o["status"] == "experimental" for o in r["observations"])


@pytest.mark.parametrize("cov", [dict(confirmed_s=8., number_reads=3, human=0), dict(confirmed_s=300., number_reads=0, human=0)])
def test_withheld_when_identity_is_thin(cov):
    r = A.assess(shots(1, 9), cov, "basketball"); assert r["withheld"] and not r["priorities"] and all(s["level"] == "insufficient" for s in r["skills"])


def test_every_skill_has_a_drill_with_a_measurable_goal():
    c = A.sport("basketball")
    for s in c["skills"]:
        D = [d for d in c["drills"] if d["skill"] == s["id"]]; assert D and all(d["measure"]["goal"] != d["measure"]["start"] and d["per_week"] for d in D)
