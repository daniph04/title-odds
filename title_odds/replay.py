"""Invented fantasy leagues played on real NBA seasons.

Draft, weekly pickups and matchups are made up. Every point scored is a real box score.
"""
import json
import random

from . import context, data
from .data import CACHE
from .league import records, second_nights
from .lineup import best_lineup
from .model import PARAMS, Forecast
from .sim import bracket, seeds


def round_robin(teams, weeks, rng):
    """Everybody plays everybody, then again, until the weeks run out."""
    t, out, games = list(teams), [], []
    rng.shuffle(t)
    for _ in range(len(t) - 1):
        games.append([(t[i], t[-1 - i]) for i in range(len(t) // 2)])
        t = [t[0]] + [t[-1]] + t[1:-1]
    for k, w in enumerate(weeks):
        out += [(w, a, b) for a, b in games[k % len(games)]]
    return out


class Board:
    """Forecasts for every Monday of one season. Shared by all leagues on that season."""

    def __init__(self, season):
        self.season = season
        self._f, self._learned, self._gone, self._rest = {}, {}, None, None
        self.actual = {pid: {g[0]: g[4] for g in pl.games} for pid, pl in season.players.items()}

    def at(self, week, method="model"):
        """"full" is what the page runs: the learned forecast, opponents and teammates, and the rest rule.
        "before" is the same without the rest rule, as the page was until December 2026."""
        if (week, method) not in self._f:
            day = self.season.weeks[week][0]
            learned = self.learned(method).get(str(week)) if method in ("ml", "learned", "full", "before") else None
            around = rest = None
            if method in ("full", "before") and learned:
                self._gone = self._gone or context.missing(self.season)
                around = context.Around(self.season, day, self._gone, {p: c for p, (_, c) in learned.items()}, PARAMS["context"])
            if method == "full" and learned and PARAMS.get("rest"):
                if self._rest is None:
                    sched = self.season.sched
                    self._rest = (data.season(self.season.year), {t: set(d) for t, d in second_nights(sched).items()},
                                  max(d for v in sched.values() for d in v))
                raw, nights, end = self._rest
                rest = {"nights": nights, "record": records(self.season, raw, day), "end": end}
            self._f[week, method] = Forecast(self.season, day, method, learned, around, rest)
        return self._f[week, method]

    def learned(self, method):
        """Forecasts saved by research/ml.py or research/train.py, if it has been run for this season.
        "full" is the learned forecast with opponents and teammates on top: what the page uses."""
        method = "learned" if method in ("full", "before") else method
        if method not in self._learned:
            path = CACHE / f"{method}_{self.season.year}.json"
            self._learned[method] = json.loads(path.read_text()) if path.exists() else {}
        return self._learned[method]

    def score(self, roster, week):
        """Real points of a roster in one week. Every day the manager sees who is active and starts
        the best lineup according to what was known on Monday."""
        s, f, total = self.season, self.at(week), 0.0
        for d in s.weeks[week]:
            total += self.day(f, roster, d)
        return total

    def day(self, f, roster, d):
        c = [(pid, f.mean(pid), self.season.players[pid].slots) for pid in roster if d in self.actual[pid]]
        return sum(self.actual[pid][d] for pid in best_lineup(c, self.season.rules.slots)[1].values()) if c else 0.0


class League:
    """A league drafted on last season's numbers (plus each manager's own opinion)."""

    def __init__(self, board, seed):
        self.board, self.season = board, board.season
        self.rules = self.season.rules
        self.rng = random.Random(seed)
        self.teams = list(range(self.rules.teams))
        self.regular = [w for w in range(len(self.season.weeks)) if w not in self.season.playoff_weeks]
        self.schedule = round_robin(self.teams, self.regular, self.rng)
        self.rosters = self._draft()
        self.wins = {t: 0 for t in self.teams}
        self.points = {t: 0.0 for t in self.teams}
        self.week = 0
        self.history = []

    def _draft(self):
        pool = {pid: pl.prev[2] for pid, pl in self.season.players.items() if pl.prev and pl.prev[0] >= 15}
        pool = dict(sorted(pool.items(), key=lambda x: -x[1])[:260])
        rosters = {t: [] for t in self.teams}
        order = self.teams[:]
        self.rng.shuffle(order)
        for r in range(self.rules.roster):
            for t in (order if r % 2 == 0 else order[::-1]):
                best = max(sorted(pool)[:], key=lambda p: pool[p] + self.rng.gauss(0, 2.5))
                rosters[t].append(best)
                del pool[best]
        return rosters

    def play_week(self, pickups=True):
        """Pickups on Monday, then real scores."""
        w = self.week
        if pickups and w >= 1:
            self._pickups(w)
        score = {t: self.board.score(self.rosters[t], w) for t in self.teams}
        for k, a, b in self.schedule:
            if k == w:
                self.points[a] += score[a]
                self.points[b] += score[b]
                self.wins[a if score[a] >= score[b] else b] += 1
        self.history.append(score)
        self.week += 1

    def _pickups(self, w):
        """One move a week: drop the worst player for the best free agent if he is clearly better."""
        f = self.board.at(w)
        taken = {p for r in self.rosters.values() for p in r}
        free = sorted((p for p, pl in self.season.players.items() if p not in taken and pl.before(f.day)),
                      key=f.worth, reverse=True)[:40]
        for t in reversed(seeds(self.wins, self.points)):
            worst = min(self.rosters[t], key=f.worth)
            if free and f.worth(free[0]) > f.worth(worst) + 1.5:
                self.rosters[t].remove(worst)
                self.rosters[t].append(free.pop(0))

    def finish(self, rosters=None):
        """What really happened from this week on if nobody touched a roster again.
        Returns (champion, finalists, playoff teams, {team: {week: points}})."""
        rosters = rosters or self.rosters
        weeks = range(self.week, len(self.season.weeks))
        score = {t: {w: self.board.score(rosters[t], w) for w in weeks} for t in self.teams}
        return (*self.settle(score), score)

    def settle(self, score):
        W, P = dict(self.wins), dict(self.points)
        for w, a, b in self.schedule:
            if w >= self.week:
                P[a] += score[a][w]
                P[b] += score[b][w]
                W[a if score[a][w] >= score[b][w] else b] += 1
        top = seeds(W, P)[:self.rules.playoff_teams]
        pw, half = self.season.playoff_weeks, self.rules.round_weeks
        finalists = []
        champion = bracket(top, score, [pw[:half], pw[half:]], finalists.append)
        return champion, finalists, top

    def scoring_so_far(self, weeks):
        """{team: {week: points}} if every team keeps its own scoring pace. A strong, cheap rival."""
        days = sum(len(self.season.weeks[w]) for w in range(self.week))
        pace = {t: sum(h[t] for h in self.history) / days for t in self.teams}
        return {t: {w: pace[t] * len(self.season.weeks[w]) for w in weeks} for t in self.teams}

    def remaining(self):
        return [g for g in self.schedule if g[0] >= self.week]
