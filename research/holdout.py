"""The final exam on 2023-24, opened once. Written down before it is run (20-12-2026).

    python -m research.holdout        needs numpy and catboost

1. The forecast the page would have made during 2023-24: the learned correction trained only on the seasons
   before it, exactly as research/train.py does for every exam season. Saved as .cache/learned_2024.json.
2. The availability package, chosen from research/availability.py: three changes to the chance to play.
   One shift for every game, one for the second night of a back-to-back, and one for the last 35 days of the
   regular season when the team had won under 40% of its games. Rest grew over the years, so the sizes are
   fitted on the four most recent development seasons: 2021-22, 2022-23, 2024-25 and 2025-26.

Rule for shipping: it must cut the log loss of "did he play" on 2023-24, and the 95% range over 2,000
resamples of players must stay above zero.
"""
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ml import WHOLE, rows_for, raw_season, whole_games          # noqa: E402
from train import export, train                                  # noqa: E402
from title_odds.data import CACHE                                # noqa: E402
from title_odds.learned import forecast                          # noqa: E402
from research.availability import IDEAS, first_seasons, fit, loss, season_rows   # noqa: E402

YEAR = 2024
RECENT = (2022, 2023, 2025, 2026)
USE = [IDEAS.index("second_night"), IDEAS.index("late_losing")]
OUT = Path(__file__).resolve().parent.parent / "results" / "holdout.json"


def learned_2024():
    path = CACHE / f"learned_{YEAR}.json"
    if path.exists():
        return
    years = [y for y in range(1998, YEAR) if y not in (1999, 2012, 2020, 2021) and whole_games(raw_season(y)) >= WHOLE]
    with Pool(6) as pool:
        rows = dict(zip(years + [YEAR], pool.map(rows_for, years + [YEAR])))
    points, games = map(export, train([r for y in years for r in rows[y]]))
    table = {}
    for w in sorted({r["week"] for r in rows[YEAR]}):
        f = forecast([r for r in rows[YEAR] if r["week"] == w], {"points": points, "games": games})
        table[w] = {p: [round(mu, 3), [round(c, 4) for c in chance]] for p, (mu, chance) in f.items()}
    path.write_text(json.dumps(table))


def arrays(rows):
    p = np.array([r[1] for r in rows])
    x = np.array([[1.0] + [r[3][i] for i in USE] for r in rows])
    return np.log(p / (1 - p)), x, np.array([r[2] for r in rows], float), np.array([r[4] for r in rows]), p


def main():
    learned_2024()
    first = first_seasons()
    with Pool(5) as pool:
        parts = pool.map(season_rows, [(y, first) for y in RECENT + (YEAR,)])
    dev = [r for part in parts[:-1] for r in part]
    test = parts[-1]
    o, x, y, _, _ = arrays(dev)
    b = fit(o, x, y)
    o, x, y, pid, p = arrays(test)
    gain = loss(o, x[:, :0], y, np.zeros(0)) - loss(o, x, y, b)
    players = sorted(set(pid))
    index = {q: i for i, q in enumerate(players)}
    per = np.zeros(len(players)); count = np.zeros(len(players))
    np.add.at(per, [index[q] for q in pid], gain)
    np.add.at(count, [index[q] for q in pid], 1)
    rng = np.random.default_rng(1)
    draws = []
    for _ in range(2000):
        k = rng.integers(0, len(players), len(players))
        draws.append(per[k].sum() / count[k].sum())
    low, high = np.quantile(draws, [.025, .975])
    late = x[:, 2] == 1
    out = {"sizes": {"every_game": round(float(b[0]), 3), "second_night": round(float(b[1]), 3), "late_losing": round(float(b[2]), 3)},
           "rows": int(len(y)), "players": len(players),
           "said": round(float(p.mean()), 4), "played": round(float(y.mean()), 4),
           "said_after": round(float((1 / (1 + np.exp(-(o + x @ b)))).mean()), 4),
           "late_losing": {"rows": int(late.sum()), "said": round(float(p[late].mean()), 4), "played": round(float(y[late].mean()), 4)},
           "second_night": {"rows": int((x[:, 1] == 1).sum()), "said": round(float(p[x[:, 1] == 1].mean()), 4), "played": round(float(y[x[:, 1] == 1].mean()), 4)},
           "log_loss_cut": {"mean": round(float(gain.mean()), 5), "low": round(float(low), 5), "high": round(float(high), 5)},
           "ship": bool(low > 0)}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
