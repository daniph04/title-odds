"""What the formula gets wrong, learned from its own mistakes in past seasons.

research/ml.py goes back to every Monday since 1997, asks the formula for a forecast, and trains boosted
trees on how far off it was. This file only reads the result (learned.json), so it needs nothing installed.

It deliberately does not chase this season's misses. Correcting each player by his own recent errors was
tried on the two tuning seasons and made the forecasts worse: most of a hot month is luck.
"""
import json
import math
from pathlib import Path

from .data import FIELDS
from .model import play_probability, points_per_game

PATH = Path(__file__).parent / "learned.json"
BUCKETS = 10            # chance to play, in steps of two weeks
POSITION = {"PG": 1, "G": 1.5, "SG": 2, "SF": 3, "F": 3.5, "PF": 4, "C": 5}
NAN = float("nan")


def mean(v):
    return sum(v) / len(v) if len(v) else NAN


def spread(v):
    m = mean(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))


def snapshot(s, cut, week, raw, older, sched=None, end=None, top=220):
    """One row per fantasy-relevant player, using only what was known on the morning of day `cut`.
    sched: the calendar ahead, if it is not in the season's own box scores yet."""
    sched, end = sched or s.sched, s.weeks[-1][-1] if end is None else end
    now, squads, out = [], {}, []
    for pid, pl in s.players.items():
        past = pl.before(cut)
        if len(past) < 3:
            continue
        team = s.team_of(pl, cut)
        done = [d for d in s.sched[team] if d < cut]
        streak = sum(d > past[-1][0] for d in done)
        minutes = sum(g[3] for g in past) / len(past)
        squads.setdefault(team, []).append((minutes, streak))
        now.append((sum(g[4] for g in past) / len(past), pid, pl, past, team, done, streak, minutes))
    now.sort(key=lambda x: -x[0])
    for rank, (avg, pid, pl, past, team, done, streak, smin) in enumerate(now[:top]):
        new = past[::-1]
        fp, mn = [g[4] for g in new], [g[3] for g in new]
        box = [g[4:] for g in raw[pid]["games"] if g[4] > 0 and s.day(g[0]) < cut][::-1]
        rate = min(1.0, len(past) / len(done))
        mates = sum(m for m, k in squads[team] if k > 0)
        q = older.get(pid, {}).get("games", [])
        each = [mean([g[k] for g in box]) for k in range(1, len(FIELDS) - 4)]
        x = [avg, points_per_game(past, pl.prev), rank, week, len(past), streak, rate, smin,
             mean(fp[:3]), mean(fp[:5]), mean(fp[:10]), mean(fp[:20]), spread(fp), max(fp),
             mean(mn[:3]), mean(mn[:5]), mean(mn[:10]), spread(mn[:15]), sum(fp) / sum(mn),
             sum(fp[:10]) / sum(mn[:10]), *(pl.prev or (NAN,) * 3), len(q),
             mean([s.points(g) for g in q]), POSITION.get(pl.pos, 3), mates - (smin if streak else 0),
             len(done), len([d for d in past if d[1] != team]), *each, mean([g[7] for g in box[:10]]) - each[6]]
        days = [[] for _ in range(BUCKETS)]
        for d in sched.get(team, ()):
            if cut <= d <= end and (d - cut) // 14 < BUCKETS:
                days[(d - cut) // 14].append(d)
        said = [mean([play_probability(d - cut, streak, rate) for d in b]) for b in days]
        out.append({"pid": pid, "rank": rank, "x": x, "avg": avg, "formula": x[1], "team": team, "cut": cut, "days": days, "said": said})
    return out


def unmissed(rows):
    """The same rows for the players who missed their last game or two, as if they had not: for a night off
    (research/nightoff.py). The games missed still count in the share he has played."""
    out = []
    for r in rows:
        if r["x"][5] in (1, 2):
            x, rate = [*r["x"]], r["x"][6]
            x[5] = 0
            # Each fortnight is asked with the formula's own answer for a healthy player.
            out.append({**r, "x": x, "said": [mean([play_probability(d - r["cut"], 0, rate) for d in b]) for b in r["days"]]})
    return out


def games_row(x, k, said):
    """What the second model sees: which fortnight, what the formula says, and part of the row."""
    return [k, said, *x[:13], *x[14:30]]


def total(trees, x):
    """Every tree asks the same few yes/no questions at each level, so the answers spell out a leaf."""
    s = trees["bias"]
    for questions, leaves in trees["trees"]:
        leaf = 0
        for bit, (feature, border) in enumerate(questions):
            if x[feature] > border:             # a missing number answers no
                leaf |= 1 << bit
        s += leaves[leaf]
    return s


def forecast(rows, model=None):
    """{player: [points per game, [chance to play, by fortnight]]}"""
    model = model or json.loads(PATH.read_text())
    out = {}
    for r in rows:
        chance = [min(.98, max(.02, p + total(model["games"], games_row(r["x"], k, p)))) if p == p else 0
                  for k, p in enumerate(r["said"])]
        out[r["pid"]] = [r["formula"] + total(model["points"], r["x"]), chance]
    return out
