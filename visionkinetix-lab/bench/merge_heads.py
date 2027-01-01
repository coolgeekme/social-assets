"""Fold two trained heads into one file: same maths as averaging their logits, one forward pass.

Round 1 finds more balls, round 2 (trained on round 1's mistakes) raises far fewer false ones.
Averaging keeps most of both. usage: merge_heads.py r1.npz r2.npz out.npz
"""
import sys
import numpy as np

a, b = (dict(np.load(p)) for p in sys.argv[1:3]); out = dict(mu=np.zeros_like(a["mu"]), sd=np.ones_like(a["sd"]))
for p in ("c_", "r0_", "r1_"):
    w0, b0, w1, b1 = [], [], [], 0
    for z in (a, b):
        w0.append(z[p + "w0"] / z["sd"][:, None]); b0.append(z[p + "b0"] - (z["mu"] / z["sd"]) @ z[p + "w0"])
        s, m = (z[p + "s"], z[p + "m"]) if p != "c_" else (1., 0.)        # regressors predict standardised targets
        w1.append(z[p + "w1"] * s / 2); b1 = b1 + (z[p + "b1"] * s + m) / 2
    out |= {p + "w0": np.hstack(w0), p + "b0": np.concatenate(b0), p + "w1": np.vstack(w1), p + "b1": b1}
    if p != "c_": out |= {p + "s": np.ones(3), p + "m": np.zeros(3)}
np.savez_compressed(sys.argv[3], **{k: np.asarray(v, np.float32) for k, v in out.items()})
