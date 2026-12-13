"""Find the trade that moves your title odds the most, among trades that are even on paper."""
from .sim import title_odds, weekly_means


def season_average(season, pid, day):
    past = season.players[pid].before(day)
    return sum(g[4] for g in past) / len(past) if len(past) >= 5 else None


def even_trades(forecast, rosters, me, gap=1.0):
    """1-for-1 swaps where both season averages are within `gap` points, so nobody is being robbed."""
    s, day = forecast.season, forecast.day
    avg = {p: season_average(s, p, day) for r in rosters.values() for p in r}
    return [(t, give, get) for give in rosters[me] for t in rosters if t != me for get in rosters[t]
            if avg[give] is not None and avg[get] is not None and abs(avg[give] - avg[get]) <= gap]


def swap(rosters, me, them, give, get):
    new = {t: list(r) for t, r in rosters.items()}
    new[me][new[me].index(give)] = get
    new[them][new[them].index(get)] = give
    return new


def best_trade(forecast, rosters, me, schedule, wins, points, means=None, shortlist=6, n=2000, gap=1.0):
    """Returns (gain in title odds, (other team, give, get)) or (0, None).

    Every candidate is scored by expected playoff points first, which is quick. The best few then go
    through the full simulation with the same random numbers as the do-nothing case.
    """
    s = forecast.season
    weeks = range(min(g[0] for g in schedule), len(s.weeks)) if schedule else s.playoff_weeks
    means = means or {t: weekly_means(forecast, r, weeks) for t, r in rosters.items()}
    value = {}

    def playoff_value(pid):
        if pid not in value:
            days = {d for w in s.playoff_weeks for d in s.weeks[w]}
            value[pid] = sum(v for d, v in forecast.values(pid).items() if d in days)
        return value[pid]

    cands = even_trades(forecast, rosters, me, gap)
    cands.sort(key=lambda c: playoff_value(c[1]) - playoff_value(c[2]))

    def odds(m):
        return title_odds(s.rules, m, schedule, wins, points, s.playoff_weeks, n=n, seed=1)[me]["title"]

    base, best = odds(means), (0.0, None)
    for them, give, get in cands[:shortlist]:
        new = swap(rosters, me, them, give, get)
        m = {**means, me: weekly_means(forecast, new[me], weeks), them: weekly_means(forecast, new[them], weeks)}
        gain = odds(m) - base
        if gain > best[0]:
            best = (gain, (them, give, get))
    return best
