"""From expected weekly points to title odds, by playing the rest of the season many times."""
import random

from .lineup import best_lineup
from .model import PARAMS


def weekly_means(forecast, roster, weeks):
    """Expected points of a roster in each of those weeks, with the best lineup every day."""
    season = forecast.season
    table = [(pid, forecast.values(pid), season.players[pid].slots) for pid in roster]
    out = {}
    for w in weeks:
        total = 0.0
        for d in season.weeks[w]:
            cands = [(pid, v[d], slots) for pid, v, slots in table if d in v]
            if cands:
                total += best_lineup(cands, season.rules.slots)[0]
        out[w] = total
    return out


def seeds(wins, points):
    """Standings order: wins, then total points."""
    return sorted(wins, key=lambda t: (-wins[t], -points[t]))


def title_odds(rules, means, schedule, wins, points, playoff_weeks, n=2000, seed=0, noise=None):
    """Play the season n times. Returns {team: {"title", "final", "playoffs", "wins"}}.

    means: {team: {week: expected points}} for the weeks still to play.
    schedule: [(week, team, team)] of regular-season matchups still to play.

    A team's error has three parts: one that is there from the start and never goes away (we misjudged
    the roster), one that builds up week after week (injuries, roles), and one that is just this week.
    Treating every week as fresh luck is the classic mistake, and makes favourites look too safe.
    """
    noise = noise or PARAMS["noise"]
    rng = random.Random(seed)
    gauss = rng.gauss
    teams = list(means)
    weeks = sorted(means[teams[0]])
    regular = {}
    for w, a, b in schedule:
        regular.setdefault(w, []).append((a, b))
    half = rules.round_weeks
    rounds = [playoff_weeks[:half], playoff_weeks[half:]]
    count = {t: {"title": 0, "final": 0, "playoffs": 0, "wins": 0} for t in teams}
    for _ in range(n):
        score = {}
        for t in teams:
            lvl, m, s = gauss(1, noise["start"]), means[t], {}
            for w in weeks:
                lvl += gauss(0, noise["drift"])
                s[w] = m[w] * (lvl + gauss(0, noise["week"]))
            score[t] = s
        W, P = dict(wins), dict(points)
        for w, games in regular.items():
            for a, b in games:
                x, y = score[a][w], score[b][w]
                P[a] += x
                P[b] += y
                W[a if x > y else b] += 1
        for t in teams:
            count[t]["wins"] += W[t]
        top = seeds(W, P)[:rules.playoff_teams]
        for t in top:
            count[t]["playoffs"] += 1
        champion = bracket(top, score, rounds, lambda t: count[t].__setitem__("final", count[t]["final"] + 1))
        count[champion]["title"] += 1
    return {t: {k: v / n for k, v in c.items()} for t, c in count.items()}


def bracket(top, score, rounds, on_final=lambda t: None):
    """First v last, second v third, winners meet. The better seed wins a tie."""
    def beat(a, b, weeks):
        return a if sum(score[a][w] for w in weeks) >= sum(score[b][w] for w in weeks) else b
    a = beat(top[0], top[3], rounds[0])
    b = beat(top[1], top[2], rounds[0])
    on_final(a)
    on_final(b)
    if top.index(a) > top.index(b):
        a, b = b, a
    return beat(a, b, rounds[1])
