"""Makes the demo reports (real pipeline output on computer-generated games) and the short film the e2e test uploads.

usage: python bench/demo.py clip | reports
"""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "worker")]
from run import GAMES, game, profile, state      # noqa: E402

OUT = Path(os.environ.get("VK_BENCH_OUT", HERE / "out"))


def clip():
    v = game("dev_follow", GAMES["dev"]["dev_follow"], OUT); o = HERE / "out/e2e-clip.mp4"; o.parent.mkdir(exist_ok=True)
    subprocess.check_call(["ffmpeg", "-v", "error", "-y", "-ss", "0", "-t", "20", "-i", str(v), "-c", "copy", str(o)]); print(o)


def reports():
    from vklab import __version__
    from vklab.assess import assess
    from vklab.identity import resolve
    from vklab.pipeline import coverage
    from vklab.sports.basketball import Basketball, Ctx
    d = HERE / "results/demo"; d.mkdir(parents=True, exist_ok=True)
    for i, n in enumerate(("held_miss1", "held_follow", "held_turn1"), 1):
        v = game(n, GAMES["test"][n], OUT); G = json.loads(v.with_suffix(".json").read_text()); P, segs, tm = state(n, v, G, OUT, 15.); prof = profile(G)
        for s in segs: s.llr = 0.; s.human = 0
        segs = resolve(segs, prof, P.fps); c = Ctx(P, segs); R = assess(Basketball().observe(c), coverage(c, segs, prof, tm["film_s"]), "basketball"); R["pipeline"] = __version__
        (d / f"{i}-{n}.json").write_text(json.dumps(R, indent=1) + "\n"); print(n, [(s["id"], s["level"], s["good"], s["bad"]) for s in R["skills"]])


if __name__ == "__main__": {"clip": clip, "reports": reports}[sys.argv[1]]()
