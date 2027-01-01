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

## Rules

- **Two splits.** Three `dev` games were used for tuning. Five `test` games with other seeds were only used for the final numbers.
- **Play types earn their place.** A type affects skill levels and the feed only with at least 15 calls on the test games and at least 80% of them right. Otherwise the app shows it as a play to check and it changes nothing. The result is written to `worker/vklab/reliability.json`, which the analyzer reads.
- **Borderline plays** sit within 0.12 of the cutoff that separates good from bad. They're excluded from right and wrong, and reported as seen.
- **Identity trials.** Each game is scored for the athlete, then again for every teammate, then for numbers nobody wears. The last should never confirm anyone.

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

python bench/run.py --split test --write   # about 3 minutes per game to render, 8 to analyze
python bench/real/photos.py                # about 2 minutes
```

## Next: real games

[TrackID3x3](https://github.com/open-starlab/TrackID3x3) has real 3x3 games with player boxes, team and number labels under CC BY 4.0. It's the best next test of identity. It can't test shots or passes, which aren't labeled.
