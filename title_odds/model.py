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


def rested(c, day, second_nights, record, end, p=PARAMS.get("rest"), streak=0, rate=1.0):
    """The learned chance to play, moved for what it gets wrong (research/availability.py and research/rest.py):
    a little for every game, more on the second night of a back-to-back, and the end of the regular season,
    when losing teams rest their players and the others play more than it says. That last one grows over the
    final ten weeks and slides with the team's record, so one win or one loss never flips it. A regular who
    has missed just his last game or two also plays more than it says. record: (won, played) this morning."""
    if not p or not 0 < c < 1:
        return c
    x = math.log(c / (1 - c)) + p["every_game"]
    if day in second_nights:
        x += p["second_night"]
    if "losing_width" not in p:             # sizes from before the gradual rule
        if record and record[1] >= p["games"] and record[0] / record[1] < p["losing"] and day > end - p["late_days"]:
            x += p["late_losing"]
        return 1 / (1 + math.exp(-x))
    late = min(1.0, max(0.0, (day - end + p["late_days"]) / (p["late_days"] - p["late_full"])))
    if late:
        x += late * late_shift(record, p)
    if streak in (1, 2):
        x += p["missed"] * min(1.0, max(0.0, (rate - p["missed_from"]) / (p["missed_to"] - p["missed_from"])))
    return 1 / (1 + math.exp(-x))


def late_shift(record, p=PARAMS.get("rest")):
    """The end-of-season move at full size for a team with this record, pulled toward .500 while it has
    played few games: from late_losing for a team clearly under `losing` to late_other for one clearly over."""
    won, played = record or (0, 0)
    share = (won + p["record_prior"] / 2) / (played + p["record_prior"])
    losing = 1 / (1 + math.exp((share - p["losing"]) / p["losing_width"]))
    return p["late_losing"] * losing + p["late_other"] * (1 - losing)


def back_chance(ahead, before, p=PARAMS, due=False):
    """Chance to play `ahead` days after the date ESPN gives for his return. A player who is back plays
    almost like a healthy one (research/returns.py), but the date itself often slips: in the first lists
    kept, he played the first game after it far less often than that, unless the date was that same day
    (research/dates.py). The doubt fades with the days since the date. before: the share of games he played
    before this absence. due: the date is today or already past, and ESPN still lists him out."""
    # The study only had players at 60% or more before the absence. The few below it played more than their
    # share says, not less (python -m research.returns low), so below that the share is read as that.
    c = p.get("returned", 1) * play_probability(ahead, 0, max(before, p.get("returned_from", 0)), p["availability"])
    slip = p.get("return_slip")
    if slip:
        c *= 1 - slip["today" if due else "slip"] * math.exp(-ahead / slip["tau"])
    return min(.97, max(.02, c))


def doubtful(c, game, p=PARAMS):
    """A player ESPN lists day-to-day plays his team's next two games less often than his history says,
    whoever he is (research/dates.py). game: 0 for the next one, 1 for the one after."""
    cap = p.get("day_to_day")
    return min(c, cap[game]) if cap and game < len(cap) else c


def resting(player):
    """ESPN lists him, but for rest: a night off, not an injury. From the date it gives he plays like anybody
    healthy (research/dates.py). Not if he has already missed three or more: that is no night off.
    player: a row of now.js."""
    return bool(player.get("resting")) and player.get("streak", 0) <= 2


def cleared(player):
    """He missed his team's last game or two, and it was rest: a regular who is not on ESPN's injury list, or
    anybody ESPN lists as resting. He plays the next one like anybody healthy (research/dates.py), and the ones
    after it too: with the learned chance he would have without those missed games (research/nightoff.py)."""
    rest = resting(player) or bool(player.get("regular")) and player.get("listed") is False
    return rest and player.get("streak") in (1, 2)


class Forecast:
    """method: "model" is the real thing. "average" is the usual shortcut (season average, everybody
    stays healthy) and is kept as a baseline for the backtest. "ml" takes both numbers from the
    machine-learning experiment: learned = {player: [points per game, [chance to play, by fortnight]]}.
    around adds the opponent and the missing teammates to each game (context.Around).
    rest moves the learned chance as the page does (rested): {"nights": {team: days it also played the day
    before}, "record": {team: [won, played]}, "end": the last day of the NBA season}."""

    def __init__(self, season, day, method="model", learned=None, around=None, rest=None):
        self.season, self.day, self.method, self.learned, self.around = season, day, method, learned or {}, around
        self.rest = rest
        self._info, self._values, self._chances = {}, {}, {}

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
                chance, lift = {d: 1.0 for d in days}, {}
            elif pid in self.learned:
                by_fortnight = self.learned[pid][1]
                chance = {d: by_fortnight[min((d - self.day) // 14, len(by_fortnight) - 1)] for d in days}
                if self.rest:
                    nights, record = self.rest["nights"].get(team, ()), self.rest["record"].get(team)
                    chance = {d: rested(c, d, nights, record, self.rest["end"], streak=streak, rate=rate) for d, c in chance.items()}
                lift = self.around.lift(pid, mu, team, days) if self.around else {}
            else:
                chance, lift = {d: play_probability(d - self.day, streak, rate) for d in days}, {}
            self._chances[pid] = chance
            self._values[pid] = {d: mu * lift.get(d, 1) * chance[d] for d in days}
        return self._values[pid]

    def chances(self, pid):
        """{day: chance that he plays} for the same games."""
        self.values(pid)
        return self._chances[pid]

    def worth(self, pid, days=28):
        """Expected points per team game over the next few weeks. Used to rank free agents."""
        v = [x for d, x in self.values(pid).items() if d < self.day + days]
        return sum(v) / len(v) if v else 0.0
