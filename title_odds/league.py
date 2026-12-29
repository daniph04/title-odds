"""League rules and the NBA season they run on."""
import bisect
import datetime as dt
from dataclasses import dataclass, field

from . import data

# ESPN's default points scoring.
DEFAULT_SCORING = {"PTS": 1, "REB": 1, "AST": 2, "STL": 4, "BLK": 4, "TO": -2,
                   "FGM": 2, "FGA": -1, "FTM": 1, "FTA": -1, "3PM": 1}
DEFAULT_SLOTS = ["PG", "SG", "SF", "PF", "C", "G", "F", "UTIL", "UTIL", "UTIL"]
ELIGIBLE = {
    "PG": {"PG", "G", "UTIL"}, "SG": {"SG", "G", "UTIL"}, "SF": {"SF", "F", "UTIL"},
    "PF": {"PF", "F", "UTIL"}, "C": {"C", "UTIL"},
    "G": {"PG", "SG", "G", "UTIL"}, "F": {"SF", "PF", "F", "UTIL"},
}


@dataclass(frozen=True)
class Rules:
    scoring: dict = field(default_factory=lambda: dict(DEFAULT_SCORING))
    slots: tuple = tuple(DEFAULT_SLOTS)
    roster: int = 13
    teams: int = 10
    playoff_teams: int = 4      # 1 v 4 and 2 v 3
    round_weeks: int = 2        # each playoff round adds up two weeks


class Player:
    __slots__ = ("pid", "name", "pos", "slots", "days", "games", "prev")

    def __init__(self, pid, name, pos):
        self.pid, self.name, self.pos = pid, name, pos
        self.slots = frozenset(ELIGIBLE.get(pos, ELIGIBLE["F"]))
        self.days = []      # sorted day numbers, parallel to games
        self.games = []     # (day, team, opponent, minutes, fantasy points)
        self.prev = None    # (games, minutes per game, points per game) last season

    def before(self, day):
        """Games already played when the sun comes up on `day`. The only past a forecast may see."""
        return self.games[:bisect.bisect_left(self.days, day)]


def fantasy_weeks(sched):
    """Monday to Sunday. The All-Star week joins the next one when the break leaves it short of games,
    as it does in recent seasons. sched: {NBA team: days with a game}"""
    last = max(d for s in sched.values() for d in s)
    raw = [list(range(d, d + 7)) for d in range(0, last + 1, 7)]
    count = [sum(d in s for s in sched.values() for d in w) for w in raw]
    usual = sorted(count)[len(count) // 2]
    short = min(range(14, min(20, len(raw) - 2)), key=lambda k: count[k], default=None)
    if short is not None and count[short] < 0.75 * usual:
        raw[short:short + 2] = [raw[short] + raw[short + 1]]
    return raw


class Season:
    """One NBA season. Day 0 is the Monday of opening week."""

    def __init__(self, year, rules=None, raw=None, prev=None):
        self.year, self.rules = year, rules or Rules()
        raw = raw if raw is not None else data.season(year)
        prev = prev if prev is not None else data.season(year - 1)
        raw = {k: p for k, p in raw.items() if p["games"]}
        first = min(p["games"][0][0] for p in raw.values())
        d0 = dt.date.fromisoformat(first)
        self.monday = d0 - dt.timedelta(days=d0.weekday())
        self.players, self.sched, self.home = {}, {}, set()      # home: (team, day)
        for pid, p in raw.items():
            pl = Player(pid, p["name"], p["pos"])
            for g in p["games"]:
                day = self.day(g[0])
                self.sched.setdefault(g[1], {})[day] = g[2]
                if g[3]:
                    self.home.add((g[1], day))
                if g[4] <= 0:
                    continue
                pl.games.append((day, g[1], g[2], g[4], self.points(g)))
            pl.days = [g[0] for g in pl.games]
            q = [g for g in prev.get(pid, {}).get("games", []) if g[4] > 0]
            if q:
                pl.prev = (len(q), sum(g[4] for g in q) / len(q), sum(self.points(g) for g in q) / len(q))
            if pl.games:
                self.players[pid] = pl
        self.weeks = self._weeks()

    def points(self, row):
        s = self.rules.scoring
        return sum(s.get(k, 0) * v for k, v in zip(data.FIELDS[5:], row[5:]))

    def day(self, iso):
        return (dt.date.fromisoformat(iso) - self.monday).days

    def date(self, day):
        return self.monday + dt.timedelta(days=day)

    def _weeks(self):
        """The last NBA week is dropped: most leagues end before teams start resting everybody."""
        return fantasy_weeks(self.sched)[:-1]

    @property
    def playoff_weeks(self):
        n = 2 * self.rules.round_weeks
        return list(range(len(self.weeks) - n, len(self.weeks)))

    def team_of(self, pl, day):
        """NBA team as known on `day`: the team of his last game, or of his first if he has not played."""
        k = bisect.bisect_left(pl.days, day)
        return pl.games[k - 1 if k else 0][1]


def records(s, raw, day):
    """{NBA team: [won, played]} before `day`, from the players' points."""
    score = {}
    for p in raw.values():
        for g in p["games"]:
            if s.day(g[0]) < day:
                score[g[1], g[0]] = score.get((g[1], g[0]), 0) + g[5]
    out = {}
    for p in raw.values():
        for g in p["games"]:
            if (g[1], g[0]) in score and (g[2], g[0]) in score and g[4] > 0:
                out.setdefault(g[1], {})[g[0]] = score[g[1], g[0]] > score[g[2], g[0]]
    return {t: [sum(v.values()), len(v)] for t, v in out.items()}


def second_nights(sched):
    """{NBA team: days it also played the day before}"""
    return {t: sorted(d for d in days if d - 1 in set(days)) for t, days in sched.items()}
