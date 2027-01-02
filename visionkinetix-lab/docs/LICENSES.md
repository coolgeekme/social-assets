# Licences and sources

Checked against each package's own metadata in January 2027. Not legal advice.

## Runs in the product

| What | Licence | Note |
|---|---|---|
| YOLOX-S weights | Apache-2.0 | Trained by Megvii on COCO. Downloaded on first use, checksum verified |
| Ball and rim layer (`weights_courthead_s.npz`) | This project | Trained on this project's synthetic stills and 130 CC BY photos |
| RapidOCR and its PP-OCR models | Apache-2.0 | |
| ONNX Runtime | MIT | |
| OpenCV | Apache-2.0 | |
| NumPy, SciPy | BSD-3-Clause | |
| psycopg | LGPL-3.0 | Used unmodified as a library |
| FFmpeg | LGPL or GPL, depending on your build | You install it. It runs as a separate program |
| Next.js, React, pg, Zod | MIT | |
| Nodemailer | MIT-0 | |
| Mediabunny | MPL-2.0 | Used as published. If you change its own files, those changes have to be shared |
| AWS SDK, boto3 | Apache-2.0 | Only used with `STORAGE=s3` |
| Lucide icons | ISC | |
| Barlow Condensed, Manrope, JetBrains Mono | OFL-1.1 | |

Ultralytics YOLO was left out on purpose. Its AGPL licence would require publishing this whole app's source or buying a commercial licence.

## Used only to build and test

| What | Licence | Note |
|---|---|---|
| MakeHuman base mesh and targets | CC0 | Bodies in the synthetic games. Only the assets are used, none of its AGPL code |
| CMU Graphics Lab Motion Capture Database | Free for all uses | Player movement. Created with funding from NSF EIA-0196217. BVH conversion by Bruce Hahne |
| 182 photos from Open Images V7 | CC BY 2.0 | Downloaded when the benchmark runs, never stored here. Every author is credited in [bench/real/ATTRIBUTION.csv](../bench/real/ATTRIBUTION.csv). Boxes are by Google, CC BY 4.0. Jersey and rim labels were added by this project |
| MediaPipe Pose | Apache-2.0 | Tested, not used in the product. See [BENCHMARK.md](BENCHMARK.md) |
| TrackID3x3 | Code Apache-2.0, data CC BY 4.0 | Real 3x3 games with labels. Three short clips from its repository were used as a visual check |
| numba, pillow, pandas, scikit-learn, moto, smtp-server, pytest, Playwright, Vitest | Permissive | |

## Training videos

The feed stores a video's ID, title, channel and our own notes. It plays through YouTube's embedded player and links to the original. Nothing is downloaded, re-hosted or edited. Ads, controls and branding stay as YouTube shows them.
