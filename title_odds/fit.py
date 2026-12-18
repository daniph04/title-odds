"""Fit every constant the model uses, on the tuning seasons only, and write params.json.

    python -m title_odds fit

The exam seasons in backtest.py are never opened here.
"""
import itertools
import json
import math
from multiprocessing import Pool
from pathlib import Path

from .league import Season
from .model import bucket, points_per_game
from .replay import Board, League
from .sim import weekly_means

TUNE = (2025, 2026)
CUTS = (4, 8, 12, 16)


def solve(a, b):
    """Small linear system by Gauss-Jordan."""
    n = len(b)
    m = [row[:] + [x] for row, x in zip(a, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(m[k][i]))
        m[i], m[p] = m[p], m[i]
        for k in range(n):
            if k != i:
                f = m[k][i] / m[i][i]
                m[k] = [u - f * v for u, v in zip(m[k], m[i])]
    return [m[i][n] / m[i][i] for i in range(n)]


def least_squares(rows):
    """rows: [(x vector, y, weight)]"""
    k = len(rows[0][0])
    a, b = [[0.0] * k for _ in range(k)], [0.0] * k
    for x, y, w in rows:
        for i in range(k):
            b[i] += w * x[i] * y
            for j in range(k):
                a[i][j] += w * x[i] * x[j]
    return solve(a, b)


def samples(season, weeks=range(3, 20), top=170):
    """(past games, last season, future games, schedule ahead, streak, rate) for fantasy-relevant players."""
    end = season.weeks[-1][-1]
    for w in weeks:
        cut, pool = season.weeks[w][0], []
        for pl in season.players.values():
            past = pl.before(cut)
            if len(past) >= 3:
                pool.append((sum(g[4] for g in past) / len(past), pl, past))
        pool.sort(key=lambda x: -x[0])
        for _, pl, past in pool[:top]:
            days = season.sched[season.team_of(pl, cut)]
            done = [d for d in days if d < cut]
            yield {"pl": pl, "cut": cut, "past": past, "prev": pl.prev,
                   "next": [g for g in pl.games if cut <= g[0] <= end],
                   "ahead": sorted(d for d in days if cut <= d <= end),
                   "streak": sum(d > past[-1][0] for d in done), "rate": min(1.0, len(past) / len(done))}


def error(rows, predict, horizon):
    """Mean absolute error of the per-game average over the next `horizon` days, weighted by games."""
    e = n = 0
    for r in rows:
        y = [g[4] for g in r["next"] if g[0] < r["cut"] + horizon]
        if len(y) >= 3:
            e += abs(predict(r) - sum(y) / len(y)) * len(y)
            n += len(y)
    return e / n


def fit_points(rows):
    best = None
    for a, b, c in itertools.product((0, .25, .5), (0, .3, .5), (0, 4, 8, 12, 18)):
        p = {"recent_rate": a, "recent_minutes": b, "last_season_games": c}
        e = sum(error(rows, lambda r: points_per_game(r["past"], r["prev"], p), h) for h in (28, 200))
        if best is None or e < best[0]:
            best = (e, p)
    return best[1]


def fit_availability(rows):
    out = []
    for b in range(4):
        data = []
        for r in rows:
            if bucket(r["streak"]) == b:
                played = {g[0] for g in r["next"]}
                data += [(d - r["cut"], r["rate"], d in played) for d in r["ahead"]]
        best = None
        for tau in (7, 14, 21, 28, 42, 60):
            x = (lambda h, r: (1, math.exp(-h / tau), r, r * math.exp(-h / tau))) if b == 0 \
                else (lambda h, r: (1, math.exp(-h / tau)))
            w = least_squares([(x(h, r), ok, 1) for h, r, ok in data])
            sse = sum((sum(u * v for u, v in zip(w, x(h, r))) - ok) ** 2 for h, r, ok in data)
            if best is None or sse < best[0]:
                best = (sse, {"tau": tau, **{k: round(v, 3) for k, v in zip(("far", "near", "far_rate", "near_rate"), w)}})
        out.append(best[1])
    return out


def residuals(job):
    """How far real weekly scores land from the forecast, for made-up leagues on the tuning seasons."""
    year, seeds = job
    board, out = Board(Season(year)), []
    for seed in seeds:
        lg = League(board, seed)
        while lg.week <= max(CUTS):
            if lg.week in CUTS:
                weeks = range(lg.week, len(board.season.weeks))
                score = lg.finish()[3]
                so_far = lg.scoring_so_far(weeks)
                for t in lg.teams:
                    m = weekly_means(board.at(lg.week), lg.rosters[t], weeks)
                    for kind, mean in (("noise", m), ("noise_so_far", so_far[t])):
                        out.append((kind, lg.week, [score[t][w] / mean[w] - 1 for w in weeks]))
            lg.play_week()
    return year, out


def fit_noise(jobs, kind):
    cov = {}
    for year in TUNE:
        for cut in CUTS:
            q = [r for y, res in jobs for k, c, r in res if (y, k, c) == (year, kind, cut)]
            mean = [sum(c) / len(q) for c in zip(*q)]       # shared by every team, so it cancels out
            for r in q:
                e = [x - m for x, m in zip(r, mean)]
                for i in range(len(e)):
                    for j in range(i, len(e)):
                        s = cov.setdefault((i, j), [0.0, 0])
                        s[0] += e[i] * e[j]
                        s[1] += 1
    start, drift, week = least_squares([((1, i + 1, float(i == j)), s / n, n) for (i, j), (s, n) in cov.items()])
    return {"start": round(math.sqrt(max(0, start)), 3), "drift": round(math.sqrt(max(0, drift)), 3),
            "week": round(math.sqrt(week), 3)}


def main():
    path = Path(__file__).parent / "params.json"
    old = json.loads(path.read_text())
    rows = [r for y in TUNE for r in samples(Season(y))]
    new = {"fitted_on": [f"{y - 1}-{y % 100:02d}" for y in TUNE],
           "points": fit_points(rows), "availability": fit_availability(rows), "noise": old["noise"],
           "noise_so_far": old.get("noise_so_far", old["noise"]), "returned": old.get("returned", 1),   # research/returns.py
           "context": old.get("context")}       # research/context.py
    path.write_text(json.dumps(new, indent=2) + "\n")       # the noise step reads these back
    with Pool() as pool:
        jobs = pool.map(residuals, [(y, range(k, 80, 8)) for y in TUNE for k in range(8)])
    for kind in ("noise", "noise_so_far"):
        new[kind] = fit_noise(jobs, kind)
    rows = [(d - r["cut"], d in {g[0] for g in r["next"]}) for r in rows for d in r["ahead"]]
    new["share_played"] = round(sum(ok for _, ok in rows) / len(rows), 3)      # the one-number rival
    path.write_text(json.dumps(new, indent=2) + "\n")
    print(path.read_text())


if __name__ == "__main__":
    main()
