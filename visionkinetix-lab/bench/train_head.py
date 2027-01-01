"""Train the ball/rim head on frozen YOLOX-S features. CPU only, ~4 minutes, no torch.

Train data: synthetic stills (seeds 101+) and the `train` split of CC BY 2.0 Open Images photos.
Reports recall/precision on the held-out `test` photo split, which is never trained on.
"""
import argparse, json, sys, warnings
from pathlib import Path
import cv2
import numpy as np
import pandas as pd
from sklearn.neural_network import MLPClassifier, MLPRegressor

sys.path.insert(0, str(Path(__file__).parents[1] / "worker"))
from vklab.courthead import CourtHead
from vklab.detect import BALL, RIM, YoloxDetector

warnings.filterwarnings("ignore")
C = np.stack(np.meshgrid(np.arange(80), np.arange(80)), 2).reshape(-1, 2) * 8. + 4


def feats(det, img):
    c = np.full((640, 640, 3), 114, np.uint8); h, w = img.shape[:2]; c[:h, :w] = img
    return det.stack_features(det.sess.run(None, {det.name: c.transpose(2, 0, 1)[None].astype(np.float32)})[1:5])


def crop(img, s, cx, cy):
    """Scale by s and take a 640 window around (cx, cy) in source pixels."""
    h, w = img.shape[:2]; n = 640 / s
    x0, y0 = int(np.clip(cx - n / 2, 0, max(0, w - n))), int(np.clip(cy - n / 2, 0, max(0, h - n)))
    q = img[y0:y0 + int(n), x0:x0 + int(n)]
    return cv2.resize(q, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)[:640, :640], x0, y0


def main():
    ap = argparse.ArgumentParser(); A = ap.add_argument
    A("--model", required=True); A("--stills", required=True); A("--oi", required=True); A("--out", required=True); A("--mine", help="weights from a previous round: adds the negatives it gets wrong")
    o = ap.parse_args(); det = YoloxDetector(o.model); rng = np.random.default_rng(0); prev = CourtHead(o.mine) if o.mine else None
    X, Y, W, reg = [], [], [], ([], [])
    here = Path(__file__).parent

    def add(img, balls, rims, n_neg, wt):
        f = feats(det, img)
        if not np.isfinite(f).all(): print('skip: non-finite features', img.shape); return
        lab = np.zeros((len(f), 2)); ign = np.zeros((len(f), 2), bool)
        for k, objs in enumerate((balls, rims)):
            for cx, cy, d in objs:
                r = np.hypot(C[:, 0] - cx, C[:, 1] - cy); pos = r <= max(5.7, .3 * d); ign[:, k] |= (r < max(13, .8 * d)) & ~pos
                lab[pos, k] = 1
                for i in np.flatnonzero(pos): reg[k].append((f[i].copy(), [(cx - C[i, 0]) / 8, (cy - C[i, 1]) / 8, np.log(d)]))
        keep = ~ign.any(1); pos = lab.any(1) & keep; neg = np.flatnonzero(keep & ~pos)
        obj = f.std(1)[neg].astype(np.float64); pr = obj / obj.sum() if np.isfinite(obj).all() and obj.sum() > 0 else None
        take = [np.flatnonzero(pos), rng.choice(neg, min(n_neg, len(neg)), replace=False, p=pr)]
        if prev:
            h = prev.heat(f).max(1); hard = neg[h[neg] > .2]; take.append(hard[np.argsort(-h[hard])][:160])
        take = np.unique(np.concatenate(take))
        X.append(f[take]); Y.append(lab[take]); W.append(np.full(len(take), wt))

    L = json.load(open(f"{o.stills}/labels.json")); cache = Path(o.stills) / ("feats_mined.npz" if o.mine else "feats.npz")
    if cache.exists():
        z = np.load(cache); X.append(z["X"]); Y.append(z["Y"]); W.append(np.ones(len(z["X"])))
        for k in (0, 1): reg[k].extend(zip(z[f"f{k}"], z[f"t{k}"]))
        L = []
    for l in L:
        im = cv2.imread(f"{o.stills}/{l['file']}"); b = l["ball"]; s = rng.uniform(.75, 1.25)
        anchor = (b[0], b[1]) if b and rng.random() < .6 else (((l["rims"][0][0] + l["rims"][0][2]) / 2, l["rims"][0][1]) if l["rims"] and rng.random() < .7 else rng.uniform([0, 0], [1280, 720]))
        q, x0, y0 = crop(im, s, *anchor); tf = lambda x, y, d: ((x - x0) * s, (y - y0) * s, d * s)
        ins = lambda t: 2 < t[0] < q.shape[1] - 2 and 2 < t[1] < q.shape[0] - 2
        balls = [t for t in [tf(b[0], b[1], b[2] * 2)] if ins(t)] if b and b[3] > .3 else []
        add(q, balls, [t for t in (tf((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, r[2] - r[0]) for r in l["rims"]) if ins(t)], 70, 1.)
    if L: np.savez(cache, X=np.concatenate(X), Y=np.concatenate(Y), **{f"{a}{k}": np.array([r[i] for r in reg[k]]) for k in (0, 1) for i, a in enumerate("ft")})
    bb = pd.concat([pd.read_csv(f"{o.oi}/bb_{s}.csv") for s in ("validation", "test")]); bb = bb[bb.cls.isin(["Ball", "Football", "Volleyball (Ball)"]) & (bb.IsGroupOf == 0) & (bb.IsDepiction == 0)]
    RL = json.load(open(here / "real/rim_labels.json")); test = []
    for l in RL:
        im = cv2.imread(f"{o.oi}/img/{l['image_id']}.jpg"); h, w = im.shape[:2]; r = bb[bb.ImageID == l["image_id"]]
        balls = [((a.XMin + a.XMax) / 2 * w, (a.YMin + a.YMax) / 2 * h, max((a.XMax - a.XMin) * w, (a.YMax - a.YMin) * h)) for a in r.itertuples()]
        if l["split"] == "test": test.append((im, balls, l["rims"])); continue
        for obj, lo, hi in [(b, 9, 42) for b in balls] * 3 + [(m, 16, 64) for m in l["rims"]] * 8 + [(None, 0, 0)] * 2:
            s = float(np.clip(rng.uniform(lo, hi) / obj[2], .2, 2.)) if obj else rng.uniform(.5, 1.); cx, cy = (obj[:2] if obj else rng.uniform([0, 0], [w, h])); cx, cy = cx + rng.normal(0, 90) / s, cy + rng.normal(0, 90) / s
            q, x0, y0 = crop(im, s, cx, cy); q = (q * rng.uniform(.75, 1.2)).clip(0, 255).astype(np.uint8)
            if rng.random() < .5: q = q[:, ::-1].copy(); tf = lambda a: (q.shape[1] - (a[0] - x0) * s, (a[1] - y0) * s, a[2] * s)
            else: tf = lambda a: ((a[0] - x0) * s, (a[1] - y0) * s, a[2] * s)
            ins = lambda t: 0 < t[0] < q.shape[1] and -2 < t[1] < q.shape[0]
            add(q, [t for t in map(tf, balls) if ins(t)], [t for t in map(tf, l["rims"]) if ins(t)], 110, 2.)
    X, Y = np.concatenate(X).astype(np.float32), np.concatenate(Y); mu, sd = X.mean(0), X.std(0) + 1e-3
    print("samples", X.shape, "pos", Y.sum(0))
    # Oversample positives instead of class weights (sklearn MLP has none).
    idx = np.concatenate([np.arange(len(X)), np.repeat(np.flatnonzero(Y[:, 0]), 3), np.repeat(np.flatnonzero(Y[:, 1]), 4)])
    c = MLPClassifier(hidden_layer_sizes=(96,), alpha=3e-3, learning_rate_init=8e-4, batch_size=256, max_iter=14, random_state=0).fit(((X - mu) / sd)[idx], Y[idx])
    z = dict(mu=mu, sd=sd, c_w0=c.coefs_[0], c_b0=c.intercepts_[0], c_w1=c.coefs_[1], c_b1=c.intercepts_[1])
    for k in (0, 1):
        a = np.array([f for f, _ in reg[k]]); t = np.array([v for _, v in reg[k]]); m, s = t.mean(0), t.std(0) + 1e-3
        g = MLPRegressor(hidden_layer_sizes=(48,), alpha=1e-2, learning_rate_init=1e-3, max_iter=60, early_stopping=True, random_state=0).fit((a - mu) / sd, (t - m) / s)
        z |= {f"r{k}_w0": g.coefs_[0], f"r{k}_b0": g.intercepts_[0], f"r{k}_w1": g.coefs_[1], f"r{k}_b1": g.intercepts_[1], f"r{k}_m": m, f"r{k}_s": s}
    np.savez_compressed(o.out, **{k: v.astype(np.float32) for k, v in z.items()})
    # Held-out real photos, scored at film-like scale.
    for thr in (.3, .5, .7, .9):
        hd = CourtHead(o.out, thr, thr); st = {BALL: [0, 0, 0], RIM: [0, 0, 0]}
        for im, balls, rims in test:
            s = min(640 / max(im.shape[:2]), 1.); q = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA); out = list(hd(feats(det, q)))
            for cls, objs in ((BALL, balls), (RIM, rims)):
                P = sorted([p for p in out if p[4] == cls], key=lambda p: -p[3]); used = set()
                for p in P:
                    j = next((i for i, a in enumerate(objs) if i not in used and np.hypot(p[0] - a[0] * s, p[1] - a[1] * s) < max(6, .5 * a[2] * s)), None)
                    if j is None: st[cls][1] += 1
                    else: used.add(j); st[cls][0] += 1
                st[cls][2] += len(objs)
        print(f"thr {thr} | " + " | ".join(f"{n}: R={st[c][0]}/{st[c][2]} FP={st[c][1]} over {len(test)} imgs" for n, c in (("ball", BALL), ("rim", RIM))))


if __name__ == "__main__":
    main()
