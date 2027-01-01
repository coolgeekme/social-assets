"""Is pose estimation reliable enough at game-film size to grade shooting form or hand use? Measures wrist error.

MediaPipe Pose Landmarker (Apache-2.0) on tracked-size player crops from a synthetic game with exact wrist positions.
usage: python bench/pose_eval.py <game.mp4> [crops]
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "worker"))
from vklab.models import HOME, _get          # noqa: E402
from vklab.video import frames, probe, work_size   # noqa: E402

URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task", "4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad")


def main():
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    v, want = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 400; G = json.load(open(Path(v).with_suffix(".json"))); rng = np.random.default_rng(0)
    lm = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(_get(HOME / "pose_landmarker_full.task", *URL))), min_pose_detection_confidence=.3)); E, H, none, n = [], [], 0, 0
    for t, im in frames(v, 2, work_size(probe(v))):
        f = G["frames"][min(len(G["frames"]) - 1, round(t * G["fps"]))]; P = [p for p in f["players"] if not p["bench"] and p["vis"] > .8 and p["infrm"] > .95]; rng.shuffle(P)
        for p in P[:3]:
            x0, y0, x1, y1 = p["box"]; h = y1 - y0; cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, .62 * h; M = np.float32([[256 / (2 * r), 0, 128 - cx * 256 / (2 * r)], [0, 256 / (2 * r), 128 - cy * 256 / (2 * r)]])
            c = cv2.warpAffine(im, M, (256, 256), flags=cv2.INTER_CUBIC); res = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(c, cv2.COLOR_BGR2RGB))); n += 1
            if not res.pose_landmarks: none += 1; continue
            L = res.pose_landmarks[0]; est = [(L[i].x * 2 * r + cx - r, L[i].y * 2 * r + cy - r) for i in (15, 16)]; w = np.array(p["wr"]).reshape(2, 2)
            E += [float(np.hypot(*(np.array(est[k]) - w[k])) / h) for k in (0, 1)]; H.append(h)
        if n >= want: break
    e = np.array(E); r = dict(crops=n, median_height_px=round(float(np.median(H))), no_pose_found=round(none / n, 3), wrist_within_5pct_height=round(float((e < .05).mean()), 3), wrist_within_10pct_height=round(float((e < .1).mean()), 3), median_error_pct_height=round(float(np.median(e)) * 100, 1))
    print(json.dumps(r, indent=1)); d = Path(__file__).parent / "results"; d.mkdir(exist_ok=True); (d / "pose.json").write_text(json.dumps(r, indent=1) + "\n")


if __name__ == "__main__": main()
