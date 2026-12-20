"""The checks a quant desk would run on this backtest. Written down before looking at any result.

    python -m research.edge collect tune|exam     first, once: plays the leagues and saves every candidate trade
    python -m research.quant

1. Deflated Sharpe ratio (Bailey and Lopez de Prado, 2014). Try enough strategies and one will look good by
   luck. How many useless ones would it take to match the gain of the trades the page picks?
2. Probability of backtest overfitting (Bailey, Borwein, Lopez de Prado and Zhu, 2017). Choose the best of
   several trading rules on half of the seasons. How often is it below the median on the other half?
3. Meta-labeling (Lopez de Prado, 2018). The first model proposes trades. A second one, trained on how such
   proposals ended, picks among them or passes. It never sees the season it is graded on, nor the ones next to it.
4. Correlation. Do NBA teammates have good and bad nights together? The simulator says no.

Rule for shipping 3: it must add title odds to what the page does now, and the 95% range over the exam seasons,
one observation per season, must leave zero out. 4 is worth modelling from an average correlation of 0.05.
"""
import itertools
import json
import math
import random
import statistics as st
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from title_odds.backtest import by_season
from title_odds.data import CACHE
from title_odds.league import Season
from research.edge import best, per_season

OUT = Path(__file__).resolve().parent.parent / "results" / "quant.json"
N = st.NormalDist()
FEATURES = ("title", "points", "model", "average")


def pick(key, at_least=0.0, ok=lambda o: True):
    """A trading rule: the candidate with the most `key`, or nothing if it promises too little."""
    def rule(options):
        o = max(filter(ok, options), key=lambda o: o[key], default=None)
        return o if o and o[key] > at_least else None
    return rule


RULES = {"page": best, "most_points": pick("points"), "formula": pick("model"), "season_average": pick("average"),
         "first_found": lambda o: o[0] if o else None, "last_found": lambda o: o[-1] if o else None,
         "over_1": pick("title", .01), "over_2": pick("title", .02), "over_3": pick("title", .03), "over_5": pick("title", .05),
         "formula_agrees": pick("title", ok=lambda o: o["model"] > 0), "average_agrees": pick("title", ok=lambda o: o["average"] > 0),
         "both_agree": pick("title", ok=lambda o: min(o["model"], o["average"]) > 0)}


def gain(rows, rule, unit="title"):
    return per_season(rows, lambda r: (rule(r["options"]) or {}).get("real_" + unit, 0))


def deflated(gains, trials):
    """Chance that the true Sharpe ratio beats the best of `trials` useless strategies, one return per season.
    With so few seasons the ratio itself is noisy, so the spread between trials is the one pure luck would give."""
    n, m, s = len(gains), st.mean(gains), st.stdev(gains)
    sr, z = m / s, [(x - m) / s for x in gains]
    skew, kurt = st.mean(x ** 3 for x in z), st.mean(x ** 4 for x in z)
    g, spread = 0.5772156649, math.sqrt(1 / (n - 1))
    luck = spread * ((1 - g) * N.inv_cdf(1 - 1 / trials) + g * N.inv_cdf(1 - 1 / (trials * math.e))) if trials > 1 else 0.0
    return N.cdf((sr - luck) * math.sqrt(n - 1) / math.sqrt(1 - skew * sr + (kurt - 1) / 4 * sr ** 2))


def by_luck(gains, trials, runs=400_000):
    """The same question without any formula: useless strategies with as many seasons, drawn at random."""
    n = len(gains)
    t = st.mean(gains) / st.stdev(gains) * math.sqrt(n)
    x = np.random.default_rng(1).standard_normal((runs, n))
    p = float((x.mean(1) / x.std(1, ddof=1) * math.sqrt(n) >= t).mean())
    return t, p, 1 - (1 - p) ** trials


def overfitting(table):
    """table: {rule: {season: gain}}. Every way to split the seasons in two halves."""
    years, names = sorted(next(iter(table.values()))), list(table)
    below, lost, page = [], [], []
    for half in itertools.combinations(years, len(years) // 2):
        rest = [y for y in years if y not in half]
        seen, unseen = ({k: st.mean(table[k][y] for y in q) for k in names} for q in (half, rest))
        top = max(names, key=seen.get)
        below.append(unseen[top] < st.median(unseen.values()))
        lost.append(seen[top] - unseen[top])
        page.append(unseen[top] - unseen["page"])
    return {"splits": len(below), "below_median": round(st.mean(below), 3), "gain_lost_on_unseen_seasons": round(st.mean(lost), 4),
            "chosen_rule_minus_page": round(st.mean(page), 4)}


def design(options):
    x = np.array([[o[k] for k in FEATURES] for o in options], float)
    x[:, 1:] /= 100
    x[:, 0] *= 100
    return np.column_stack([np.ones(len(x)), x, x[:, 1] - x[:, 2], x[:, 1] - x[:, 3]])


def meta(exam, tune):
    """{season: gain} for trades chosen by a ridge regression and by boosted trees on what trades delivered."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    out = {"linear": {}, "trees": {}}
    for year in sorted({r["year"] for r in exam}):
        rows = [o for r in exam + tune if abs(r["year"] - year) > 1 for o in r["options"]]
        x, y = design(rows), np.array([o["real_points"] for o in rows], float)
        ridge = np.linalg.solve(x.T @ x + np.diag([0] + [100.0] * (x.shape[1] - 1)), x.T @ y)
        trees = HistGradientBoostingRegressor(max_depth=3, max_iter=80, learning_rate=.05, min_samples_leaf=400, random_state=1).fit(x[:, 1:], y)
        test = [r for r in exam if r["year"] == year]
        for name, f in (("linear", lambda q: q @ ridge), ("trees", lambda q: trees.predict(q[:, 1:]))):
            chosen = []
            for r in test:
                o = r["options"]
                v = f(design(o)) if o else [0]
                k = int(np.argmax(v))
                chosen.append(o[k] if v[k] > 0 else {"real_title": 0, "real_points": 0})
            out[name][year] = {u: st.mean(c["real_" + u] for c in chosen) for u in ("title", "points")}
    return out


def teammates(year):
    """Average correlation, game by game, of two regulars of one NBA team, and of two who are not teammates
    but played the same night. Each player's season average is taken out first."""
    s, rng = Season(year), random.Random(year)
    dev = {}
    for pid, pl in s.players.items():
        if len(pl.games) >= 40 and len({g[1] for g in pl.games}) == 1 and st.mean(g[3] for g in pl.games) >= 22:
            m, sd = st.mean(g[4] for g in pl.games), st.stdev(g[4] for g in pl.games)
            dev[pid] = (pl.games[0][1], {g[0]: (g[4] - m) / sd for g in pl.games})
    pairs = list(itertools.combinations(dev, 2))
    same = [p for p in pairs if dev[p[0]][0] == dev[p[1]][0]]
    other = rng.sample([p for p in pairs if dev[p[0]][0] != dev[p[1]][0]], len(same))

    def average(pairs):
        products = [dev[a][1][d] * dev[b][1][d] for a, b in pairs for d in dev[a][1].keys() & dev[b][1].keys()]
        return st.mean(products)
    return year, average(same), average(other)


def main():
    exam, tune = (json.loads((CACHE / f"edge_{n}.json").read_text())["trades"] for n in ("exam", "tune"))
    table = {k: gain(exam, f) for k, f in RULES.items()}
    now = {u: gain(exam, best, u) for u in ("title", "points")}
    page = list(now["title"].values())
    years = sorted(now["title"])
    out = {"deflated_sharpe": {str(n): round(deflated(page, n), 4) for n in (1, 10, 30, 100, 1000)},
           "best_of_useless": {str(n): round(by_luck(page, n)[2], 4) for n in (1, 10, 30, 100, 1000)},
           "t": round(by_luck(page, 1)[0], 2),
           "rules": {k: by_season(v) for k, v in table.items()}, "overfitting": overfitting(table)}
    second = meta(exam, tune)
    out["meta"] = {k: {u: {"mean": round(st.mean(v[y][u] for y in years), 4),
                           "better": by_season({y: v[y][u] - now[u][y] for y in years}, 4 if u == "title" else 1)}
                       for u in ("title", "points")} for k, v in second.items()}
    with Pool(6) as pool:
        mates = pool.map(teammates, years)
    out["teammates"] = {"same_team": by_season({y: a for y, a, _ in mates}), "other_teams": by_season({y: b for y, _, b in mates})}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
