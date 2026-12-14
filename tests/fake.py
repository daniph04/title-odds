"""A tiny invented NBA, so the tests need no downloads."""
import datetime as dt
import random

from title_odds.league import Season

TEAMS = [f"T{k}" for k in range(12)]
POS = ["PG", "SG", "SF", "PF", "C"]


def raw(year, seed):
    rng = random.Random(seed)
    start = dt.date(year - 1, 10, 24)
    start -= dt.timedelta(days=start.weekday())
    games = []
    for d in range(0, 168, 2):
        order = TEAMS[:]
        rng.shuffle(order)
        games += [((start + dt.timedelta(days=d)).isoformat(), order[i], order[i + 1]) for i in range(0, 12, 2)]
    players = {}
    for t, team in enumerate(TEAMS):
        for k in range(15):
            skill, rows = 24 - 1.3 * k + random.Random(t * 100 + k).uniform(-3, 3), []
            for date, a, b in games:
                if team in (a, b) and rng.random() < 0.8:
                    pts = max(0, round(rng.gauss(skill, 5)))
                    rows.append([date, team, b if team == a else a, int(team == a), 30, pts, 5, 3, 1, 1, 2,
                                 pts // 2, pts, 2, 3, 1])
            players[f"{t}-{k}"] = {"name": f"Player {t} {k}", "pos": POS[k % 5], "games": rows, "official": len(rows)}
    return players


def season(year=2030, change=lambda r: r):
    return Season(year, raw=change(raw(year, year)), prev=raw(year - 1, year - 1))
