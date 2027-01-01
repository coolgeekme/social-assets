"""The real-game tracking score must notice a silent switch."""
import sys
from pathlib import Path

from helpers import FPS, track, world

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bench/real"))
from trackid import score      # noqa: E402

AT = {1: 300, 2: 700}
LABELS = {f + 1: [(p, x - 20, 290, 40, 110) for p, x in AT.items()] for f in range(150)}


def test_clean_tracks():
    r = score(world([track(1, 300), track(2, 700)]), LABELS, FPS, 1.); assert r["found"] == 1 and r["segments_with_two_people"] == 0 and r["frames_on_the_wrong_person"] == 0


def test_silent_switch_is_caught_and_a_recorded_risk_is_not():
    jump = lambda f: 300 if f < 75 else 700
    r = score(world([track(1, jump)]), LABELS, FPS, 1.); assert r["segments_with_two_people"] == 1 and r["found"] == .5
    r = score(world([track(1, jump, risks=[(75, 1., "overlap")])]), LABELS, FPS, 1.); assert r["segments_with_two_people"] == 0
