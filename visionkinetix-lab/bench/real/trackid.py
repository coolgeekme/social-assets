"""Following people on REAL games: TrackID3x3 (CC BY 4.0, https://github.com/open-starlab/TrackID3x3). Labels are boxes with a player id per frame.

Measures what matters most for "never silently switch players": does any unbroken segment contain two different people?
Download the videos from the link in their README, then:
    python bench/real/trackid.py <video> <ground_truth/.../MOT/name.txt> [--seconds 60]
"""
import argparse
import csv
import json
import sys
import tempfile
import time
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "worker"))
from vklab import models                       # noqa: E402
from vklab.identity import split               # noqa: E402
from vklab.perceive import perceive            # noqa: E402
from vklab.track import iou_matrix             # noqa: E402
from vklab.video import probe                  # noqa: E402


def score(P, labels: dict[int, list], src_fps: float, scale: float) -> dict:
    """labels: 1-based source frame -> [(player, x, y, w, h)]. Only labelled players count; referees and spectators aren't labelled."""
    segs = split(P.tracks); by = defaultdict(list); who = defaultdict(list); n = hit = 0
    for i, s in enumerate(segs):
        for o in s.obs: by[o.f].append((i, o.box))
    last: dict[int, int] = {}; cont = brk = 0
    for f, t in enumerate(P.t):
        g = labels.get(int(round(t * src_fps)) + 1)
        if not g: continue
        n += len(g); D = by.get(f, [])
        if not D: continue
        G = np.array([[x, y, x + w, y + h] for _, x, y, w, h in g], float) * scale; I = iou_matrix(G, np.array([b for _, b in D], float))
        while I.max() > .4:
            a, b = np.unravel_index(I.argmax(), I.shape); pid, sid = g[a][0], D[b][0]; hit += 1; who[sid].append(pid); I[a] = 0; I[:, b] = 0
            if pid in last: cont += last[pid] == sid; brk += last[pid] != sid
            last[pid] = sid
    q = max(3, int(.5 * P.fps)); mixed = sum(len([c for c in Counter(w).values() if c >= q]) > 1 for w in who.values()); wrong = sum(len(w) - max(Counter(w).values()) for w in who.values())
    return dict(seconds=round(P.t[-1], 1), labelled_boxes=n, found=round(hit / max(1, n), 3), segments=len(who), segments_with_two_people=mixed, frames_on_the_wrong_person=round(wrong / max(1, hit), 4), breaks_per_player_minute=round(brk / max(1e-9, (cont + brk) / P.fps / 60), 1))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("video"); ap.add_argument("labels"); ap.add_argument("--seconds", type=float, default=60); ap.add_argument("--fps", type=float, default=15); o = ap.parse_args()
    pr = probe(o.video); L = defaultdict(list)
    for r in csv.reader(open(o.labels)):
        if r: L[int(float(r[0]))].append((int(float(r[1])), *map(float, r[2:6])))
    with tempfile.TemporaryDirectory() as w:
        t0 = time.time(); P, _ = perceive(o.video, replace(pr, duration=min(pr.duration, o.seconds)), models.detector(1), Path(w), o.fps)
        R = dict(video=Path(o.video).name, **score(P, L, pr.fps, P.size[0] / pr.width), seconds_per_film_second=round((time.time() - t0) / P.t[-1], 2))
    print(json.dumps(R, indent=1)); d = HERE.parent / "results/trackid3x3"; d.mkdir(parents=True, exist_ok=True); (d / f"{Path(o.video).stem}.json").write_text(json.dumps(R, indent=1) + "\n")


if __name__ == "__main__": main()
