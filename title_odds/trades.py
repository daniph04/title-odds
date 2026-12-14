"""Find the trade that moves your title odds the most, among trades that are even on paper."""
from .model import shrunk_average
from .sim import title_odds, weekly_means


def season_average(season, pid, day):
    past = season.players[pid].before(day)
    return sum(g[4] for g in past) / len(past) if len(past) >= 5 else None


def even_trades(forecast, rosters, me, gap=1.0, missed=0.1):
    """1-for-1 swaps that look even to both managers: season averages within `gap` points, and shares of
    team games played within `missed`. Without the second rule the search just hands over whoever has been
    hurt, at the price of his average."""
    s, day = forecast.season, forecast.day
    avg = {p: season_average(s, p, day) for r in rosters.values() for p in r}
    rate = {p: forecast.info(p)[2] for p in avg}
    return [(t, give, get) for give in rosters[me] for t in rosters if t != me for get in rosters[t]
            if avg[give] is not None and avg[get] is not None and abs(avg[give] - avg[get]) <= gap
            and abs(rate[give] - rate[get]) <= missed]


def simple_rule(forecast, options):
    """What a careful manager does with no simulator: among the same even trades, take the biggest step up
    in (season average pulled toward last season) times (share of games played)."""
    def score(pid):
        pl = forecast.season.players[pid]
        return shrunk_average(pl.before(forecast.day), pl.prev) * forecast.info(pid)[2]
    best = max(options, key=lambda o: score(o[2]) - score(o[1]), default=None)
    return best if best and score(best[2]) > score(best[1]) else None


def swap(rosters, me, them, give, get):
    new = {t: list(r) for t, r in rosters.items()}
    new[me][new[me].index(give)] = get
    new[them][new[them].index(get)] = give
    return new


def best_trade(forecast, rosters, me, schedule, wins, points, means=None, shortlist=6, n=2000, both=False):
    """Returns (gain in title odds, (other team, give, get)) or (0, None).

    Every candidate is scored by expected playoff points first, which is quick. The best few then go
    through the full simulation with the same random numbers as the do-nothing case.

    both: only trades the other manager has a reason to accept. His expected points must not drop, neither
    in the playoffs nor over the rest of the season, and neither may his title odds.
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

    cands = even_trades(forecast, rosters, me)
    cands.sort(key=lambda c: playoff_value(c[1]) - playoff_value(c[2]))

    if both:
        fine = []
        for c in cands:
            if playoff_value(c[2]) <= playoff_value(c[1]) or len(fine) == shortlist:
                break
            old, new = means[c[0]], weekly_means(forecast, swap(rosters, me, *c)[c[0]], weeks)
            if sum(new.values()) >= sum(old.values()) and sum(new[w] - old[w] for w in s.playoff_weeks) >= 0:
                fine.append(c)
        cands = fine

    def odds(m):
        return title_odds(s.rules, m, schedule, wins, points, s.playoff_weeks, n=n, seed=1)

    base, best = odds(means), (0.0, None)
    for them, give, get in cands[:shortlist]:
        new = swap(rosters, me, them, give, get)
        m = {**means, me: weekly_means(forecast, new[me], weeks), them: weekly_means(forecast, new[them], weeks)}
        after = odds(m)
        gain = after[me]["title"] - base[me]["title"]
        if gain > best[0] and not (both and after[them]["title"] < base[them]["title"]):
            best = (gain, (them, give, get))
    return best
