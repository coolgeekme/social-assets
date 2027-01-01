# How accuracy is measured

Results: [computer-generated games](../bench/results/test.md), [real photos](../bench/results/photos.json), [pose](../bench/results/pose.json).

**No accuracy number here comes from real game video.** The games are computer-generated. Expect real gym film to be worse until it has been checked.

## Why synthetic games

Scoring identity and play calls needs to know, for every frame, who each person is and what really happened. Public basketball footage with that much labeling is either under research-only licences or from TV broadcasts, which look nothing like a parent's camera. So the benchmark renders its own games:

- 3D people with real motion-capture movement, 10 on court plus two substitutes, playing full court
- Numbers on the front and back only, teammates with similar numbers, matching uniforms and some matching shoes
- Overlaps, substitutions, hard camera cuts, panning, motion blur and video compression
- Shots, misses, passes, steals, drives, cuts and standing around, with the exact time and player for each

Every game is rebuilt from a seed, so anyone can reproduce it. Tests check that the ball never jumps between players.

**What it doesn't have:** real gym lighting, referees, crowds near the floor, shaky hands, loose jerseys covering numbers, fouls, screens that knock people over.

## How accurate is accurate enough

| What | Bar | Why |
|---|---|---|
| Right player | 98% of confirmed time | Someone else's mistakes would become your athlete's training plan, and more film wouldn't fix it |
| Play calls that shape the feed | 80% | Enough to rank what to work on across many plays |
| A score or rating a coach would act on | 95% | Not close yet, so the app gives levels and no scores |

If mistakes are random, they blur a real weakness toward average instead of hiding it. You make up for that with film: at 90% right you need about 1.6 times as many plays as with perfect calls, at 80% about 2.8 times, at 70% about 6 times. If mistakes lean one way (missing made shots, say), no amount of film fixes it. That's why each direction is checked separately below.

## Rules

- **Separate games.** `dev` and `seen` games were used for tuning. `test` games have other seeds, were made after the last change, and were scored once.
- **Only clear-cut calls count.** For every play the analyzer also works out how much worse its story gets if someone else had the ball. Close decisions, short possessions and shots where the ball was mostly hidden are shown to the athlete but never counted.
- **Play types earn their place.** A type affects skill levels and the feed only with at least 15 clear calls on the test games and 80% of them right.
- **Both ways.** Good plays and mistakes must each have at least 5 clear calls and 70% right. Otherwise a type could pass by always saying "good". Types that only say one thing (a cut is good, standing still is bad) count only if their opposite passes too.
- **Everything else changes nothing.** It shows up as a play to check. The result is written to `worker/vklab/reliability.json`, which the analyzer reads.
- **Borderline plays** sit within 0.12 of the cutoff that separates good from bad. They're excluded from right and wrong, and reported as seen.
- **Identity trials.** Each game is scored for the athlete, then again for every teammate, then for numbers nobody wears. The last should never confirm anyone.

### Three scorings, each on games nobody had tuned on

| Scoring | Games | Shots, clear calls | On-ball defense, clear calls | What came out of it |
|---|---|---|---|---|
| 1 | 5 new | 17 of 23 (all calls) | 24 of 54 (all calls) | Added the clear-cut rule and the both-ways rule |
| 2 | The same 5 plus 7 new | 31 of 39 | 48 of 69 | Found a bug: dark blue and black uniforms were mixed up for up to a quarter of the game |
| 3 (reported) | 8 new | 29 of 32 | 34 of 37 | Nothing was changed afterward |

After each scoring, those games moved to a tuning set (`seen` in `bench/run.py`), because fixing what they showed means they can't measure anything anymore.

The uniform bug is a good example of why real film is the next step. Every early tuning game happened to be white against red, where the mistake barely shows.

## Real photos

182 openly licensed basketball photos check the parts that can be checked on stills. 52 of them were never used for training.

The result to worry about is false rims: on photos the rim detector fires on backboards, signs and raised hands more often than on rims. In video, a rim also has to be steady, seen repeatedly and above the players' heads, and only one is allowed per backboard. On a few short real clips that removed most of the false ones, but not all.

## Pose estimation

Tested to see if shooting form could be graded. At game-film size, MediaPipe Pose put the wrist within 5% of body height less than half the time, and within 10% about 60% of the time. That isn't enough to judge a release point, so the app makes no claims about form.

## Cost and time

Time is measured on a 4-core CPU with no GPU. The cloud estimate assumes $0.17 an hour for a similar machine. It leaves out storage and data transfer, and nothing was rented to check it.

## Run it

```bash
cd visionkinetix-lab
pip install -r worker/requirements-dev.txt
git clone --depth 1 https://github.com/makehumancommunity/makehuman ~/.cache/vklab-bench/makehuman
git clone --depth 1 https://github.com/una-dinosauria/cmu-mocap ~/.cache/vklab-bench/cmu-mocap

python bench/run.py --split test --write   # about 3 minutes per game to render, 3 to analyze
python bench/real/photos.py                # about 2 minutes
```

## Next: real games

[TrackID3x3](https://github.com/open-starlab/TrackID3x3) has real 3x3 games with player boxes, team and number labels under CC BY 4.0. It's the best next test of identity. It can't test shots or passes, which aren't labeled.
