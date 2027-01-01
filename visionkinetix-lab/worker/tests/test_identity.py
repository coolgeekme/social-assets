from helpers import FPS, PROF, RED, WHITE, crowd, segs, track

from vklab.identity import CONFIRMED, PROBABLE, Profile, resolve


def run(tracks, reads=None, prof=PROF, human=None):
    S = segs(tracks + crowd(), reads)
    for s in S:
        if human and s.track.tid in human: s.human = human[s.track.tid]
    return resolve(S, prof, FPS)


def by(S, tid): return [s for s in S if s.track.tid == tid]


def test_clear_number_confirms():
    S = run([track(1, 600)], [(1, 1., "23", .9), (1, 3., "23", .9)])
    assert by(S, 1)[0].status == CONFIRMED


def test_color_and_shoes_alone_never_confirm():
    T = track(1, 600); S = segs([T] + crowd())
    for s in S: s.shoe = .9 if s.track.tid == 1 else 0.
    assert all(s.status != CONFIRMED for s in resolve(S, PROF, FPS))


def test_wrong_number_is_never_the_athlete():
    S = run([track(1, 600)], [(1, 1., "32", .9), (1, 3., "32", .9)])
    assert by(S, 1)[0].p < .05


def test_partial_read_is_not_a_conflict():
    """'2' is what '23' looks like half turned away. It must not rule the athlete out."""
    S = run([track(1, 600)], [(1, 1., "23", .9), (1, 2., "23", .9), (1, 4., "2", .9)])
    assert by(S, 1)[0].status == CONFIRMED


def test_belief_does_not_cross_a_same_uniform_overlap_on_trust():
    """Two teammates overlap, then one of them is read as another number. The swap must be caught."""
    T = track(1, 600, risks=[(75, 2, 4.)])
    S = by(run([T], [(1, 1., "23", .9), (1, 2., "23", .9), (1, 6., "11", .9), (1, 8., "11", .9)]), 1)
    assert S[0].status == CONFIRMED and S[1].status != CONFIRMED and S[1].p < .05


def test_unverified_side_of_an_overlap_is_not_confirmed_without_evidence():
    T = track(1, 600, risks=[(75, 2, 4.)])
    S = by(run([T], [(1, 1., "23", .9), (1, 2., "23", .9)]), 1)
    assert S[0].status == CONFIRMED and S[1].status in (PROBABLE, "unknown")


def test_camera_cut_resets_identity():
    S = run([track(1, 600, b=70), track(2, 600, a=72, shot=1)], [(1, 1., "23", .9), (1, 3., "23", .9)])
    assert by(S, 1)[0].status == CONFIRMED and by(S, 2)[0].status != CONFIRMED


def test_two_people_at_once_are_never_both_the_athlete():
    R = [(1, 1., "23", .9), (1, 3., "23", .9), (2, 1., "23", .9), (2, 3., "23", .9)]
    S = run([track(1, 500), track(2, 900)], R)
    assert sum(s.status == CONFIRMED for s in by(S, 1) + by(S, 2)) == 0


def test_opponent_with_same_number_is_rejected():
    S = run([track(1, 600, RED)], [(1, 1., "23", .9)])
    assert by(S, 1)[0].status != CONFIRMED


def test_human_confirmation_anchors_when_number_unknown():
    S = run([track(1, 600)], prof=Profile(None, "white", "red", None), human={1: 1})
    assert by(S, 1)[0].status == CONFIRMED


def test_human_rejection_wins_over_color():
    S = run([track(1, 600)], human={1: -1})
    assert by(S, 1)[0].p < .05


def test_short_dropout_is_bridged_only_to_the_nearest_same_look():
    a, b = track(1, 600, b=60), track(2, 606, a=66); far = track(3, 1100, a=66)
    S = run([a, b, far], [(1, 1., "23", .9), (1, 3., "23", .9), (2, 6., "23", .9)])
    assert by(S, 2)[0].status == CONFIRMED and by(S, 3)[0].status != CONFIRMED
    assert WHITE is not None
