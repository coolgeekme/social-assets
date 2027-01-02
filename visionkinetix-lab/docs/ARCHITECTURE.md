# How it works and why

```
Browser (PWA) ── Next.js on Vercel or your computer ── PostgreSQL (Neon or local)
      │                        │                              │
      │ film, in parts         │ job row                      │ claims the job
      └──────► temporary storage ◄─────────────────── Worker (Python, CPU)
               your disk, or a private bucket         deletes the film when done
```

The web app never touches video content. It takes in the file, writes a job and shows progress. The worker does the analysis and can run on a different machine from the web app.

## The pipeline

| Stage | What happens | Why this way |
|---|---|---|
| 1. See | YOLOX-S finds people in two overlapping tiles, 15 times a second. A small extra layer finds the ball and rim | General detectors miss most game-size basketballs and don't know what a rim is |
| 2. Follow | Camera motion is removed, then people are linked frame to frame. Every moment a switch was possible is recorded | The tracker isn't trusted across an overlap. Identity has to be earned again on the other side |
| 3. Identify | Jersey numbers are read at many moments and combined with uniform, shoe and sleeve color | Only a number or your own pick can confirm someone. Colors can support or rule out, never confirm alone |
| 4. Understand | The ball's path, who controls it and where the rim is become shots, passes, drives, turnovers and defense | Explicit rules can be checked against the film. A result that wasn't seen is "unknown", not a guess |
| 5. Assess | Good and bad plays are counted per skill with an 80% interval | Few plays means no level. Only clear-cut plays count, and only from play types that passed the benchmark for both good plays and mistakes |

### Never silently switching players

A track is cut into segments at every risky moment: an overlap, a jump, a camera cut. Each segment gets its own odds of being your athlete, and the odds decay at each risk point. Above 95% it's confirmed and counts. Between 70% and 95% it shows as "probably" and doesn't count. Everything else is left out. If too little is confirmed, the app shows a few photos and asks once.

## Main tradeoffs

| Choice | Instead of | Gain | Cost |
|---|---|---|---|
| Local CPU models | A video-understanding API | Youth film never goes to an AI company, and no fees | Slower, and misses subtle plays |
| Explicit play rules | A learned action model | Explainable, and honest about what wasn't seen. No labeled youth film needed | Only covers plays someone wrote a rule for |
| Synthetic games for the benchmark | Broadcast datasets | Exact truth for every frame, no licence or privacy problem | Cleaner than a real gym. Real accuracy is still unmeasured |
| Levels (strength, developing, priority) | A 0 to 100 rating | Doesn't pretend to precision | Less shareable |
| Job queue in PostgreSQL | Redis or a hosted queue | One less service, and jobs commit together with their data | Fine for thousands of jobs a day, not millions |
| Shrinking film on the family's device | Shrinking it on the server | The big file never travels or sits on our disk, and sound and location never leave the phone | The page has to stay open while it works. Old browsers can't do it, so they send the full file |
| Cutting only the ends of a film | Picking out separate clips | One start time keeps every timestamp right in the family's own copy | Bench time in the middle still gets analyzed |

Pose estimation was tested and left out. At game-film size, wrist positions were too far off to judge shooting form. See [BENCHMARK.md](BENCHMARK.md).

## Film and privacy

| When | What is deleted |
|---|---|
| Analysis succeeds | Film, frames, player crops and working files, before the report appears. The report shows a receipt |
| Analysis fails | Kept 24 hours so "Try again" works, then deleted |
| You stop it or delete it | Right away |
| An upload is abandoned | After 3 days |
| Nobody answers the player question | After 7 days |

Kept: the assessment, timestamps, one-line play notes and recommendations. No images.

- Parents own athlete profiles and give consent. Athlete logins are by invite and can't add or delete film.
- Passwords use scrypt. Session tokens are stored hashed. Every query is scoped to the family.
- Uploaded files are untrusted. FFmpeg may only open plain video formats, can't follow links to other files, gets no passwords or keys, and is stopped if it hangs. In Docker the analyzer can only write to the film folder.
- The worker makes no network calls apart from downloading the model once, and fetching a Dropbox or Drive link you gave it.

## Links

| Link | What happens |
|---|---|
| Dropbox or Google Drive file | The worker downloads it if the link is open to anyone who has it. No password or sign-in is attempted |
| YouTube or Hudl | Saved as a reference only. Their terms don't allow downloading. Export the original and upload it |

## Jobs

One row per job with a lease the worker renews. If a worker dies, another picks the job up after the lease ends and continues from the last checkpoint. Families with nothing running go first. Three attempts, then it fails with a plain reason. Progress is real: it's the share of frames processed.

## Adding a sport

1. Add `sports/<sport>.json`: positions, skills, targets, drills, search words.
2. Write a class with `observe(ctx)` that turns tracks into observations, and register it in `worker/vklab/sports/`.
3. Add a benchmark split. Until its play types pass, nothing it says affects the feed.

`pickleball.json` and `swimming.json` exist to show the shape. Neither has an analyzer, and the app says so.
