# VisionKinetix Lab

Upload a game. The app finds your athlete, logs what they did with timestamps, and turns that into a vertical feed of training videos and drills.

It's a working prototype for basketball. Film is analyzed by this software, on your computer or your server, and deleted before the report appears.

**Read this first:** play recognition has been scored only on computer-generated games. Real gym film has not been scored yet, and will likely have more mistakes. [What works and what doesn't](#what-works) is below.

## Run it

You need Node 22, Python 3.12, FFmpeg and PostgreSQL (local, or a free Neon database).

```bash
cd visionkinetix-lab

# 1. Settings. Put your database address in this file.
cp web/.env.example web/.env.local

# 2. Web app
cd web && npm ci && npm run db:migrate && npm run build && npm start     # http://localhost:3000

# 3. Analyzer, in a second terminal
cd visionkinetix-lab/worker
python3.12 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python -m vklab models      # downloads the 34 MB detector once
python -m vklab worker
```

Create a parent account, add the athlete, then submit a film. To look around first, run `npm run db:seed-demo` in `web/`. It adds a labeled demo family and prints the login.

| To do this | Use |
|---|---|
| Upload from a browser | Nothing extra. The browser shrinks the film first, then uploads it. Uploads resume after a dropped connection or a closed tab |
| Skip the upload for a 15 GB file | Set `VK_INBOX_DIR` to the folder it's in. It's read in place and never deleted |
| Analyze without the web app | `python -m vklab analyze game.mp4 --number 23 --team white --opponent red` |
| Go faster | `--fps 10` is about a third faster and misses more passes |

## What works

### Works, and has been tested

| Part | How it was tested |
|---|---|
| Parent and athlete accounts, invites, athlete profile | Automated browser test, plus a check that one family can't open another's film |
| Film made smaller on the family's own device | Real browser, 4K clip with sound and a location in it. Checked the file that reached the server: small, silent, no location. Chrome only so far, not a real phone |
| Cutting the ends off a film | Same test. Times in the report still match the family's full copy |
| Upload that resumes | 15 GB file through a real browser, with the server killed partway and the tab closed and reopened. The result matched byte for byte |
| Film analysis with real progress | Automated browser test with a real film, start to finish |
| One-time "which one is yours?" question | Same test. It only appears when the jersey couldn't be read well enough |
| Film and frames deleted after the report | Checked on disk after success, cancel and a crash. If a job fails, the film is kept for a day so you can retry, then deleted |
| Skill levels, feed, drills and goals built from plays | Automated tests, plus eight computer-generated games |

### Accuracy on computer-generated games

Eight games the analyzer had never seen, 11 minutes of film, scored once. Full results: [bench/results/test.md](bench/results/test.md).

| | Result | Bar | Shapes the feed? |
|---|---|---|---|
| Right player, when it says it's sure | 98.7% for the athlete, 98.4% across teammates | 98% | Yes |
| A jersey number nobody is wearing | Never confirmed in 24 tries | Never | Yes |
| Transition runs | 343 of 352 right (97%) | 80% | Yes |
| On-ball defense | 34 of 37 right (92%) | 80% | Yes |
| Shots, made or missed | 29 of 32 right (91%) | 80% | Yes |
| Dribbling, passes, drives, cuts, catches, closeouts, shot choice, standing still, turnovers | Mixed, or too few to prove | 80% | No. Shown as "not sure", never counted |

What it gives up to get there:

- **It finds the athlete about 55% of the time they're visible.** The rest is marked unsure.
- **It skips close calls.** It counted 32 shots when 63 were taken, and 37 on-ball defense plays when there were 82.
- **It needs full games.** The demo athlete got 15 counted plays from 11 minutes of film, enough to grade one skill.

A 32-minute half takes about 1.3 hours on a 4-core computer with no graphics card.

### Built, but not proven

| Part | What's missing |
|---|---|
| Accuracy on real gym film | No labeled real games scored yet |
| Dropbox and Google Drive links | Tested against a stand-in server, not the real sites |
| Online storage (S3) | Tested against an emulator, not a real bucket |
| YouTube videos in the feed | 56 of 58 can be embedded, checked with YouTube on January 2, 2027. The other 2 are hidden. Nobody has reviewed each one for quality. After a new install, run `npm run verify:content` once |
| Film on Vercel | The site runs on Vercel and Neon with film turned off. It needs a bucket and an analyzer before film can open |
| Email | Tested with a stand-in mail server |
| Full-length games | The longest film analyzed end to end was 91 seconds. The 15 GB test covered uploading, not analysis |

### Not possible yet

| Part | Why |
|---|---|
| Analyzing a YouTube or Hudl link directly | Neither lets other apps download the video. The link is saved and the app asks for the original file |
| Shooting form | Pose estimation was too imprecise at game-film size. [Numbers](docs/BENCHMARK.md#pose-estimation) |
| Pickleball and swimming | The sport is a plug-in, but only basketball has been written |

### Demo data

The demo family is marked "Demo data" on every screen. Its reports are real analyzer output on computer-generated games, not invented numbers. No real person is in it.

## Tests

```bash
cd worker && pip install -r requirements-dev.txt && python -m pytest          # needs PostgreSQL for the queue tests
cd web && npm test && npm run typecheck
python bench/demo.py clip && cd web && npm run e2e                            # a real browser, server, worker and film
VK_SOAK_GB=15 npx playwright test soak                                        # full-size upload with a server crash. Needs 30 GB free
```

## Put it online

[docs/DEPLOY.md](docs/DEPLOY.md) covers one server with Docker, or Vercel, Neon and a bucket. With an `https://` address, these turn on by themselves:

| Protection | What it does |
|---|---|
| Limits | 4 films a week per family, 2 at once, 50 in line across the site. Deleting a film doesn't reset the count |
| Fair line | A family with a film running waits behind families without one |
| Email | Film needs a confirmed address, and passwords can be reset, once you add an email service |
| Access code | Optional. Keeps sign-ups to people you invite |
| Folder picker | Off, so visitors can't see files on the server |

Always on: uploaded files that aren't plainly video are refused, and password guessing is slowed.

## More

- [How it works and why](docs/ARCHITECTURE.md)
- [How accuracy is measured](docs/BENCHMARK.md) and the [results](bench/results/test.md)
- [Licences and sources](docs/LICENSES.md)
