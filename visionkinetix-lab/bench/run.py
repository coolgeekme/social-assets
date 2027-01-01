"""The accuracy benchmark. Renders the games if needed, runs the real pipeline, scores it, writes the results.

    python bench/run.py --split dev           tune on these (also --split seen)
    python bench/run.py --split test --write   report these; also rewrites worker/vklab/reliability.json

Nothing was tuned on the test split. Each game is rebuilt from its seed, so anyone can reproduce it.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import pickle
import platform
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "worker"), str(HERE / "synthetic")]
import score as SC                                              # noqa: E402
from vklab import __version__, models                           # noqa: E402
from vklab.assess import wilson                                 # noqa: E402
from vklab.identify import gather                               # noqa: E402
from vklab.identity import CONFIRMED, Profile, resolve          # noqa: E402
from vklab.perceive import perceive                             # noqa: E402
from vklab.sports.basketball import Basketball, Ctx             # noqa: E402
from vklab.video import probe                                   # noqa: E402

GAMES = {  # name: (preset, seed, possessions)
    "dev": {"dev_follow": ("follow", 11, 8), "dev_cuts": ("cuts", 21, 8), "dev_turn": ("turnovers", 41, 10),
            "dev_wide": ("wide", 31, 8), "dev_follow2": ("follow", 13, 10), "dev_turn2": ("turnovers", 44, 10),
            "dev_miss": ("mistakes", 51, 10), "dev_miss2": ("mistakes", 52, 10)},
    # Held out for the first two scorings. What they showed was then fixed, so they can't measure anything anymore.
    "seen": {"test_follow": ("follow", 12, 10), "test_cuts": ("cuts", 22, 8), "test_wide": ("wide", 32, 8), "test_turn": ("turnovers", 42, 10), "test_turn2": ("turnovers", 43, 10),
             "test_follow3": ("follow", 14, 10), "test_cuts3": ("cuts", 24, 10), "test_turn3": ("turnovers", 45, 10),
             "test_miss": ("mistakes", 53, 10), "test_miss2": ("mistakes", 54, 10), "test_miss3": ("mistakes", 55, 10), "test_miss4": ("mistakes", 56, 10)},
    # Made after the last change to the analyzer. Scored once.
    "test": {"held_miss1": ("mistakes", 61, 10), "held_miss2": ("mistakes", 62, 10), "held_miss3": ("mistakes", 63, 10), "held_miss4": ("mistakes", 64, 10),
             "held_turn1": ("turnovers", 65, 10), "held_turn2": ("turnovers", 66, 10), "held_follow": ("follow", 67, 10), "held_cuts": ("cuts", 68, 10)},
}
# A play type counts toward skills only if it clears all of these on held-out games. The last two stop a type from passing
# by always saying "good": calls of each kind, good plays and mistakes, have to hold up on their own.
GATE = dict(min_calls=15, min_right=.80, min_each=5, min_right_each=.70)
# These only ever say one thing (a cut is good, standing still is bad). Counting one without the other would tilt the skill, so they pass as a pair.
PAIRS = {"static": "cut", "cut": "static", "pass": "turnover", "turnover": "pass"}
HOURLY = .17                                 # USD, a 4-core general-purpose cloud VM; assumption, see docs/BENCHMARK.md


def game(name: str, spec, root: Path) -> Path:
    v = root / f"{name}.mp4"
    if not v.exists() or not v.with_suffix(".json").exists():
        subprocess.check_call([sys.executable, str(HERE / "synthetic/render.py"), "--preset", spec[0], "--seed", str(spec[1]), "--possessions", str(spec[2]), "--fps", "15", "--out", str(root / name)])
    return v


def profile(G: dict, number: str | None = None) -> Profile:
    p = G["profile"]; me = number is None
    return Profile(str(p["number"]) if me else number, p["team_color"], p["opponent_color"], p["shoe_color"] if me else None, p["sleeve"] if me else None, None)


def state(name: str, v: Path, G: dict, root: Path, fps: float):
    """Perception and jersey reading, cached per pipeline version so scoring can be rerun in seconds."""
    w = root / "work" / f"{name}_{fps:g}"; f = w / "state.pkl"
    if f.exists(): return pickle.loads(f.read_bytes())
    pr = probe(str(v)); prof = profile(G); t0 = time.time(); P, crops = perceive(str(v), pr, models.detector(1), w, fps, shoe_color=prof.shoe_color); t1 = time.time()
    segs = gather(P, crops, prof); t2 = time.time(); s = (P, segs, dict(film_s=pr.duration, perceive_s=t1 - t0, identify_s=t2 - t1)); f.write_bytes(pickle.dumps(s)); return s


def reset(segs, prof, fps):
    for s in segs: s.llr = 0.; s.human = 0
    return resolve(segs, prof, fps)


def evaluate(name: str, v: Path, poss: int, root: Path, fps: float) -> dict:
    G = json.loads(v.with_suffix(".json").read_text()); P, segs, tm = state(name, v, G, root, fps); T = SC.Truth(G, poss); T.dur = min(T.dur, P.t[-1])
    P.tracks = list({s.track.tid: s.track for s in segs}.values()); M = SC.match_players(T, P); prof = profile(G); out = dict(name=name, timing=tm)
    # The athlete, exactly as the product runs it.
    segs = reset(segs, prof, P.fps); t0 = time.time(); c = Ctx(P, segs); obs = Basketball().observe(c); tm["events_s"] = time.time() - t0
    out["perception"] = SC.perception(T, P, c); out["athlete"] = SC.identity(T, P, segs, M); out["end_to_end"] = SC.match(T.observations(T.target), obs)
    out["shots"] = [(round(P.t[s.f_rel], 1), s.outcome) for s in c.shots]
    # Every player in turn with perfect identity, to score play recognition on its own.
    out["events"] = SC.events_all(T, P, segs, M, c)
    # Same film, asking for each teammate's number: many more identity trials at no extra cost. Shoe colour is unknown for them.
    mates = []
    for p in T.s.players.values():
        if p.team != T.team[T.target] or p.pid == T.target: continue
        T2 = T.target; T.target = p.pid; r = SC.identity(T, P, reset(segs, profile(G, str(p.number)), P.fps), M); T.target = T2
        if r["visible_s"] > 5: mates.append(r)
    out["teammates"] = mates
    # A number nobody wears. Anything confirmed here is an invented athlete.
    worn = {str(p.number) for p in T.s.players.values()}; ghosts = [str(n) for n in (77, 48, 96, 5) if str(n) not in worn][:3]
    out["ghost_s"] = [sum(len(s.obs) for s in reset(segs, profile(G, n), P.fps) if s.status == CONFIRMED) / P.fps for n in ghosts]
    return out


def pool(R: list[dict]) -> dict:
    def total(key): t = defaultdict(Counter); [t[k].update(v) for r in R for k, v in r[key].items()]; return {k: dict(v) for k, v in sorted(t.items())}
    def ident(L): s = {k: float(sum(x[k] for x in L)) for k in ("visible_s", "confirmed_s", "confirmed_right_s", "wrong_player_s", "missed_s", "probable_right_s", "mixed_segments", "wrong_segments")}; s["found"] = 1 - s["missed_s"] / max(1e-9, s["visible_s"]); s["right_when_sure"] = 1 - s["wrong_player_s"] / max(1e-9, s["confirmed_s"]); return s
    p = {k: float(np.average([r["perception"][k] for r in R], weights=[r["perception"][w] for r in R])) for k, w in (("person_recall", "persons"), ("ball_recall", "balls"), ("ball_wrong", "balls"), ("rim_recall", "rims"))}
    t = {k: float(sum(r["timing"][k] for r in R)) for k in ("film_s", "perceive_s", "identify_s", "events_s")}; x = (t["perceive_s"] + t["identify_s"] + t["events_s"]) / t["film_s"]
    return dict(perception=p, athlete=ident([r["athlete"] for r in R]), teammates=ident([m for r in R for m in r["teammates"]]), trials=sum(len(r["teammates"]) for r in R) + len(R), ghost_s=float(sum(sum(r["ghost_s"]) for r in R)), ghosts=sum(len(r["ghost_s"]) for r in R),
                events=total("events"), end_to_end=total("end_to_end"), timing=dict(**t, seconds_per_film_second=x, half_hour_half_hours=x * 32 / 60, cloud_usd_per_half=x * 32 / 60 * HOURLY))


def verdicts(E: dict) -> dict:
    """What each play type earned. `right` = its calls that matched the truth, out of all calls it made."""
    out = {}
    for k, c in E.items():
        g = lambda n: c.get(n, 0); found, truth = g("tp"), g("tp") + g("fn"); neutral = k in ("catch", "drive")
        score = lambda q: (g(q + "tp"), g(q + "tp") + g(q + "fp")) if neutral else (g(q + "right"), g(q + "right") + g(q + "wrong") + g(q + "fp_called"))
        (right, calls), (aright, acalls) = score("clear_"), score("")
        r = right / calls if calls else None; lo = wilson(right, calls)[0] if calls else None; ways = [(g(f"clear_{w}_right"), g(f"clear_{w}_calls")) for w in ("good", "bad")]
        ok = not neutral and calls >= GATE["min_calls"] and r >= GATE["min_right"] and (k in PAIRS or all(n >= GATE["min_each"] and x / n >= GATE["min_right_each"] for x, n in ways))
        out[k] = dict(status="tested" if ok else "experimental", right=right, calls=calls, rate=None if r is None else round(r, 3), lo=None if lo is None else round(lo, 3), good=ways[0], bad=ways[1], all_right=aright, all_calls=acalls, found=found, truth=truth, recall=round(found / truth, 3) if truth else None)
    for k, mate in PAIRS.items():
        if k in out and out.get(mate, {}).get("status") != "tested": out[k]["pair_failed"] = out[k]["status"] == "tested"
    for v in out.values():
        if v.pop("pair_failed", False): v["status"] = "experimental"
    return out


def report(split: str, S: dict, V: dict, meta: dict) -> str:
    p = lambda x: "n/a" if x is None else f"{x:.0%}"; a, m, t, q = S["athlete"], S["teammates"], S["timing"], S["perception"]
    L = [f"# Benchmark results: {split} games", "", f"Generated by `python bench/run.py --split {split.split()[0]}` on {meta['date']}. Pipeline {meta['pipeline']}, {meta['fps']:g} analyzed frames per second, {meta['machine']}.",
         f"{meta['games']} computer-generated games, {t['film_s'] / 60:.1f} minutes. **These numbers don't transfer to real gym film.** See docs/BENCHMARK.md.", "", "## Who is who", "", "| | Your athlete | Each teammate in turn |", "|---|---|---|",
         f"| Time on film | {a['visible_s']:.0f} s | {m['visible_s']:.0f} s |", f"| Found and confirmed | {p(a['found'])} | {p(m['found'])} |", f"| Missed or unsure | {a['missed_s']:.0f} s | {m['missed_s']:.0f} s |", f"| **Wrong player confirmed** | {a['wrong_player_s']:.1f} s ({1 - a['right_when_sure']:.1%}) | {m['wrong_player_s']:.1f} s ({1 - m['right_when_sure']:.1%}) |",
         f"| Segments mostly the wrong player | {a['wrong_segments']:.0f} | {m['wrong_segments']:.0f} |", "", f"Asked {S['ghosts']} times for a jersey number nobody wears: {S['ghost_s']:.1f} s confirmed (should be 0).", "",
         "## What was seen", "", "| Players | Ball | Ball placed wrong | Rim |", "|---|---|---|---|", f"| {p(q['person_recall'])} found | {p(q['ball_recall'])} found | {p(q['ball_wrong'])} of placements | {p(q['rim_recall'])} found |", "",
         "## Plays", "", f"Scored on all players with known identity. Every call is shown to the athlete, but only clear-cut ones can count, and only if the type has at least {GATE['min_calls']} clear calls here with {GATE['min_right']:.0%} of them right. Good plays and mistakes must each hold up too ({GATE['min_each']} calls, {GATE['min_right_each']:.0%} right), so a type can't pass by always saying \"good\".", "", "| Play | Happened | Seen | All calls right | Clear calls right | \"Good\" right | \"Mistake\" right | Counts? |", "|---|---|---|---|---|---|---|---|"]
    for k, v in V.items(): L.append(f"| {k.replace('_', ' ')} | {v['truth']} | {v['found']} ({p(v['recall'])}) | {v['all_right']} of {v['all_calls']} | {v['right']} of {v['calls']} ({p(v['rate'])}) | {v['good'][0]} of {v['good'][1]} | {v['bad'][0]} of {v['bad'][1]} | {'yes' if v['status'] == 'tested' else 'no'} |")
    L += ["", "## Time and cost", "", "| | |", "|---|---|", f"| Compute per second of film | {t['seconds_per_film_second']:.2f} s |", f"| A 32-minute half | {t['half_hour_half_hours']:.1f} hours |", "| On your own computer | $0 in fees |", f"| Same CPU in the cloud | about ${t['cloud_usd_per_half']:.2f} at ${HOURLY:.2f} an hour (assumed price) |", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--split", default="test", choices=list(GAMES)); ap.add_argument("--only"); ap.add_argument("--fps", type=float, default=15.); ap.add_argument("--root", default=os.environ.get("VK_BENCH_OUT", str(HERE / "out"))); ap.add_argument("--write", action="store_true"); ap.add_argument("--jobs", type=int, default=3); o = ap.parse_args()
    root = Path(o.root); root.mkdir(parents=True, exist_ok=True); todo = [(n, spec) for n, spec in GAMES[o.split].items() if not o.only or n in o.only.split(",")]
    for n, spec in todo:                         # one at a time, so the timing is what one computer really takes
        v = game(n, spec, root); G = json.loads(v.with_suffix(".json").read_text()); t = time.time(); state(n, v, G, root, o.fps); print(f"{n}: analyzed ({time.time() - t:.0f}s)", flush=True)
    with mp.get_context("spawn").Pool(min(o.jobs, len(todo))) as pl: R = pl.starmap(evaluate, [(n, root / f"{n}.mp4", spec[2], root, o.fps) for n, spec in todo], chunksize=1)
    for r in R: a = r["athlete"]; print(f"{r['name']}: found {a['recall']:.0%}, wrong player {a['wrong_player_s']:.1f}s, {sum(v for k, v in r['timing'].items() if k != 'film_s') / r['timing']['film_s']:.1f}x film time", flush=True)
    def write(name: str, R: list[dict], title: str) -> dict:
        S = pool(R); V = verdicts(S["events"]); meta = dict(date=time.strftime("%Y-%m-%d"), pipeline=__version__, fps=o.fps, games=len(R), machine=f"{os.cpu_count()} CPU cores, no GPU, {platform.system()} {platform.machine()}"); text = report(title, S, V, meta); print(text)
        if o.write:
            d = HERE / "results"; d.mkdir(exist_ok=True); (d / f"{name}.md").write_text(text)
            (d / f"{name}.json").write_text(json.dumps(dict(meta=meta, gate=GATE, summary=S, verdicts=V, games=[dict(name=r["name"], athlete=r["athlete"], perception=r["perception"], timing=r["timing"]) for r in R]), indent=1, default=float))
        return V
    V = write(o.split, R, o.split)
    if o.write and o.split == "test" and not o.only: (HERE.parent / "worker/vklab/reliability.json").write_text(json.dumps({k: {x: v[x] for x in ("status", "right", "calls", "rate", "recall")} for k, v in V.items()}, indent=1) + "\n")


if __name__ == "__main__": main()
