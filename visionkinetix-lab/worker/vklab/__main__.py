"""python -m vklab worker | analyze <film> --number 23 --team white | models | janitor"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path


def env() -> None:
    """Share web/.env.local so there is one place to configure."""
    f = Path(__file__).resolve().parents[2] / "web/.env.local"
    for l in f.read_text().splitlines() if f.exists() else []:
        k, _, v = l.partition("=")
        if k.strip() and not k.startswith("#") and v: os.environ.setdefault(k.strip(), v.strip().strip('"'))


def main() -> int:
    env(); ap = argparse.ArgumentParser(prog="vklab"); sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("worker", help="run the background analyzer"); w.add_argument("--once", action="store_true"); w.add_argument("--fps", type=float); w.add_argument("--threads", type=int)
    a = sub.add_parser("analyze", help="analyze one local file without the web app or a database")
    a.add_argument("film"); a.add_argument("--number"); a.add_argument("--team", help="your uniform colour"); a.add_argument("--opponent"); a.add_argument("--shoes"); a.add_argument("--sleeve", choices=["left", "right", "both"]); a.add_argument("--fps", type=float, default=15.); a.add_argument("--out", help="write the full report here"); a.add_argument("--keep", help="keep working files in this folder")
    sub.add_parser("models", help="download and verify model weights"); sub.add_parser("janitor", help="run cleanup once"); o = ap.parse_args()
    if o.cmd == "models":
        from .models import REG, detector, fetch
        for n in REG: print(n, REG[n][1], fetch(n))
        detector(1)                       # also writes the prepared copy, so a read-only container never has to
        return 0
    if o.cmd == "analyze":
        from .identity import Profile
        from .pipeline import Hooks, run
        from .video import VideoError
        work = Path(o.keep or tempfile.mkdtemp(prefix="vklab-"))
        try:
            R = run(o.film, Profile(o.number, o.team, o.opponent, o.shoes, o.sleeve), "basketball", work, o.fps, Hooks(lambda s, p, m: print(f"\r{p:4.0%} {m:40}", end="", file=sys.stderr, flush=True)), ask=False)
        except VideoError as e: print(f"\n{e}", file=sys.stderr); return 2
        finally:
            if not o.keep: shutil.rmtree(work, ignore_errors=True)
        r = R.report; c = r["coverage"]
        print(f"\nConfirmed on film {c['confirmed_s']}s of {c['duration_s']}s | jersey reads {c['number_reads']} | time {sum(R.timings.values()):.0f}s")
        for s in r["skills"]: print(f"  {s['label']:20} {s['level']:13} {s['confidence']:7} {s['summary']}")
        for x in r["observations"]: print(f"  {int(x['t0'] // 60):02}:{x['t0'] % 60:04.1f}  {x['type']:16} {x['outcome'] or '':10} {format(x['conf'], '.0%') if x['conf'] else '-':>4} {x['status']:12} {x['note']}")
        if o.out: Path(o.out).write_text(json.dumps(r, indent=1))
        return 0
    from .worker import Worker
    wk = Worker(getattr(o, "fps", None), getattr(o, "threads", None))
    if o.cmd == "janitor": print("\n".join(wk.janitor()) or "nothing to clean"); return 0
    if o.once: wk.janitor(); return 0 if wk.once() else 3
    wk.loop(); return 0


if __name__ == "__main__":
    sys.exit(main())
