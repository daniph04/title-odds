"""From expected weekly points to title odds, by playing the rest of the season many times."""
import random
from functools import lru_cache

from .lineup import best_lineup, expected_lineup
from .model import PARAMS


def weekly_means(forecast, roster, weeks, bench=True):
    """Expected points of a roster in each of those weeks, with the best lineup every day among the players
    who turn up (lineup.expected_lineup). bench=False is the old shortcut, the best lineup of expected points,
    kept so research/lineups.py can compare the two."""
    season = forecast.season
    table = [(pid, forecast.values(pid), forecast.chances(pid), season.players[pid].slots) for pid in roster]
    out = {}
    for w in weeks:
        total = 0.0
        for d in season.weeks[w]:
            if bench:
                total += expected_lineup([(pid, v[d] / c[d], c[d], slots) for pid, v, c, slots in table if d in v and c[d] > 0], season.rules.slots)
            else:
                cands = [(pid, v[d], slots) for pid, v, _, slots in table if d in v]
                total += best_lineup(cands, season.rules.slots)[0] if cands else 0.0
        out[w] = total
    return out


def seeds(wins, points):
    """Standings order: wins, then total points. Both can be dicts or lists."""
    return sorted(wins if isinstance(wins, dict) else range(len(wins)), key=lambda t: (-wins[t], -points[t]))


@lru_cache(maxsize=2)
def _luck(seed, n, teams, weeks, start, drift, week):
    """luck[k][team][week]: what each expected score gets multiplied by in season k.

    A team's error has three parts: one that is there from the start and never goes away (we misjudged
    the roster), one that builds up week after week (injuries, roles), and one that is just this week.
    Treating every week as fresh luck is the classic mistake, and makes favourites look too safe.
    """
    gauss, out = random.Random(seed).gauss, []
    for _ in range(n):
        season = []
        for _ in range(teams):
            level, row = gauss(1, start), []
            for _ in range(weeks):
                level += gauss(0, drift)
                row.append(level + gauss(0, week))
            season.append(row)
        out.append(season)
    return out


def title_odds(rules, means, schedule, wins, points, playoff_weeks, n=2000, seed=0, noise=None):
    """Play the season n times. Returns {team: {"title", "final", "playoffs", "wins"}}.

    means: {team: {week: expected points}} for the weeks still to play.
    schedule: [(week, team, team)] of regular-season matchups still to play.
    The same seed gives the same luck, so two versions of a roster can be compared fairly.
    """
    teams = list(means)
    weeks = sorted(means[teams[0]])
    at, col = {t: i for i, t in enumerate(teams)}, {w: i for i, w in enumerate(weeks)}
    flat = [[means[t][w] for w in weeks] for t in teams]
    games = [(col[w], at[a], at[b]) for w, a, b in schedule]
    won, total = [wins[t] for t in teams], [points[t] for t in teams]
    half = rules.round_weeks
    first, last = [[col[w] for w in r] for r in (playoff_weeks[:half], playoff_weeks[half:])]
    title, final, playoffs, sum_wins = ([0] * len(teams) for _ in range(4))
    for luck in _luck(seed, n, len(teams), len(weeks), **(noise or PARAMS["noise"])):
        score = [[m * x for m, x in zip(mean, row)] for mean, row in zip(flat, luck)]
        W, P = won[:], total[:]
        for w, a, b in games:
            x, y = score[a][w], score[b][w]
            P[a] += x
            P[b] += y
            W[a if x > y else b] += 1
        top = seeds(W, P)[:rules.playoff_teams]
        for t in top:
            playoffs[t] += 1
        for t, x in enumerate(W):
            sum_wins[t] += x
        finalists = []
        title[bracket(top, score, [first, last], finalists.append)] += 1
        for t in finalists:
            final[t] += 1
    return {t: {"title": title[i] / n, "final": final[i] / n, "playoffs": playoffs[i] / n, "wins": sum_wins[i] / n}
            for t, i in at.items()}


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
