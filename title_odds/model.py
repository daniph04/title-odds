"""Forecasts as of one morning, using only games played before it.

Two questions per player: how many points when he plays, and how likely is he to play.
"""
import json
import math
from pathlib import Path

PARAMS = json.loads((Path(__file__).parent / "params.json").read_text())


def _recent(values, half_life):
    """Average of a newest-first list where each step back counts a little less."""
    w = t = 0.0
    for i, v in enumerate(values):
        k = 0.5 ** (i / half_life)
        w += k
        t += k * v
    return t / w


def points_per_game(past, prev, p=PARAMS["points"]):
    """Points per minute times minutes, both leaning slightly recent, pulled toward last season."""
    if not past:
        return 0.9 * prev[2] if prev else 0.0
    new = past[::-1]
    n, minutes = len(new), sum(g[3] for g in new)
    rate = p["recent_rate"] * _recent([g[4] / g[3] for g in new[:15]], 6) \
        + (1 - p["recent_rate"]) * sum(g[4] for g in new) / minutes
    mins = p["recent_minutes"] * _recent([g[3] for g in new[:10]], 4) \
        + (1 - p["recent_minutes"]) * minutes / n
    if prev and prev[0] >= 10:
        k = p["last_season_games"]
        return (rate * mins * n + prev[2] * k) / (n + k)
    return rate * mins


def shrunk_average(past, prev, games=PARAMS["points"]["last_season_games"]):
    """The season average pulled toward last season. Most of the model's edge is already in here."""
    if not past:
        return prev[2] if prev else 0.0
    total, n = sum(g[4] for g in past), len(past)
    return (total + prev[2] * games) / (n + games) if prev and prev[0] >= 10 else total / n


def bucket(streak):
    """Games missed in a row right now: 0, 1-2, 3-7, 8 or more."""
    return 0 if streak == 0 else 1 if streak < 3 else 2 if streak < 8 else 3


def play_probability(ahead, streak, rate, p=PARAMS["availability"]):
    """Chance of playing a game `ahead` days from now. Healthy players fade toward what really
    happens months later (new injuries, rest, shutdowns). Absent players recover slowly."""
    b = p[bucket(streak)]
    near = math.exp(-ahead / b["tau"])
    x = b["far"] + b["near"] * near + rate * (b.get("far_rate", 0) + b.get("near_rate", 0) * near)
    return min(0.97, max(0.02, x))


def rested(c, day, second_nights, record, end, p=PARAMS.get("rest")):
    """The learned chance to play, moved for rest (research/availability.py, checked on 2023-24 by
    research/holdout.py): a little for every game, more on the second night of a back-to-back, and much more
    in the last five weeks of the season for a team that is losing. record: (won, played) this morning."""
    if not p or not 0 < c < 1:
        return c
    x = math.log(c / (1 - c)) + p["every_game"]
    if day in second_nights:
        x += p["second_night"]
    if record and record[1] >= p["games"] and record[0] / record[1] < p["losing"] and day > end - p["late_days"]:
        x += p["late_losing"]
    return 1 / (1 + math.exp(-x))


class Forecast:
    """method: "model" is the real thing. "average" is the usual shortcut (season average, everybody
    stays healthy) and is kept as a baseline for the backtest. "ml" takes both numbers from the
    machine-learning experiment: learned = {player: [points per game, [chance to play, by fortnight]]}.
    around adds the opponent and the missing teammates to each game (context.Around)."""

    def __init__(self, season, day, method="model", learned=None, around=None):
        self.season, self.day, self.method, self.learned, self.around = season, day, method, learned or {}, around
        self._info, self._values = {}, {}

    def info(self, pid):
        """(points per game, games missed in a row, share of team games played, NBA team)"""
        if pid not in self._info:
            pl = self.season.players[pid]
            past = pl.before(self.day)
            team = self.season.team_of(pl, self.day)
            done = [d for d in self.season.sched[team] if d < self.day]
            last = past[-1][0] if past else -1
            streak = sum(d > last for d in done)
            rate = min(1.0, len(past) / len(done)) if done else 0.85
            if self.method == "average":
                mu = sum(g[4] for g in past) / len(past) if past else (pl.prev[2] if pl.prev else 0.0)
            elif pid in self.learned:
                mu = self.learned[pid][0]
            else:
                mu = points_per_game(past, pl.prev)
            self._info[pid] = (mu, streak if past or done else 0, rate, team)
        return self._info[pid]

    def mean(self, pid):
        return self.info(pid)[0]

    def values(self, pid):
        """{day: expected points} for every game left on his team's schedule."""
        if pid not in self._values:
            mu, streak, rate, team = self.info(pid)
            end = self.season.weeks[-1][-1]
            days = [d for d in self.season.sched[team] if self.day <= d <= end]
            if self.method == "average":
                self._values[pid] = {d: mu for d in days}
            elif pid in self.learned:
                chance = self.learned[pid][1]
                lift = self.around.lift(pid, mu, team, days) if self.around else {}
                self._values[pid] = {d: mu * lift.get(d, 1) * chance[min((d - self.day) // 14, len(chance) - 1)] for d in days}
            else:
                self._values[pid] = {d: mu * play_probability(d - self.day, streak, rate) for d in days}
        return self._values[pid]

    def worth(self, pid, days=28):
        """Expected points per team game over the next few weeks. Used to rank free agents."""
        v = [x for d, x in self.values(pid).items() if d < self.day + days]
        return sum(v) / len(v) if v else 0.0
