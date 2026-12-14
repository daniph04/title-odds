"""Train the model the dashboard uses: one CatBoost for points, one for the chance to play.

    python research/train.py

First it forecasts every exam and tuning season with models trained only on the seasons before it, for
`python -m title_odds backtest`. Then it trains on every season there is and writes title_odds/learned.json,
which needs no library to read. Run it once a year, when a season ends.
"""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from catboost import CatBoostRegressor

from ml import EXAM, PATH, ROOT, WHOLE, games_row, raw_season, rows_for, whole_games
from title_odds.fit import TUNE
from title_odds.learned import forecast, total


def fit(x, y, w):
    return CatBoostRegressor(iterations=500, learning_rate=.04, depth=5, l2_leaf_reg=20, random_seed=0,
                             verbose=0, allow_writing_files=False).fit(np.array(x), np.array(y), sample_weight=np.array(w))


def export(model):
    """CatBoost's own file, cut down to the questions and the leaves."""
    with tempfile.TemporaryDirectory() as d:
        model.save_model(f"{d}/m.json", format="json")
        m = json.loads(Path(f"{d}/m.json").read_text())
    scale, bias = m["scale_and_bias"]
    trees = [[[[q["float_feature_index"], float(f"{q['border']:.9g}")] for q in t["splits"]],
              [round(v * scale, 5) for v in t["leaf_values"]]] for t in m["oblivious_trees"]]
    return {"bias": bias[0], "trees": trees}


def train(rows):
    good = [r for r in rows if len(r["rest"]) >= 3]
    points = fit([r["x"] for r in good], [np.mean(r["rest"]) - r["formula"] for r in good], [len(r["rest"]) ** .5 for r in good])
    share = [(r, k, n, got, p) for r in rows[::2] for k, (n, got, p) in enumerate(r["share"]) if n]
    games = fit([games_row(r["x"], k, p) for r, k, *_, p in share], [got / n - p for *_, n, got, p in share], [n for _, _, n, _, _ in share])
    return points, games


def main():
    years = [y for y in range(1998, max(TUNE) + 1) if y not in (1999, 2012, 2020, 2021) and whole_games(raw_season(y)) >= WHOLE]
    rows = {y: rows_for(y) for y in years}
    print(len(years), "seasons,", sum(map(len, rows.values())), "rows", flush=True)
    misses = {}
    for y in [y for y in years if y in EXAM or y in TUNE]:
        points, games = map(export, train([r for k in years if k < y for r in rows[k]]))
        table = {}
        for w in sorted({r["week"] for r in rows[y]}):
            f = forecast([r for r in rows[y] if r["week"] == w], {"points": points, "games": games})
            for r in rows[y]:
                if r["week"] == w and r["rank"] < 170 and len(r["rest"]) >= 10:
                    misses.setdefault(min(r["x"][4] // 10, 3), []).append(abs(np.mean(r["rest"]) - f[r["pid"]][0]))
            table[w] = {p: [round(mu, 3), [round(c, 4) for c in chance]] for p, (mu, chance) in f.items()}
        (ROOT / ".cache" / f"learned_{y}.json").write_text(json.dumps(table))
        print(y, flush=True)
    models = train([r for k in years for r in rows[k]])
    out = {"trained_on": [f"{y - 1}-{y % 100:02d}" for y in years], "rows": sum(map(len, rows.values())),
           # How far off it was 8 times out of 10, after 3-9, 10-19, 20-29 and 30 or more games.
           "within": [round(float(np.quantile(misses[k], .8)), 1) for k in range(4)],
           "points": export(models[0]), "games": export(models[1])}
    test = rows[years[-1]][:400]
    gap = max(abs(total(out["points"], r["x"]) - p) for r, p in zip(test, models[0].predict(np.array([r["x"] for r in test]))))
    assert gap < .01, f"the exported trees disagree with CatBoost by {gap}"
    PATH.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(f"{PATH.name}: {PATH.stat().st_size / 1024:.0f} KB, at most {gap:.5f} points from CatBoost")


if __name__ == "__main__":
    sys.exit(main())
