"""Two things a season average does not know: who is missing around a player, and who he plays.

When regulars are out, the others get their shots and minutes; when they come back, the others lose them.
Some opponents also give up more fantasy points than others (pace and defence together), and home helps a
little. research/context.py measured both on top of the learned forecast, on the tuning seasons, and
checked them on the exam seasons. live.py uses this file to work them out for the days ahead.
"""
import bisect

from .model import play_probability

REGULAR = 20        # minutes a game, to count as a regular
RECENT = 10         # games that make up the team a player is used to
PRIOR = 10          # games of league average mixed into each defence, so November is not all noise


def defences(s, cut):
    """{NBA team: how much more than average (+0.05 is 5%) it has given up per game before day `cut`}"""
    allowed = {}
    for pl in s.players.values():
        for day, _, opp, _, pts in pl.games[:bisect.bisect_left(pl.days, cut)]:
            allowed[opp] = allowed.get(opp, 0.0) + pts
    games = {t: sum(d < cut for d in days) for t, days in s.sched.items()}
    total, n = sum(allowed.values()), sum(games.values())
    if not n:
        return {}
    avg = total / n
    return {t: (allowed.get(t, 0.0) + PRIOR * avg) / (games[t] + PRIOR) / avg - 1 for t in games}


def missing(s):
    """{(team, day): fantasy points per game of its regulars who were out that day and the game before,
    so it was known that morning}"""
    played, members = {}, {}
    for pid, pl in s.players.items():
        for day, team, *_ in pl.games:
            played.setdefault((team, day), set()).add(pid)
            members.setdefault(team, set()).add(pid)
    sums = {}
    for pid, pl in s.players.items():
        mins, pts = [0.0], [0.0]
        for g in pl.games:
            mins.append(mins[-1] + g[3])
            pts.append(pts[-1] + g[4])
        sums[pid] = mins, pts
    out = {}
    for team, days in s.sched.items():
        days = sorted(days)
        for i, day in enumerate(days[1:], 1):
            gone = 0.0
            for pid in members.get(team, ()):
                pl = s.players[pid]
                k = bisect.bisect_left(pl.days, day)
                if k < 5 or pl.games[k - 1][1] != team or pid in played.get((team, day), ()) \
                        or pid in played.get((team, days[i - 1]), ()):
                    continue
                mins, pts = sums[pid]
                if mins[k] / k >= REGULAR:
                    gone += pts[k] / k
            out[(team, day)] = gone
    return out


def usual(pl, cut, gone):
    """Fantasy points his team was missing, on average, in his last ten games before day `cut`."""
    v = [gone.get((g[1], g[0]), 0.0) for g in pl.before(cut)[-RECENT:]]
    return sum(v) / len(v) if v else 0.0


def absent(s, cut):
    """{team: [(pid, points per game, games missed in a row, share of team games played)]}: its regulars
    who missed its last game before day `cut`."""
    out = {}
    for pid, pl in s.players.items():
        past = pl.before(cut)
        if len(past) < 5 or sum(g[3] for g in past) / len(past) < REGULAR:
            continue
        team = past[-1][1]
        done = [d for d in s.sched[team] if d < cut]
        streak = sum(d > past[-1][0] for d in done)
        if streak:
            out.setdefault(team, []).append((pid, sum(g[4] for g in past) / len(past), streak, min(1.0, len(past) / len(done))))
    return out


def chance(ahead, streak, rate, learned=None):
    """Chance a player out today plays a game `ahead` days from now: the learned one, by fortnight, or the formula's."""
    if learned:
        return learned[min(len(learned) - 1, ahead // 14)]
    return play_probability(ahead, streak, rate)


def slope(c, size):
    """How much of the missing points one player picks up, per point, by his own size. On top of the learned
    forecast the bigger players pick up more. Never below nothing: under about 12 points the fit turns
    negative, which only says those players hardly get any of it."""
    return max(0.0, c["missing"] + c["missing_x_size"] * size / 30)


class Around:
    """Both effects for every game ahead of one morning, as the page applies them. The exam uses this.
    chances: {player: [chance to play, by fortnight]} from the learned forecast."""

    def __init__(self, s, cut, gone, chances, c):
        self.s, self.cut, self.gone, self.chances, self.c = s, cut, gone, chances, c
        self.defence, self.away = defences(s, cut), absent(s, cut)

    def lift(self, pid, size, team, days):
        """{day: what to multiply his points by}"""
        s, c = self.s, self.c
        out = [(fp, streak, rate, self.chances.get(q)) for q, fp, streak, rate in self.away.get(team, ()) if q != pid]
        k, before = slope(c, size) / 100, usual(s.players[pid], self.cut, self.gone)
        lifts = {}
        for d in days:
            now = sum(fp * (1 - chance(d - self.cut, streak, rate, ch)) for fp, streak, rate, ch in out)
            lifts[d] = 1 + c["opponent"] * self.defence.get(s.sched[team][d], 0.0) \
                + c["home"] * (.5 if (team, d) in s.home else -.5) + k * (now - before)
        return lifts
