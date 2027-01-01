"""What a play type has to prove before it may touch an athlete's skills."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bench"))
from run import verdicts      # noqa: E402


def calls(good, bad, fn=0):
    """(right, calls) each way, all of them clear-cut."""
    (gr, gn), (br, bn) = good, bad
    c = dict(right=gr + br, wrong=gn + bn - gr - br, good_right=gr, good_calls=gn, bad_right=br, bad_calls=bn, tp=gn + bn, fn=fn)
    return {**c, **{"clear_" + k: v for k, v in c.items()}}


def test_accurate_both_ways_counts():
    assert verdicts({"shot": calls((12, 13), (7, 8))})["shot"]["status"] == "tested"


def test_always_saying_good_does_not_count():
    assert verdicts({"on_ball_defense": calls((30, 30), (0, 0))})["on_ball_defense"]["status"] == "experimental"
    assert verdicts({"on_ball_defense": calls((40, 40), (2, 6))})["on_ball_defense"]["status"] == "experimental"


def test_too_few_or_too_wrong_does_not_count():
    assert verdicts({"shot": calls((6, 6), (6, 6))})["shot"]["status"] == "experimental"
    assert verdicts({"shot": calls((12, 17), (8, 11))})["shot"]["status"] == "experimental"


def test_one_way_types_pass_only_as_a_pair():
    still, cut = calls((0, 0), (20, 20)), calls((16, 18), (0, 0))
    assert verdicts({"static": still, "cut": calls((1, 6), (0, 0))})["static"]["status"] == "experimental"
    v = verdicts({"static": still, "cut": cut}); assert v["static"]["status"] == v["cut"]["status"] == "tested"


def test_unclear_calls_are_ignored():
    c = calls((12, 13), (7, 8)); c["wrong"] += 40
    assert verdicts({"shot": c})["shot"]["status"] == "tested"
