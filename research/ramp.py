"""How many points does a player score in his first games back from a long absence?

    python -m research.ramp

News reports say "minutes restriction", and a language model could read that, but not in a backtest: it
already knows how old stories ended. Box scores can answer the same question without reading anything.
For regulars back from 8 or more missed team games, this compares what they scored in each game back with
what the formula expected the day before they returned. Then the same as the page would use it: against the
learned forecast of that week's Monday, and with players who missed the start of the season. The size of
the discount is fitted on the tuning seasons and graded on the exam seasons, one observation per season.
"""
import json
import statistics as st
import sys
from multiprocessing import Pool
from pathlib import Path

from title_odds.backtest import EXAM, WHOLE, by_season
from title_odds.data import CACHE, season, whole_games
from title_odds.fit import TUNE
from title_odds.league import Season
from title_odds.model import points_per_game

MISSED, MINUTES, RATE, GAMES = 8, 22, .6, 12
STEPS = ((1, 1), (2, 2), (3, 4), (5, 7), (8, 12))
OUT = Path(__file__).resolve().parent.parent / "results" / "ramp.json"


def back(year):
    """Every game back: (which one, games missed, points expected, points scored, minutes before, minutes now)"""
    s, out = Season(year), []
    for pl in s.players.values():
        for k in range(10, len(pl.games)):
            (day, team, *_), (last, old, *_) = pl.games[k], pl.games[k - 1]
            sched = sorted(d for d in s.sched[old] if d < day)
            missed, before = [d for d in sched if d > last], [d for d in sched if d <= last]
            mins = st.mean(g[3] for g in pl.games[k - 10:k])
            if old != team or len(missed) < MISSED or k / len(before) < RATE or mins < MINUTES:
                continue
            mu = points_per_game(pl.games[:k], pl.prev)
            out += [(i + 1, len(missed), mu, g[4], mins, g[3]) for i, g in enumerate(pl.games[k:k + GAMES]) if g[1] == team]
    return year, out


def games_back(s, pl):
    """{day: which game back it is} after every absence of MISSED or more team games, for regulars: 22 minutes
    a game so far, or last season if he has hardly played. Missing the start of the season counts."""
    out, n = {}, None
    for k, (day, team, *_) in enumerate(pl.games):
        last = pl.games[k - 1][0] if k else -1
        if sum(last < d < day for d in s.sched[team]) >= MISSED:
            mins = st.mean(g[3] for g in pl.games[:k]) if k >= 5 else pl.prev[1] if pl.prev and pl.prev[0] >= 15 else 0
            n = 0 if mins >= MINUTES else None
        if n is not None:
            n += 1
            if n <= GAMES:
                out[day] = n
    return out


def monday(year):
    """The same rows, but expected = what the learned forecast said on that week's Monday."""
    s, out = Season(year), []
    learned = json.loads((CACHE / f"learned_{year}.json").read_text())
    count = {pid: games_back(s, pl) for pid, pl in s.players.items()}
    for w, days in enumerate(s.weeks):
        for pid, (mu, _) in learned.get(str(w), {}).items():
            for g in s.players[pid].games:
                if days[0] <= g[0] <= days[-1] and (n := count[pid].get(g[0])):
                    out.append((n, 0, mu, g[4], 1, 1))
    return year, out


def table(rows):
    return [{"games": f"{a}-{b}" if a < b else str(a), "n": len(q), "points": round(sum(r[3] for r in q) / sum(r[2] for r in q), 3),
             "minutes": round(sum(r[5] for r in q) / sum(r[4] for r in q), 3)}
            for a, b in STEPS if (q := [r for r in rows if a <= r[0] <= b])]


def main():
    years = [y for y in EXAM if whole_games(season(y)) >= WHOLE]
    with Pool(2) as pool:
        data = dict(pool.map(back, [*TUNE, *years, max(TUNE) + 1]))
        used = dict(pool.map(monday, [*TUNE, *years]))
    tune, now = [r for y in TUNE for r in data[y]], data[max(TUNE) + 1]
    factor = {i: t["points"] for t, (a, b) in zip(table(tune), STEPS) for i in range(a, b + 1)}
    error = lambda rows, f: st.mean((r[3] - r[2] * f(r)) ** 2 for r in rows)
    first = lambda rows: [r for r in rows if r[0] <= 4]
    out = {"rule": f"{MISSED}+ team games missed, {MINUTES}+ minutes and {RATE:.0%}+ of games before",
           "tuning": table(tune), "exam": table([r for y in years for r in data[y]]), "this_season": table(now),
           "exam_long": table([r for y in years for r in data[y] if r[1] >= 20]),
           "first_4_games": {"points_by_season": by_season({y: sum(r[3] for r in first(data[y])) / sum(r[2] for r in first(data[y])) - 1 for y in years}, 3),
                             "squared_error_saved": by_season({y: 1 - error(first(data[y]), lambda r: factor[r[0]]) / error(first(data[y]), lambda r: 1) for y in years}, 4)}}
    rows = [r for y in TUNE for r in used[y]]
    step = {i: x["points"] for x, (a, b) in zip(table(rows), STEPS) for i in range(a, b + 1)}
    out["as_used"] = {"tuning": table(rows), "exam": table([r for y in years for r in used[y]])}
    for top in (7, 2, 1):           # 7 was the plan. It failed, so 2 and 1 are a second try
        early = {y: [r for r in used[y] if r[0] <= top] for y in years}
        out["as_used"][f"first_{top}"] = {
            "points": by_season({y: sum(r[3] for r in q) / sum(r[2] for r in q) - 1 for y, q in early.items()}, 3),
            "squared_error_saved": by_season({y: 1 - error(q, lambda r: step[r[0]]) / error(q, lambda r: 1) for y, q in early.items()}, 4)}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
