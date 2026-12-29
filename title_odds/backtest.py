"""Grade every forecast against what really happened, on seasons the model was not fitted on.

    python -m title_odds backtest

The exam is every season from 2003-04 to 2022-23 that was played on a normal calendar and whose box
scores add up (at least 97% of team-games have all 240 minutes). That rule was written down before any
of those seasons was scored. 2023-24 is left out because the dashboard demo uses it.

Four questions, each against the strongest cheap rival we could think of, not just easy ones:
  1. points       How close is the per-game projection?     v season average pulled toward last season
  2. availability When it says 70%, do they play 70%?       v one fixed number for everybody
  3. title        When it says 30%, do they win 30%?        v each team keeps its scoring pace
  4. trades       Do the trades it picks really win titles? v a rule of thumb with no simulation

Made-up leagues on the same season share the same players, so they are not independent evidence.
Every interval below treats a whole season as one observation.
"""
import json
import math
import random
import time
from multiprocessing import Pool
from pathlib import Path

from .data import season, whole_games
from .fit import CUTS, TUNE, error, samples
from .league import Season
from .model import PARAMS, play_probability, points_per_game, shrunk_average
from .replay import Board, League
from .sim import seeds, title_odds, weekly_means
from .trades import best_trade, even_trades, simple_rule, swap

# Left out beforehand: 2011-12 (lockout, 66 games), 2019-20 (stopped in March), 2020-21 (started in late December).
EXAM = tuple(y for y in range(2004, 2024) if y not in (2012, 2020, 2021))
WHOLE = 0.97
LOST_TEAMS = range(2013, 2019)      # seasons without any Chicago or New Orleans game
OUT = Path(__file__).resolve().parent.parent / "results" / "backtest.json"
TRADE_WEEK = 8
# "full" is what the page runs. "before" is the page until December 2026: no rest rule, and each day's lineup
# taken as the best lineup of expected points, with no substitutes for the starters who sit out.
METHODS = ("model", "average", "ml", "learned", "full", "before")
LEARNED = ("ml", "learned", "full", "before")
ARMS = ("model", "simple", "random", "learned", "both", "full", "full_both")     # ways of choosing a trade
PREDICT = {
    "model": lambda r: points_per_game(r["past"], r["prev"]),
    "shrunk": lambda r: shrunk_average(r["past"], r["prev"]),
    "average": lambda r: sum(g[4] for g in r["past"]) / len(r["past"]),
    "last10": lambda r: sum(g[4] for g in r["past"][-10:]) / len(r["past"][-10:]),
}
T95 = [0, 12.71, 4.30, 3.18, 2.78, 2.57, 2.45, 2.36, 2.31, 2.26, 2.23, 2.20, 2.18, 2.16, 2.14, 2.13, 2.12, 2.11, 2.10, 2.09]


def label(year):
    return f"{year - 1}-{year % 100:02d}"


def by_season(values, digits=4):
    """{season: number} to its mean, a 95% t-interval and how many seasons came out above zero."""
    v = list(values.values())
    m, n = sum(v) / len(v), len(v)
    half = T95[min(n - 1, 19)] * math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1) / n) if n > 1 else float("nan")
    return {"mean": round(m, digits), "low": round(m - half, digits), "high": round(m + half, digits),
            "seasons_up": sum(x > 0 for x in v), "seasons": n}


def points(rows):
    """rows: {year: samples}. They only hold games left in the fantasy season, so 400 days means all of it."""
    each = {h: {y: {k: error(r, f, days) for k, f in PREDICT.items()} for y, r in rows.items()}
            for h, days in (("rest_of_season", 400), ("next_4_weeks", 28))}
    out = {"players": sum(map(len, rows.values()))}
    for h, e in each.items():
        out[h] = {k: round(sum(v[k] for v in e.values()) / len(e), 3) for k in PREDICT}
        out[h + "_better_than"] = {k: by_season({y: v[k] - v["model"] for y, v in e.items()})
                                   for k in PREDICT if k != "model"}
    out["by_season"] = {label(y): {k: round(x, 3) for k, x in v.items()} for y, v in each["rest_of_season"].items()}
    return out


def availability(rows):
    bins, far, seasons = [[0, 0.0, 0] for _ in range(10)], {}, {}
    for year, samples_ in rows.items():
        n = said = ok_sum = model = fixed = healthy = 0
        for r in samples_:
            played = {g[0] for g in r["next"]}
            for d in r["ahead"]:
                p, ok = play_probability(d - r["cut"], r["streak"], r["rate"]), d in played
                groups = [bins[min(9, int(p * 10))]]
                if r["streak"] == 0:
                    groups.append(far.setdefault(min((d - r["cut"]) // 14, 9), [0, 0.0, 0]))
                for b in groups:
                    b[0] += 1
                    b[1] += p
                    b[2] += ok
                n, said, ok_sum, healthy = n + 1, said + p, ok_sum + ok, healthy + (not ok)
                model += (p - ok) ** 2
                fixed += (PARAMS["share_played"] - ok) ** 2
        seasons[year] = {"n": n, "said": said / n, "played": ok_sum / n, "model": model / n,
                         "fixed": fixed / n, "healthy": healthy / n}
    mean = lambda k: round(sum(s[k] for s in seasons.values()) / len(seasons), 4)
    return {"games": sum(s["n"] for s in seasons.values()),
            "brier": {k: mean(k) for k in ("model", "fixed", "healthy")},
            "better_than_fixed": by_season({y: s["fixed"] - s["model"] for y, s in seasons.items()}),
            "bins": [{"n": c, "said": round(s / c, 3), "played": round(k / c, 3)} for c, s, k in bins if c >= 200],
            "healthy_today": [{"weeks_ahead": 2 * h + 1, "n": c, "said": round(s / c, 3), "played": round(k / c, 3)}
                              for h, (c, s, k) in sorted(far.items()) if c >= 200],
            "by_season": {label(y): {k: round(s[k], 3) for k in ("said", "played")} for y, s in seasons.items()}}


def play_leagues(job):
    """Title forecasts, and trades, for a batch of made-up leagues on one real season."""
    year, league_seeds, methods, with_trades = job
    board = Board(Season(year))
    s, odds_rows, trade_rows = board.season, [], []
    for seed in league_seeds:
        lg = League(board, seed)
        while lg.week <= max(CUTS):
            if lg.week in CUTS:
                weeks = range(lg.week, len(s.weeks))
                champion, _, _, score = lg.finish()
                rank = seeds(lg.wins, lg.points)
                row = {"year": year, "week": lg.week, "champion": champion, "rank": [rank.index(t) for t in lg.teams]}

                def odds(means, noise=None):
                    o = title_odds(s.rules, means, lg.remaining(), lg.wins, lg.points, s.playoff_weeks,
                                   n=2000, seed=seed, noise=noise)
                    return [o[t]["title"] for t in lg.teams]

                for method in methods:
                    if method not in LEARNED or board.learned(method):
                        f = board.at(lg.week, method)
                        row[method] = odds({t: weekly_means(f, lg.rosters[t], weeks, method != "before") for t in lg.teams})
                if methods:
                    row["pace"] = odds(lg.scoring_so_far(weeks), PARAMS["noise_so_far"])
                odds_rows.append(row)
                if with_trades and lg.week == TRADE_WEEK:
                    trade_rows += trades(board, lg, champion, score, seed)
            lg.play_week()
    return odds_rows, trade_rows


def trades(board, lg, champion, score, seed, teams=3):
    """Let three teams per league make one trade each way of choosing it, then replay the real season."""
    s, rng = board.season, random.Random(seed)
    weeks = range(lg.week, len(s.weeks))
    f, g, h, out = board.at(lg.week), board.at(lg.week, "learned"), board.at(lg.week, "full"), []
    means = {t: weekly_means(f, lg.rosters[t], weeks) for t in lg.teams}
    learned = {t: weekly_means(g, lg.rosters[t], weeks) for t in lg.teams}
    full = {t: weekly_means(h, lg.rosters[t], weeks) for t in lg.teams}
    playoff = lambda sc, t: sum(sc[t][w] for w in s.playoff_weeks)
    for me in rng.sample(lg.teams, teams):
        options = even_trades(f, lg.rosters, me)
        gain, pick = best_trade(f, lg.rosters, me, lg.remaining(), lg.wins, lg.points, means, n=1000)
        row = {"year": s.year, "before": champion == me, "promised": gain}
        picks = {"model": pick, "simple": simple_rule(f, options), "random": rng.choice(options) if options else None}
        for name, (by, m) in {"learned": (g, learned), "both": (g, learned), "full": (h, full), "full_both": (h, full)}.items():
            picks[name] = best_trade(by, lg.rosters, me, lg.remaining(), lg.wins, lg.points, m, n=1000, both=name.endswith("both"))[1]
        for name, trade in picks.items():
            r = {"title": 0, "points": 0.0, "their_title": 0, "their_points": 0.0, "made": bool(trade)}
            if trade:
                them, give, get = trade
                new = swap(lg.rosters, me, them, give, get)
                real = {**score, **{t: {w: board.score(new[t], w) for w in weeks} for t in (me, them)}}
                winner = lg.settle(real)[0]
                r.update(title=(winner == me) - (champion == me), points=playoff(real, me) - playoff(score, me),
                         their_title=(winner == them) - (champion == them),
                         their_points=playoff(real, them) - playoff(score, them))
            row[name] = r
        out.append(row)
    return out


def rank_table(rows):
    """How often each place in the table went on to win. Learned on the tuning seasons."""
    table = {}
    for c in CUTS:
        q = [r for r in rows if r["week"] == c]
        won = [0.5] * 10                                    # half a title each, so nobody gets zero
        for r in q:
            won[r["rank"][r["champion"]]] += 1
        table[c] = [x / (len(q) + 5) for x in won]
    return table


def title(rows, table):
    methods = {**{m: (lambda r, m=m: r[m]) for m in (*METHODS, "pace") if all(m in r for r in rows)},
               "standings": lambda r: [table[r["week"]][k] for k in r["rank"]], "equal": lambda r: [0.1] * 10}
    years = sorted({r["year"] for r in rows})
    loss = lambda q, f: sum(-math.log(max(1e-3, f(r)[r["champion"]])) for r in q) / len(q)
    each = {y: {k: loss([r for r in rows if r["year"] == y], f) for k, f in methods.items()} for y in years}

    def overall(f, k):
        hit = sum(max(range(10), key=lambda t: f(r)[t]) == r["champion"] for r in rows) / len(rows)
        brier = sum((p - (t == r["champion"])) ** 2 for r in rows for t, p in enumerate(f(r))) / (10 * len(rows))
        return {"log_loss": round(sum(e[k] for e in each.values()) / len(each), 3), "brier": round(brier, 4),
                "favourite_won": round(hit, 3)}

    def calibration(f, edges=(0, .02, .05, .1, .15, .2, .25, .3, .4, .5, .65, 1.01)):
        out = []
        for lo, hi in zip(edges, edges[1:]):
            c = [(p, t == r["champion"]) for r in rows for t, p in enumerate(f(r)) if lo <= p < hi]
            if len(c) >= 100:
                out.append({"n": len(c), "said": round(sum(p for p, _ in c) / len(c), 3),
                            "won": round(sum(w for _, w in c) / len(c), 3)})
        return out

    better = lambda ys: {k: by_season({y: each[y][k] - each[y]["model"] for y in ys}) for k in methods if k != "model"}
    complete = [y for y in years if y not in LOST_TEAMS]
    return {"forecasts": len(rows) * 10, "leagues": len(rows) // len(CUTS),
            "overall": {k: overall(f, k) for k, f in methods.items()},
            "better_than": better(years),
            "better_than_all_30_teams": better(complete) if len(complete) > 1 else None,
            "by_week": [{"week": c, **{k: round(loss([r for r in rows if r["week"] == c], f), 3)
                                       for k, f in methods.items()}} for c in CUTS],
            "by_season": {label(y): {k: round(v, 3) for k, v in e.items()} for y, e in each.items()},
            "full_better_than_before": by_season({y: e["before"] - e["full"] for y, e in each.items()}) if "before" in methods and "full" in methods else None,
            "calibration": {k: calibration(methods[k]) for k in ("model", "average", "pace", "ml", "learned", "full", "before") if k in methods}}


def trade_summary(rows):
    years = sorted({r["year"] for r in rows})

    def arm(k, field, digits=4, ys=years):
        return by_season({y: sum(r[k][field] for r in rows if r["year"] == y) /
                          sum(r["year"] == y for r in rows) for y in ys}, digits)
    n, out = len(rows), {}
    for k in ARMS:
        out[k] = {"title": arm(k, "title"), "points": arm(k, "points", 1), "their_title": arm(k, "their_title"),
                  "their_points": arm(k, "their_points", 1),
                  "helped": round(sum(r[k]["points"] > 0 for r in rows) / max(1, sum(r[k]["made"] for r in rows)), 3),
                  "made": round(sum(r[k]["made"] for r in rows) / n, 3)}
    gap = {y: [r["model"]["title"] - r["simple"]["title"] for r in rows if r["year"] == y] for y in years}
    pts = {y: [r["model"]["points"] - r["simple"]["points"] for r in rows if r["year"] == y] for y in years}
    avg = lambda d: {y: sum(v) / len(v) for y, v in d.items()}
    return {"teams": n, "before": round(sum(r["before"] for r in rows) / n, 4),
            "promised": round(sum(r["promised"] for r in rows) / n, 4), **out,
            "model_minus_simple": {"title": by_season(avg(gap)), "points": by_season(avg(pts), 1)},
            "by_season": {label(y): {k: round(sum(r[k]["title"] for r in rows if r["year"] == y) /
                                              sum(r["year"] == y for r in rows), 4) for k in ARMS}
                          for y in years}}


def run(years, leagues, methods=METHODS, with_trades=True):
    jobs = [(y, range(k, leagues, 6), methods, with_trades) for y in years for k in range(6)]
    with Pool() as pool:
        done = pool.map(play_leagues, jobs, chunksize=1)
    return [r for d in done for r in d[0]], [r for d in done for r in d[1]]


def main(years=EXAM, leagues=120, out=OUT):
    t0 = time.time()
    share = {y: whole_games(season(y)) for y in years}
    skipped = {label(y): round(x, 3) for y, x in share.items() if x < WHOLE}
    years = [y for y in years if share[y] >= WHOLE]
    table = rank_table(run(TUNE, 400, (), False)[0])
    rows = {y: list(samples(Season(y))) for y in years}
    odds_rows, trade_rows = run(years, leagues)
    result = {
        "tuned_on": [label(y) for y in TUNE], "tested_on": [label(y) for y in years], "too_many_holes": skipped,
        "lost_teams": [label(y) for y in years if y in LOST_TEAMS],
        "points": points(rows), "availability": availability(rows), "title": title(odds_rows, table),
        "trades": {"week": TRADE_WEEK, **trade_summary(trade_rows)},
    }
    if out:
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(result, indent=1) + "\n")
    print(f"done in {time.time() - t0:.0f}s")
    return result


if __name__ == "__main__":
    main()
