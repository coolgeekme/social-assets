# VisionKinetix Lab

Upload a game. The app finds your athlete, logs what they did with timestamps, and turns that into a vertical feed of training videos and drills.

It's a working prototype for one basketball athlete. Film is analyzed on your own computer and deleted afterward.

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
| Upload from a browser | Nothing extra. Uploads resume after a dropped connection or a closed tab |
| Skip the upload for a 15 GB file | Set `VK_INBOX_DIR` to the folder it's in. It's read in place and never deleted |
| Analyze without the web app | `python -m vklab analyze game.mp4 --number 23 --team white --opponent red` |
| Go faster | `--fps 10` is about a third faster and misses more passes |

## What works

### Works, and has been tested

| Part | How it was tested |
|---|---|
| Parent and athlete accounts, invites, athlete profile | Automated browser test, plus a check that one family can't open another's film |
| Upload that resumes | 15 GB file through a real browser, with the server killed partway and the tab closed and reopened. The result matched byte for byte |
| Film analysis with real progress | Automated browser test with a real film, start to finish |
| One-time "which one is yours?" question | Same test. It only appears when the jersey couldn't be read well enough |
| Film and frames deleted after the report | Checked on disk after success, cancel and a crash. If a job fails, the film is kept for a day so you can retry, then deleted |
| Skill levels, feed, drills and goals built from plays | Automated tests, plus three computer-generated games |

### Accuracy on computer-generated games

Being rescored on a larger set of games. The latest numbers are in [bench/results/test.md](bench/results/test.md).

### Built, but not proven

| Part | What's missing |
|---|---|
| Accuracy on real gym film | No labeled real games scored yet |
| Dropbox and Google Drive links | Tested against a stand-in server, not the real sites |
| Online storage (S3) | Tested against an emulator, not a real bucket |
| YouTube videos in the feed | Chosen from search results. This machine couldn't reach YouTube, so run `npm run verify:content` once. It hides any that are gone or can't be embedded |
| Vercel and Neon | Not deployed |
| Full-length games | The longest film analyzed end to end was 78 seconds |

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

Not done yet, because it costs money and would move youth film off your computer. The pieces are ready:

1. **Neon:** create a database and use its pooled address as `DATABASE_URL`.
2. **Vercel:** set the root directory to `visionkinetix-lab/web` and turn on "Include files outside the root directory". Set `APP_URL` and `CRON_SECRET`.
3. **Storage:** Vercel can't receive large uploads, so it needs a private S3-compatible bucket (`STORAGE=s3`). This is the step that puts film on a third party's servers.
4. **Worker:** can stay on your own computer and connect to the same database and bucket.

## More

- [How it works and why](docs/ARCHITECTURE.md)
- [How accuracy is measured](docs/BENCHMARK.md) and the [results](bench/results/test.md)
- [Licences and sources](docs/LICENSES.md)
