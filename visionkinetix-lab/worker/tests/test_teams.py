"""Telling the two uniforms apart when chest crops are full of floor and skin. Colors are the shades measured in rendered games."""
import numpy as np
import pytest

from vklab.identity import BACKDROP, Profile, Segment, assign_teams
from vklab.track import Obs, Track

SHADE = {"blue": (24, 4, -25), "black": (13, 1, 2), "white": (60, 2, 0), "red": (27, 35, 21)}


def seg(i: int, color, rng, frames: int = 40, floor=(0., .8)) -> Segment:
    """One player for 40 frames. Each chest sample is part uniform, part floor or skin."""
    obs = []
    for f in range(frames):
        m = rng.uniform(*floor); v = (1 - m) * np.array(color, float) + m * BACKDROP + rng.normal(0, (4, 2, 3)); obs.append(Obs(f, f / 15, (0, 0, 40, 120), .9, np.concatenate([v, v, v]).astype(np.float32), 0.))
    return Segment(i, Track(i, 0, obs), 0, frames)


def make(a, b, n=8, **k):
    rng = np.random.default_rng(3); return [seg(i, SHADE[a], rng, **k) for i in range(n)], [seg(50 + i, SHADE[b], rng, **k) for i in range(n)]


@pytest.mark.parametrize("a,b", [("blue", "black"), ("black", "blue"), ("white", "red"), ("red", "white")])
@pytest.mark.parametrize("told", [True, False])
def test_dark_uniforms_arent_confused_when_floor_gets_in_the_crop(a, b, told):
    A, B = make(a, b); assign_teams(A + B, Profile("7", a, b if told else None))
    assert all(s.team == 0 for s in A) and all(s.team == 1 for s in B)


def test_a_segment_that_is_all_floor_is_unknown_not_guessed():
    A, B = make("blue", "black"); rng = np.random.default_rng(5); x = seg(99, SHADE["blue"], rng, frames=6, floor=(.97, 1.))
    assign_teams(A + B + [x], Profile("7", "blue", "black")); assert x.team == -1


def test_a_referee_belongs_to_neither_team():
    A, B = make("blue", "red"); rng = np.random.default_rng(6); x = seg(99, (88, -2, -4), rng, floor=(0., .1))
    assign_teams(A + B + [x], Profile("7", "blue", "red")); assert x.team == -1


def test_matching_uniforms_give_no_team_instead_of_a_coin_flip():
    A, _ = make("black", "blue"); assign_teams(A, Profile("7", "black", "black")); assert len({s.team for s in A} - {0, -1}) == 0
