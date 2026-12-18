"""Does the opponent change how many points a player scores? "Coach mode", tested before it is used.

    python research/matchups.py

For every game a regular played, the model's points per game from the games before it is the baseline.
Then four things a coach would look at, all known the morning of the game:
  - how many fantasy points the opponent has allowed per game so far (pace and defence together),
  - the same, only to players of his position (guards, forwards, centres),
  - home or away,
  - the second night of a back-to-back.
The effects are fitted on the tuning seasons and scored on the exam seasons, which they never saw.
It writes results/matchups.json.
"""
import bisect
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from title_odds import data                   # noqa: E402
from title_odds.backtest import EXAM          # noqa: E402
from title_odds.fit import TUNE               # noqa: E402
from title_odds.league import Season          # noqa: E402
from title_odds.model import points_per_game  # noqa: E402

PRIOR = 10          # games of league average mixed into a team's record, so November is not all noise
FEATURES = ["opponent", "opponent_vs_position", "home", "back_to_back"]


def group(pos):
    return "C" if pos.startswith("C") else "G" if pos.startswith(("G", "PG", "SG")) else "F"


def rows(year):
    raw = data.season(year, verbose=False)
    s = Season(year, raw=raw)
    home = {(pid, g[0]): g[3] for pid, p in raw.items() for g in p["games"]}
    allowed, played = {}, {}                      # allowed[(team, group or None)][day] = points; played[team] = days
    for pl in s.players.values():
        for day, team, opp, _, pts in pl.games:
            for k in ((opp, None), (opp, group(pl.pos))):
                allowed.setdefault(k, {}).setdefault(day, 0.0)
                allowed[k][day] += pts
            played.setdefault(team, set()).add(day)
    table = {}
    for k, by_day in allowed.items():
        days = sorted(by_day)
        sums = [0.0]
        for d in days:
            sums.append(sums[-1] + by_day[d])
        table[k] = (days, sums)

    def per_game(key, day):
        days, sums = table.get(key, ([], [0.0]))
        n = bisect.bisect_left(days, day)
        return sums[n], n

    def league(day, g=None):
        total = games = 0
        for (team, grp), _ in table.items():
            if grp == g:
                t, n = per_game((team, grp), day)
                total, games = total + t, games + n
        return total / games if games else None

    out, cache = [], {}
    for pid, pl in s.players.items():
        for k, (day, team, opp, _, pts) in enumerate(pl.games):
            past = pl.games[:k]
            if len(past) < 10 or day < 21:
                continue
            base = points_per_game(past, pl.prev)
            if base < 5:
                continue
            g = group(pl.pos)
            if day not in cache:
                cache[day] = {None: league(day), "G": league(day, "G"), "F": league(day, "F"), "C": league(day, "C")}
            avg = cache[day]
            t, n = per_game((opp, None), day)
            tp, np_ = per_game((opp, g), day)
            if not avg[None] or not avg[g]:
                continue
            opp_all = (t + PRIOR * avg[None]) / (n + PRIOR) / avg[None] - 1
            opp_pos = (tp + PRIOR * avg[g]) / (np_ + PRIOR) / avg[g] - 1
            x = [opp_all, opp_pos - opp_all, 1.0 if home.get((pid, s.date(day).isoformat())) else 0.0,
                 1.0 if day - 1 in played.get(team, ()) else 0.0]
            out.append((base, pts, x))
    return out


def fit(sample):
    """Least squares for actual - base = base * (b . x + c), one small linear system."""
    n = len(FEATURES) + 1
    a = [[0.0] * n for _ in range(n)]
    v = [0.0] * n
    for base, pts, x in sample:
        z = [base * xi for xi in x] + [base]
        for i in range(n):
            v[i] += z[i] * (pts - base)
            for j in range(n):
                a[i][j] += z[i] * z[j]
    for i in range(n):                            # Gauss-Jordan, n is 5
        p = max(range(i, n), key=lambda r: abs(a[r][i]))
        a[i], a[p], v[i], v[p] = a[p], a[i], v[p], v[i]
        for r in range(n):
            if r != i:
                f = a[r][i] / a[i][i]
                a[r] = [x - f * y for x, y in zip(a[r], a[i])]
                v[r] -= f * v[i]
    return [v[i] / a[i][i] for i in range(n)]


def score(sample, b):
    err0 = err1 = sq0 = sq1 = 0.0
    for base, pts, x in sample:
        adj = base * (1 + sum(bi * xi for bi, xi in zip(b, x)) + b[-1])
        err0, err1 = err0 + abs(pts - base), err1 + abs(pts - adj)
        sq0, sq1 = sq0 + (pts - base) ** 2, sq1 + (pts - adj) ** 2
    n = len(sample)
    return {"games": n, "miss_before": round(err0 / n, 3), "miss_after": round(err1 / n, 3),
            "better_by": f"{(1 - err1 / err0):.2%}", "rmse_before": round(math.sqrt(sq0 / n), 3), "rmse_after": round(math.sqrt(sq1 / n), 3)}


def main():
    tune = [r for y in TUNE for r in rows(y)]
    b = fit(tune)
    exam = [r for y in EXAM for r in rows(y)]
    spread = sorted(x[0] for _, _, x in exam)
    lo, hi = spread[len(spread) // 10], spread[9 * len(spread) // 10]
    out = {"effects": dict(zip(FEATURES + ["constant"], [round(x, 4) for x in b])),
           "opponent_range": f"easiest tenth {hi:+.1%}, hardest tenth {lo:+.1%} points allowed",
           "tuning": score(tune, b), "exam": score(exam, b)}
    (ROOT / "results" / "matchups.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
