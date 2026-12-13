"""Grade every forecast against what really happened, on seasons the model was not fitted on.

    python -m title_odds backtest

Four questions, each against a simple rival:
  1. points      How close is the per-game projection?        v season average, last 10 games
  2. availability When it says 70%, do they play 70%?         v everybody stays healthy
  3. title       When it says 30%, do they win 30%?           v equal odds, standings, season averages
  4. trades      Do the trades it picks really win titles?    v a random even trade
"""
import json
import math
import random
import time
from multiprocessing import Pool
from pathlib import Path

from .fit import CUTS, TUNE, error, samples
from .league import Season
from .model import play_probability, points_per_game
from .replay import Board, League
from .sim import seeds, title_odds, weekly_means
from .trades import best_trade, even_trades, swap

TEST = (2023, 2024)
OUT = Path(__file__).resolve().parent.parent / "results" / "backtest.json"
TRADE_WEEK = 8
PREDICT = {
    "model": lambda r: points_per_game(r["past"], r["prev"]),
    "average": lambda r: sum(g[4] for g in r["past"]) / len(r["past"]),
    "last10": lambda r: sum(g[4] for g in r["past"][-10:]) / len(r["past"][-10:]),
}


def label(year):
    return f"{year - 1}-{year % 100}"


def points(rows):
    """Rows keep only the games left in the fantasy season, so 400 days means 'the rest of it'."""
    cuts = sorted({r["cut"] for r in rows})
    return {
        "players": len(rows),
        "next_4_weeks": {k: round(error(rows, f, 28), 3) for k, f in PREDICT.items()},
        "rest_of_season": {k: round(error(rows, f, 400), 3) for k, f in PREDICT.items()},
        "by_week": [{"week": c // 7 + 1, **{k: round(error([r for r in rows if r["cut"] == c], f, 28), 3)
                                           for k, f in PREDICT.items()}} for c in cuts],
    }


def availability(rows):
    bins = [[0, 0.0, 0] for _ in range(10)]
    far = {}
    brier = healthy = n = 0
    for r in rows:
        played = {g[0] for g in r["next"]}
        for d in r["ahead"]:
            p, ok = play_probability(d - r["cut"], r["streak"], r["rate"]), d in played
            b = bins[min(9, int(p * 10))]
            b[0] += 1
            b[1] += p
            b[2] += ok
            brier += (p - ok) ** 2
            healthy += 1 - ok
            n += 1
            if r["streak"] == 0:
                f = far.setdefault(min((d - r["cut"]) // 14, 9), [0, 0.0, 0])
                f[0] += 1
                f[1] += p
                f[2] += ok
    return {"games": n, "brier": round(brier / n, 4), "brier_everybody_healthy": round(healthy / n, 4),
            "bins": [{"n": c, "said": round(s / c, 3), "played": round(k / c, 3)} for c, s, k in bins if c >= 200],
            "healthy_today": [{"weeks_ahead": 2 * h + 1, "n": c, "said": round(s / c, 3), "played": round(k / c, 3)}
                              for h, (c, s, k) in sorted(far.items()) if c >= 200]}


def play_leagues(job):
    """Title forecasts, and trades, for a batch of made-up leagues on one real season."""
    year, league_seeds, with_trades = job
    board = Board(Season(year))
    s, odds_rows, trade_rows = board.season, [], []
    for seed in league_seeds:
        lg = League(board, seed)
        while lg.week <= max(CUTS):
            if lg.week in CUTS:
                weeks = range(lg.week, len(s.weeks))
                champion, _, top, score = lg.finish()
                row = {"year": year, "league": seed, "week": lg.week, "champion": champion}
                rank = seeds(lg.wins, lg.points)
                row["rank"] = [rank.index(t) for t in lg.teams]
                for method in ("model", "average"):
                    f = board.at(lg.week, method)
                    means = {t: weekly_means(f, lg.rosters[t], weeks) for t in lg.teams}
                    o = title_odds(s.rules, means, lg.remaining(), lg.wins, lg.points, s.playoff_weeks,
                                   n=4000, seed=seed)
                    row[method] = [o[t]["title"] for t in lg.teams]
                    if method == "model":
                        row["playoffs"], row["made"] = [o[t]["playoffs"] for t in lg.teams], top
                odds_rows.append(row)
                if with_trades and lg.week == TRADE_WEEK:
                    trade_rows += trades(board, lg, champion, score, seed)
            lg.play_week()
    return odds_rows, trade_rows


def trades(board, lg, champion, score, seed, teams=3):
    s, f, rng = board.season, board.at(lg.week), random.Random(seed)
    weeks = range(lg.week, len(s.weeks))
    means = {t: weekly_means(f, lg.rosters[t], weeks) for t in lg.teams}
    out = []
    for me in rng.sample(lg.teams, teams):
        gain, pick = best_trade(f, lg.rosters, me, lg.remaining(), lg.wins, lg.points, means, n=1500)
        options = even_trades(f, lg.rosters, me)
        row = {"year": lg.season.year, "league": seed, "before": champion == me, "promised": gain}
        playoff = lambda sc, t: sum(sc[t][w] for w in s.playoff_weeks)
        for name, trade in (("model", pick), ("random", rng.choice(options) if options else None)):
            won, extra = champion == me, 0.0
            if trade:
                them, give, get = trade
                new = swap(lg.rosters, me, them, give, get)
                real = {**score, **{t: {w: board.score(new[t], w) for w in weeks} for t in (me, them)}}
                won, extra = lg.settle(real)[0] == me, playoff(real, me) - playoff(score, me)
            row[name] = {"title": won, "points": round(extra, 1), "made": bool(trade)}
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
    methods = {"model": lambda r: r["model"], "average": lambda r: r["average"],
               "standings": lambda r: [table[r["week"]][k] for k in r["rank"]], "equal": lambda r: [0.1] * 10}

    def score(q, f):
        loss = sum(-math.log(max(1e-3, f(r)[r["champion"]])) for r in q) / len(q)
        brier = sum((p - (t == r["champion"])) ** 2 for r in q for t, p in enumerate(f(r))) / (10 * len(q))
        hit = sum(max(range(10), key=lambda t: f(r)[t]) == r["champion"] for r in q) / len(q)
        return {"log_loss": round(loss, 3), "brier": round(brier, 4), "favourite_won": round(hit, 3)}

    def calibration(q, f, edges=(0, .02, .05, .1, .15, .2, .3, .4, .5, .65, 1.01)):
        out = []
        for lo, hi in zip(edges, edges[1:]):
            c = [(p, t == r["champion"]) for r in q for t, p in enumerate(f(r)) if lo <= p < hi]
            if len(c) >= 30:
                out.append({"n": len(c), "said": round(sum(p for p, _ in c) / len(c), 3),
                            "won": round(sum(w for _, w in c) / len(c), 3)})
        return out

    return {"forecasts": len(rows) * 10, "leagues": len({(r["year"], r["league"]) for r in rows}),
            "overall": {k: score(rows, f) for k, f in methods.items()},
            "by_week": [{"week": c, **{k: score([r for r in rows if r["week"] == c], f) for k, f in methods.items()}}
                        for c in CUTS],
            "by_season": {label(y): {k: score([r for r in rows if r["year"] == y], f) for k, f in methods.items()}
                          for y in sorted({r["year"] for r in rows})},
            "calibration": {k: calibration(rows, methods[k]) for k in ("model", "average")}}


def trade_summary(rows):
    def summary(q):
        n = len(q)
        out = {"teams": n, "before": round(sum(r["before"] for r in q) / n, 4),
               "promised": round(sum(r["promised"] for r in q) / n, 4)}
        for k in ("model", "random"):
            leagues, rng = {}, random.Random(0)
            for r in q:
                leagues.setdefault((r["year"], r["league"]), []).append(r[k]["title"] - r["before"])
            groups = list(leagues.values())
            boot = []
            for _ in range(2000):                           # resample whole leagues, not single teams
                g = rng.choices(groups, k=len(groups))
                boot.append(sum(map(sum, g)) / sum(map(len, g)))
            boot.sort()
            out[k] = {"after": round(sum(r[k]["title"] for r in q) / n, 4),
                      "gain": round(sum(r[k]["title"] - r["before"] for r in q) / n, 4),
                      "gain_95": [round(boot[50], 4), round(boot[1949], 4)],
                      "playoff_points": round(sum(r[k]["points"] for r in q) / n, 1),
                      "helped": round(sum(r[k]["points"] > 0 for r in q) / n, 3),
                      "made": round(sum(r[k]["made"] for r in q) / n, 3)}
        return out
    return {**summary(rows), "by_season": {label(y): summary([r for r in rows if r["year"] == y])
                                           for y in sorted({r["year"] for r in rows})}}


def run(years=TEST, leagues=400, with_trades=True):
    jobs = [(y, range(k, leagues, 16), with_trades) for y in years for k in range(16)]
    with Pool() as pool:
        done = pool.map(play_leagues, jobs, chunksize=1)
    return [r for d in done for r in d[0]], [r for d in done for r in d[1]]


def main(years=TEST, leagues=400, out=OUT):
    t0 = time.time()
    table = rank_table(run(TUNE, leagues, False)[0])
    rows = {y: list(samples(Season(y))) for y in years}
    every = [r for y in years for r in rows[y]]
    odds_rows, trade_rows = run(years, leagues)
    result = {
        "tuned_on": [label(y) for y in TUNE], "tested_on": [label(y) for y in years],
        "points": {**points(every), "by_season": {label(y): points(rows[y])["rest_of_season"] for y in years}},
        "availability": availability(every),
        "title": title(odds_rows, table),
        "trades": {"week": TRADE_WEEK, **trade_summary(trade_rows)},
    }
    if out:
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(result, indent=1) + "\n")
    print(f"done in {time.time() - t0:.0f}s")
    return result


if __name__ == "__main__":
    main()
