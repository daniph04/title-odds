"""Ideas borrowed from trading, tested on fantasy. Written down before looking at any result.

    python -m research.edge collect tune|exam     plays the leagues and saves every candidate trade
    python -m research.edge report                grades the five ideas

1. Optimizer's curse (Smith and Winkler, 2006). The best of several noisy estimates is usually too good.
   Do trades deliver what they promise? Measured in title odds and in playoff points, which are less noisy.
2. Pass unless the edge beats the model's error. Do small promised gains deliver anything?
3. Recalibration. Title odds p become p^k, rescaled to add up to one. k fitted on the tuning seasons.
4. A second opinion from other data. Mix the title odds with each team's scoring pace, weight fitted on
   the tuning seasons.
5. Agreement. Trade only when the formula and the plain season average also see a gain.

Rule for shipping 3, 4 and 5: the 95% range over the exam seasons, one observation per season, must leave
zero out. The exam seasons have been looked at before, so even a pass is a second look.
"""
import json
import math
import random
import sys
from multiprocessing import Pool
from pathlib import Path

from title_odds.backtest import CUTS, EXAM, TRADE_WEEK, WHOLE, by_season
from title_odds.data import CACHE, season, whole_games
from title_odds.fit import TUNE
from title_odds.league import Season
from title_odds.model import PARAMS
from title_odds.replay import Board, League
from title_odds.sim import title_odds, weekly_means
from title_odds.trades import even_trades, swap

OUT = Path(__file__).resolve().parent.parent / "results" / "edge.json"
SHORTLIST = 6       # what best_trade() simulates


def play(job):
    year, league_seeds = job
    board = Board(Season(year))
    s, odds_rows, trade_rows = board.season, [], []
    for seed in league_seeds:
        lg = League(board, seed)
        while lg.week <= max(CUTS):
            if lg.week in CUTS:
                weeks, f = range(lg.week, len(s.weeks)), board.at(lg.week, "full")
                champion, _, _, score = lg.finish()
                means = {t: weekly_means(f, lg.rosters[t], weeks) for t in lg.teams}

                def odds(m, n, seed, noise=None):
                    o = title_odds(s.rules, m, lg.remaining(), lg.wins, lg.points, s.playoff_weeks, n=n, seed=seed, noise=noise)
                    return [o[t]["title"] for t in lg.teams]
                odds_rows.append({"year": year, "week": lg.week, "champion": champion, "full": odds(means, 2000, seed),
                                  "pace": odds(lg.scoring_so_far(weeks), 2000, seed, PARAMS["noise_so_far"])})
                if lg.week == TRADE_WEEK:
                    base = odds(means, 1000, 1)
                    for me in random.Random(seed).sample(lg.teams, 3):
                        trade_rows.append({"year": year, "before": champion == me, "options": candidates(
                            board, lg, f, means, weeks, me, score, champion, base, lambda m: odds(m, 1000, 1))})
            lg.play_week()
    return odds_rows, trade_rows


def candidates(board, lg, f, means, weeks, me, score, champion, base, odds):
    """The trades best_trade() would simulate, with what each one promised and what it delivered."""
    s, out = board.season, []
    days = {d for w in s.playoff_weeks for d in s.weeks[w]}
    worth = {}

    def value(pid):
        if pid not in worth:
            worth[pid] = sum(v for d, v in f.values(pid).items() if d in days)
        return worth[pid]
    playoffs = lambda sc: sum(sc[w] for w in s.playoff_weeks)
    others = {k: board.at(lg.week, k) for k in ("model", "average")}
    old = {k: playoffs(weekly_means(o, lg.rosters[me], s.playoff_weeks)) for k, o in others.items()}
    for them, give, get in sorted(even_trades(f, lg.rosters, me), key=lambda c: value(c[1]) - value(c[2]))[:SHORTLIST]:
        new = swap(lg.rosters, me, them, give, get)
        mine = weekly_means(f, new[me], weeks)
        after = odds({**means, me: mine, them: weekly_means(f, new[them], weeks)})
        real = {**score, **{t: {w: board.score(new[t], w) for w in weeks} for t in (me, them)}}
        out.append({"title": after[me] - base[me], "points": playoffs(mine) - playoffs(means[me]),
                    **{k: playoffs(weekly_means(o, new[me], s.playoff_weeks)) - old[k] for k, o in others.items()},
                    "real_title": (lg.settle(real)[0] == me) - (champion == me),
                    "real_points": playoffs(real[me]) - playoffs(score[me])})
    return out


def collect(name, leagues=120, workers=9):
    years = TUNE if name == "tune" else [y for y in EXAM if whole_games(season(y)) >= WHOLE]
    jobs = [(y, range(k, leagues, 8)) for y in years for k in range(8)]
    with Pool(workers) as pool:
        done = pool.map(play, jobs, chunksize=1)
    rows = {"odds": [r for d in done for r in d[0]], "trades": [r for d in done for r in d[1]]}
    (CACHE / f"edge_{name}.json").write_text(json.dumps(rows))
    print(name, len(rows["odds"]), "forecasts", len(rows["trades"]), "teams")


def best(options, ok=lambda o: True):
    """What best_trade() picks, or None when nothing promises a gain."""
    o = max(filter(ok, options), key=lambda o: o["title"], default=None)
    return o if o and o["title"] > 0 else None


def per_season(rows, f):
    years = sorted({r["year"] for r in rows})
    return {y: sum(map(f, q)) / len(q) for y in years if (q := [r for r in rows if r["year"] == y])}


def slope(pairs):
    """Delivered per unit promised, through the origin."""
    return sum(a * b for a, b in pairs) / sum(a * a for a, _ in pairs)


def promises(rows):
    """Ideas 1 and 2."""
    picks = [(r["year"], o) for r in rows if (o := best(r["options"]))]
    every = [(r["year"], o) for r in rows for o in r["options"]]
    years, out = sorted({y for y, _ in picks}), {"teams": len(rows), "trades": len(picks)}
    for unit in ("title", "points"):
        mean = lambda k: {y: sum(o[k] for z, o in picks if z == y) / sum(z == y for z, _ in picks) for y in years}
        a, b = mean(unit), mean("real_" + unit)
        digits = 4 if unit == "title" else 1
        out[unit] = {"promised": by_season(a, digits), "delivered": by_season(b, digits),
                     "missing": by_season({y: a[y] - b[y] for y in years}, digits),
                     "slope_all_candidates": by_season({y: slope([(o[unit], o["real_" + unit]) for z, o in every if z == y]) for y in years}, 2)}
    out["by_size"] = []
    for lo, hi in ((0, .01), (.01, .02), (.02, .03), (.03, .05), (.05, 1)):
        q = [(y, o) for y, o in picks if lo < o["title"] <= hi]
        each = {y: v for y in years if (v := [o for z, o in q if z == y])}
        if len(each) > 1:
            avg = lambda k: {y: sum(o[k] for o in v) / len(v) for y, v in each.items()}
            out["by_size"].append({"from": lo, "to": hi, "n": len(q), "promised": round(sum(o["title"] for _, o in q) / len(q), 4),
                                   "title": by_season(avg("real_title")), "points": by_season(avg("real_points"), 1)})
    return out


def agreement(rows):
    """Idea 5. Value per team, counting a team that stands still as zero."""
    rules = {"as_now": lambda o: True, "formula_agrees": lambda o: o["model"] > 0, "average_agrees": lambda o: o["average"] > 0,
             "both_agree": lambda o: o["model"] > 0 and o["average"] > 0}
    value = {k: {u: per_season(rows, lambda r: (best(r["options"], ok) or {}).get("real_" + u, 0)) for u in ("title", "points")}
             for k, ok in rules.items()}
    return {k: {"made": round(sum(bool(best(r["options"], rules[k])) for r in rows) / len(rows), 3),
                **{u: by_season(v[u], 4 if u == "title" else 1) for u in v},
                **({} if k == "as_now" else {"better_" + u: by_season({y: v[u][y] - value["as_now"][u][y] for y in v[u]}, 4 if u == "title" else 1) for u in v})}
            for k, v in value.items()}


def recalibrated(p, k):
    q = [max(x, 1 / 4000) ** k for x in p]
    return [x / sum(q) for x in q]


def loss(rows, f):
    return sum(-math.log(max(1e-3, f(r)[r["champion"]])) for r in rows) / len(rows)


def probabilities(tune, exam):
    """Ideas 3 and 4."""
    even = lambda rows, f: sum(per_season(rows, lambda r: -math.log(max(1e-3, f(r)[r["champion"]]))).values())
    k = min((x / 50 for x in range(25, 76)), key=lambda k: even(tune, lambda r: recalibrated(r["full"], k)))
    mix = lambda r, w: [(1 - w) * a + w * b for a, b in zip(r["full"], r["pace"])]
    w = min((x / 50 for x in range(0, 51)), key=lambda w: even(tune, lambda r: mix(r, w)))
    out = {"now": round(sum(per_season(exam, lambda r: loss([r], lambda r: r["full"])).values()) / len({r["year"] for r in exam}), 4)}
    for name, f, value in (("recalibrated", lambda r: recalibrated(r["full"], k), k), ("second_opinion", lambda r: mix(r, w), w)):
        out[name] = {"value": value, "better": by_season(per_season(exam, lambda r: loss([r], lambda r: r["full"]) - loss([r], f)))}
    return out


def report():
    tune, exam = (json.loads((CACHE / f"edge_{n}.json").read_text()) for n in ("tune", "exam"))
    out = {"exam": {"promises": promises(exam["trades"]), "agreement": agreement(exam["trades"])},
           "tuning": {"promises": promises(tune["trades"]), "agreement": agreement(tune["trades"])},
           "title_odds": probabilities(tune["odds"], exam["odds"])}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    if sys.argv[1] == "collect":
        collect(sys.argv[2])
    else:
        print(json.dumps(report(), indent=1))
