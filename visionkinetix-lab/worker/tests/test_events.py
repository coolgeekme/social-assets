import math

import numpy as np

from helpers import FPS, RED, segs, track, world

from vklab.identity import CONFIRMED
from vklab.sports.basketball import Basketball, Ctx, wrong_basket

RIM = (900., 200.)


def analyze(tracks, ball, target=1, teams=None, F=150, rim=RIM, cuts=()):
    P = world(tracks, F, ball, rim, cuts); S = segs(tracks)
    for s in S:
        s.team = (teams or {}).get(s.track.tid, 0)
        if s.track.tid == target: s.status = CONFIRMED
    c = Ctx(P, S); return c, Basketball().observe(c)


def shot_ball(made, hold=45, fly=18):
    """In the shooter's hands at x=700, then an arc to the rim; drops through or kicks out."""
    def ball(f):
        if f < hold: return 712., 340. + 6 * math.sin(f)
        u = (f - hold) / fly
        if u <= 1: return 712 + (RIM[0] - 712 + (0 if made else 14)) * u, 320 + (RIM[1] - 6 - 320) * u - 150 * u * (1 - u)
        k = f - hold - fly
        if made: return (RIM[0], RIM[1] + 6 * k) if k < 14 else None
        return (RIM[0] + 14 + 9 * k, RIM[1] - 12 + 1.2 * (k - 4) ** 2) if k < 14 else None
    return ball


def only(obs, k): return [o for o in obs if o.type == k]


def test_made_shot():
    _, O = analyze([track(1, 700)], shot_ball(True)); s = only(O, "shot")
    assert len(s) == 1 and s[0].outcome == "made" and s[0].skill == "shooting" and abs(s[0].t0 - 45 / FPS) < .5


def test_missed_shot():
    _, O = analyze([track(1, 700)], shot_ball(False)); s = only(O, "shot")
    assert len(s) == 1 and s[0].outcome == "missed"


def test_shot_with_result_hidden_is_unknown_not_guessed():
    full = shot_ball(True)
    _, O = analyze([track(1, 700)], lambda f: full(f) if f < 62 else None); s = only(O, "shot")
    assert all(o.outcome == "unknown" and o.polarity == 0 for o in s)


def test_no_rim_in_view_means_no_shot_claim():
    _, O = analyze([track(1, 700)], shot_ball(True), rim=None)
    assert not only(O, "shot")


def test_someone_elses_shot_is_not_credited():
    _, O = analyze([track(1, 300), track(2, 700)], shot_ball(True))
    assert not only(O, "shot")


def test_unconfirmed_athlete_gets_no_events():
    _, O = analyze([track(1, 700)], shot_ball(True), target=99)
    assert O == []


def held(x, y):
    """A ball in someone's hands is never perfectly still; a logo on the wall is."""
    return lambda f: (x + 4 * math.sin(f / 2.3), y + 6 * math.sin(f / 1.7))


def pass_ball(f):
    if f < 45: return held(512., 345.)(f)
    if f < 54: u = (f - 45) / 9; return 512 + 260 * u, 345 - 10 * math.sin(u * 3)
    return held(772., 345.)(f)


def test_completed_pass_and_catch():
    T = [track(1, 500), track(2, 780)]
    _, O = analyze(T, pass_ball, 1); assert [o.outcome for o in only(O, "pass")] == ["completed"]
    _, O = analyze(T, pass_ball, 2); assert len(only(O, "catch")) == 1


def test_pass_to_opponent_is_a_turnover():
    _, O = analyze([track(1, 500), track(2, 780, RED)], pass_ball, 1, {2: 1})
    assert len(only(O, "turnover")) == 1 and not only(O, "pass")


def test_camera_cut_breaks_a_pass():
    _, O = analyze([track(1, 500), track(2, 780)], pass_ball, 1, cuts=(50,))
    assert not only(O, "pass")


def test_standing_still_off_ball():
    walk_then_stand = lambda f: 300. - 4 * max(0, 70 - f)
    _, O = analyze([track(1, walk_then_stand), track(2, 700)], held(712., 345.), 1)
    assert only(O, "static") and only(O, "static")[0].polarity == -1


def test_parked_on_the_bench_is_not_graded():
    _, O = analyze([track(1, 300), track(2, 700)], held(712., 345.), 1)
    assert not only(O, "static") and not only(O, "transition")


def test_cut_to_the_rim():
    _, O = analyze([track(1, lambda f: 520 + 9 * max(0, min(f - 30, 35))), track(2, 700, y=420.)], held(712., 365.), 1)
    assert only(O, "cut")


def test_containing_versus_getting_beaten():
    ball = held(712., 345.)
    _, O = analyze([track(1, 790), track(2, 700, RED)], ball, 1, {2: 1}); assert only(O, "on_ball_defense")[0].polarity == 1
    _, O = analyze([track(1, 610), track(2, 700, RED)], ball, 1, {2: 1}); assert only(O, "on_ball_defense")[0].polarity == -1


def test_motionless_ball_lookalike_is_ignored():
    c, O = analyze([track(1, 700)], lambda f: (712., 345.))
    assert (c.own == -1).all() and not O


def test_rim_must_be_steady_and_overhead():
    from vklab.ball import rim_tracks
    T = [track(1, 300), track(2, 700)]; n = lambda r: max(len(x) for x in rim_tracks(r))
    assert n(world(T, rim=(900., 200.))) == 1
    assert n(world(T, rim=(900., 380.))) == 0                      # at knee height
    P = world(T, rim=(900., 200.))
    for f in range(150):
        if f % 30: P.rim[f] = P.rim[f][:0]                         # flickers
    assert n(P) == 0
    P = world(T, rim=(900., 200.))
    for f in range(150): P.rim[f] = np.array([[900, 200, 30, .95], [936, 190, 30, .9]], np.float32)   # board corner beside it
    assert n(P) == 1 and rim_tracks(P)[50][0].x < 905


def test_same_player_with_a_new_track_id_did_not_pass_to_himself():
    T = [track(1, 500, b=50), track(3, 780, a=50)]                 # never on screen together
    _, O = analyze(T, pass_ball, 1); assert not only(O, "pass") and not only(O, "turnover")


def test_cut_off_feet_give_no_openness_call():
    c, O = analyze([track(1, 700, y=719.), track(2, 900, RED, y=719.)], lambda f: (lambda b: b and (b[0], b[1] + 319 if f < 45 else b[1]))(shot_ball(True)(f)), 1, {2: 1})
    assert not only(O, "shot_selection")


def test_defender_in_front_of_the_ball_does_not_steal_it():
    """Blue has it, red covers it for a second, blue still has it. That's one possession, not two steals."""
    ball = lambda f: held(512. if not 60 <= f < 75 else 560., 345.)(f)
    c, O = analyze([track(1, 500), track(2, 575, RED)], ball, teams={1: 0, 2: 1})
    assert [r.tid for r in c.runs] == [1] and not only(O, "turnover")


def test_a_real_steal_still_counts():
    ball = lambda f: held(512., 345.)(f) if f < 50 else held(712., 345.)(f) if f > 58 else (512 + 200 * (f - 50) / 8, 345.)
    c, O = analyze([track(1, 500), track(2, 725, RED)], ball, teams={1: 0, 2: 1})
    assert [r.tid for r in c.runs] == [1, 2] and len(only(O, "turnover")) == 1


def test_shot_at_the_wrong_basket_is_flagged():
    """Team 0 attacks basket 0, team 1 attacks basket 1. The fourth shot has red scoring on itself: almost surely the wrong shooter."""
    assert wrong_basket([(0, 0, 10.), (1, 1, 20.), (0, 0, 30.), (0, 1, 40.), (1, 1, 50.)]) == {3: 1}


def test_wrong_basket_rule_needs_enough_shots_and_allows_halftime():
    assert wrong_basket([(0, 0, 10.), (0, 1, 20.), (1, 1, 30.)]) == {}
    first = [(t % 2, t % 2, 60. * t) for t in range(4)]; second = [(1 - t % 2, t % 2, 1200 + 60. * t) for t in range(4)]
    assert wrong_basket(first + second) == {}
    assert wrong_basket([(None, 0, 10.), (None, 1, 20.), (None, 1, 30.), (None, 0, 40.)]) == {}      # half-court game, one basket


def test_possession_margin_is_wide_when_alone_and_thin_in_a_crowd():
    c, _ = analyze([track(1, 500)], held(512., 345.)); alone = float(np.median(c.margin))
    c, _ = analyze([track(1, 500), track(2, 524)], held(512., 345.)); crowd = float(np.median(c.margin[c.own >= 0]))
    assert alone >= 4.5 > crowd


def test_unclear_calls_never_count():
    from vklab import assess as A
    from vklab.sports.base import Observation
    old = A.RELIABILITY; A.RELIABILITY = {"shot": {"status": "tested"}}
    try:
        clear, murky = (Observation("shot", 1., 2., "shooting", 1, .8, "made", clear=k) for k in (True, False))
        assert A.status(clear) == "tested" and A.status(murky) == "experimental"
    finally: A.RELIABILITY = old


def test_a_substitute_walking_off_is_not_slow_in_transition():
    """Everyone runs the floor; one player strolls to the bench, where a teammate has been sitting all along."""
    F = 210; go = lambda f: max(0, min(f, 100) - 60)
    runners = [track(10 + i, lambda f, i=i: 150 + 60 * i + 14 * go(f), b=F) for i in range(7)]
    bench = track(30, 420, b=F, y=300.); walker = track(1, lambda f: 200 + 5 * go(f), b=F, y=300.); slow = track(2, lambda f: 200 + 5 * go(f) + 3 * max(0, f - 100) * (1 if f % 60 < 30 else .9), b=F, y=430.)
    _, O = analyze(runners + [bench, walker], None, target=1, F=F); assert not [o for o in only(O, "transition") if o.outcome == "trailing"]
    _, O = analyze(runners + [bench, slow], None, target=2, F=F); assert [o.outcome for o in only(O, "transition")] == ["trailing"]


def test_possession_toward_your_own_basket_belongs_to_the_man_you_guard():
    """White (0) attacks basket 1 and red (1) attacks basket 0 all half. Red seeming to dribble toward basket 1 is a red defender hiding the ball."""
    from types import SimpleNamespace as N
    from vklab.sports.basketball import Run
    def ctx(shots):
        c = Ctx.__new__(Ctx); F = 90; c.fps = FPS; c.P = N(t=[i / FPS for i in range(F)]); c.people = [[(7, (480, 290, 520, 400), .9), (8, (500, 290, 540, 400), .9)]] * F
        c.ball = np.tile([510., 345., 14., .9], (F, 1)); c.margin = np.full(F, 12.); c.runs = [Run(8, 0, 80)]; c.goals = [1]
        c.shots = [N(tid=t, f_rel=i, f_rim=side) for i, (t, side) in enumerate(shots)]; c._side = lambda f: f; c.team_of = lambda tid, f: {7: 0, 8: 1}[tid]; return c
    c = ctx([(7, 1), (8, 0), (7, 1)]); assert c._wrong_way() and c.runs[0].tid == 7 and c.margin[:81].max() == 0       # handed over, but never counted
    c = ctx([(7, 1)]); assert not c._wrong_way() and c.runs[0].tid == 8 and c.margin[0] == 12                           # one shot proves nothing
    c = ctx([(7, 0), (8, 1), (7, 0)]); assert not c._wrong_way() and c.runs[0].tid == 8                                 # going the right way
