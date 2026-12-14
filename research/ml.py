"""Can machine learning beat the hand-written formula? Optional, needs numpy, scikit-learn, lightgbm, catboost.

    pip install -r research/requirements.txt
    python research/ml.py

To forecast a season, every model is trained only on seasons that came before it. One exception: the
formula is an input, and its few constants were fitted on 2024-25 and 2025-26, like everywhere else here.
Four learners see the same 40-odd numbers per player, plus the formula's own answer. The three tree models
are also averaged into a blend. They answer the same two questions as the formula: points per game, and
games played.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from title_odds.backtest import EXAM, WHOLE                                # noqa: E402
from title_odds.data import season as raw_season, whole_games       # noqa: E402
from title_odds.league import Season                                # noqa: E402
from title_odds.learned import PATH, games_row, snapshot            # noqa: E402

WALK = ROOT / ".cache"


def rows_for(year, weeks=range(3, 20), top=220):
    """Every player on every Monday: what was known that morning, and what happened next."""
    s, raw, out = Season(year), raw_season(year), []
    older = raw_season(year - 2) if year > 1997 else {}
    for w in weeks:
        if w >= len(s.weeks) - 2:
            break
        cut = s.weeks[w][0]
        for r in snapshot(s, cut, w, raw, older, top=top):
            later = [g for g in s.players[r["pid"]].games if cut <= g[0] <= s.weeks[-1][-1]]
            played = {g[0] for g in later}
            out.append({**r, "year": year, "week": w, "last10": r["x"][10], "rest": [g[4] for g in later],
                        "soon": [g[4] for g in later if g[0] < cut + 28],
                        "share": [(len(d), sum(x in played for x in d), p) for d, p in zip(r["days"], r["said"])]})
    return out


def learners(kind, seed=0):
    """Cautious settings picked in advance. They were not tuned, so a careful search could do better."""
    from catboost import CatBoostRegressor
    from lightgbm import LGBMRegressor
    from sklearn.ensemble import ExtraTreesRegressor
    from sklearn.impute import SimpleImputer
    from sklearn.neural_network import MLPRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    big = kind == "games"
    return {
        "lightgbm": LGBMRegressor(n_estimators=350, learning_rate=.025, num_leaves=15, min_child_samples=150,
                                  subsample=.7, subsample_freq=1, colsample_bytree=.5, reg_lambda=20,
                                  random_state=seed, verbose=-1),
        "catboost": CatBoostRegressor(iterations=500, learning_rate=.04, depth=5, l2_leaf_reg=20,
                                      random_seed=seed, verbose=0, allow_writing_files=False),
        "extra_trees": make_pipeline(SimpleImputer(), ExtraTreesRegressor(
            250, min_samples_leaf=60 if big else 25, max_features=.4, n_jobs=-1, random_state=seed)),
        "neural_net": make_pipeline(SimpleImputer(), StandardScaler(), MLPRegressor(
            hidden_layer_sizes=(64, 32), alpha=3, learning_rate_init=1e-3, batch_size=512, early_stopping=True, max_iter=60,
            random_state=seed)),
    }


def predict(train, test, kind):
    """Learn the formula's mistake, then correct it. Returns {learner: predictions}."""
    if kind == "points":
        x = lambda r: np.array([q["x"] for q in r])
        base = lambda r: np.array([q["formula"] for q in r])
        train = [q for q in train if len(q["rest"]) >= 3]
        y = np.array([np.mean(q["rest"]) for q in train]) - base(train)
        weight = np.sqrt([len(q["rest"]) for q in train])
        xtr, xte, b = x(train), x(test), base(test)
    else:
        def flat(r):
            f, t, w, p = [], [], [], []
            for q in r:
                for k, (n, got, said) in enumerate(q["share"]):
                    if n:
                        f.append(games_row(q["x"], k, said))
                        t.append(got / n - said)
                        w.append(n)
                        p.append(said)
            return np.array(f), np.array(t), np.array(w, float), np.array(p)
        xtr, y, weight, _ = flat(train[::2])
        xte, _, _, b = flat(test)
    out = {}
    for name, m in learners(kind).items():
        if hasattr(m, "steps"):
            last = m.steps[-1][0]
            m.fit(xtr, y, **({f"{last}__sample_weight": weight} if name == "extra_trees" else {}))
        else:
            m.fit(xtr, y, sample_weight=weight)
        out[name] = b + m.predict(xte)
    # The neural net lost to the formula on the tuning seasons, so it is reported but not blended.
    out["blend"] = np.mean([v for k, v in out.items() if k != "neural_net"], axis=0)
    return out


def grade(test, pts, games):
    top = [i for i, r in enumerate(test) if r["rank"] < 170]
    def mae(get, field):
        e = n = 0
        for i in top:
            y = test[i][field]
            if len(y) >= 3:
                e += abs(get(i) - np.mean(y)) * len(y)
                n += len(y)
        return float(e / n)
    said = {"average": lambda i: test[i]["avg"], "last10": lambda i: test[i]["last10"],
            "formula": lambda i: test[i]["formula"], **{k: (lambda i, v=v: v[i]) for k, v in pts.items()}}
    out = {"rest": {k: mae(f, "rest") for k, f in said.items()}, "soon": {k: mae(f, "soon") for k, f in said.items()}}
    err, n, j = {k: 0.0 for k in ["formula", *games]}, 0, 0
    for r in test:
        for c, got, p in r["share"]:
            if c:
                if r["rank"] < 170:
                    n += c
                    for k in err:
                        v = p if k == "formula" else float(np.clip(games[k][j], .02, .98))
                        err[k] += got * (1 - v) ** 2 + (c - got) * v ** 2
                j += 1
    return {**out, "brier": {k: v / n for k, v in err.items()}, "n": len(top)}


def main(years):
    t0, rows, result = time.time(), {}, {}
    cache = ROOT / ".cache"
    years = [y for y in years if whole_games(raw_season(y)) >= WHOLE]
    for y in range(1998, max(years) + 1):           # lockouts, the bubble and seasons with holes teach bad habits
        if y not in (1999, 2012, 2020, 2021) and whole_games(raw_season(y)) >= WHOLE:
            rows[y] = rows_for(y)
    print(f"{sum(map(len, rows.values()))} rows in {time.time() - t0:.0f}s", flush=True)
    for y in years:
        train = [r for k, v in rows.items() if k < y for r in v]
        pts, games = predict(train, rows[y], "points"), predict(train, rows[y], "games")
        result[y] = grade(rows[y], pts, games)
        table, j = {}, 0
        for i, r in enumerate(rows[y]):
            chance = []
            for c, _, p in r["share"]:
                chance.append(round(float(np.clip(games["blend"][j], .02, .98)), 4) if c else 0)
                j += bool(c)
            table.setdefault(r["week"], {})[r["pid"]] = [round(float(pts["blend"][i]), 3), chance]
        (cache / f"ml_{y}.json").write_text(json.dumps(table))
        g = result[y]
        print(y, len(train), {k: round(v, 3) for k, v in g["rest"].items()},
              {k: round(v, 4) for k, v in g["brier"].items()}, f"{time.time() - t0:.0f}s", flush=True)
    names = lambda f: list(next(iter(result.values()))[f])
    total = {f: {k: round(float(np.average([g[f][k] for g in result.values()], weights=[g["n"] for g in result.values()])), 4)
                 for k in names(f)} for f in ("rest", "soon", "brier")}
    wins = {f: {k: sum(g[f][k] < g[f]["formula"] for g in result.values()) for k in names(f)} for f in total}
    out = {"seasons": len(result), "overall": total, "seasons_better_than_formula": wins,
           "by_season": {f"{y - 1}-{y % 100:02d}": {f: {k: round(v, 4) for k, v in g[f].items()} for f in total}
                         for y, g in result.items()}}
    (ROOT / "results" / "ml.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(total, indent=1), json.dumps(wins))


if __name__ == "__main__":
    (ROOT / "results").mkdir(exist_ok=True)
    main([int(a) for a in sys.argv[1:]] or list(EXAM))
