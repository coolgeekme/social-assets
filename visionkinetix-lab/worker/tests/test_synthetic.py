"""The benchmark is only as good as its truth: in every generated game the ball must move like one ball."""
import sys
from pathlib import Path

import pytest

B = Path(__file__).resolve().parents[2] / "bench"
sys.path[:0] = [str(B), str(B / "synthetic")]
pytest.importorskip("numba")
from run import GAMES      # noqa: E402


@pytest.mark.parametrize("name,spec", [(n, s) for g in GAMES.values() for n, s in g.items()])
def test_ball_never_teleports(name, spec):
    from render import build
    s = build(*spec); B = sorted(s.ball)
    end = lambda b: b[4] if b[2] == "pass" else b[3]
    for a, b in zip(B, B[1:]):
        assert abs(a[1] - b[0]) < .02, f"{name}: ball missing from {a[1]:.2f} to {b[0]:.2f}"
        if a[2] != "shot": assert b[3] == end(a), f"{name}: at {b[0]:.2f} the ball jumps from player {end(a)} to {b[3]}"


def test_splits_share_no_game():
    a, b = ({tuple(v) for v in GAMES[k].values()} for k in ("dev", "test")); assert not a & b and not {v[:2] for v in a} & {v[:2] for v in b}
