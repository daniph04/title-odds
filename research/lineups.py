"""Do the substitutes count? The page's shortcut against the exact answer, on seasons already played.

    python -m research.lineups

A fantasy team scores the best lineup among the players who turn up that day. The page used to take the best
lineup of expected points instead: each player's points times his chance to play, and the best ten of those.
That forgets that when a starter sits out, the manager plays somebody from the bench, so it runs low for
deep teams and for teams with doubtful stars. sim.weekly_means now works out the expected lineup exactly
(lineup.expected_lineup), taking each player's turning up as independent of the others.

Made-up leagues on five real seasons, forecast at weeks 4, 8, 12 and 16 for every week still to come, with
what the page runs: the learned forecast, opponents and teammates, and the rest rule. Three questions:

  level     Real points over forecast points. 1 is right.
  slope     Inside one league and week, do the teams the exact lineup lifts most really score more than the
            shortcut said? A slope of 1 means the lift is real, 0 that it is noise.
  error     Squared error of each team's week against its league's average, by season.

Rule, written before looking: the exact lineup ships if the slope's 95% range leaves zero out and the error
falls in at least four of the five seasons.
"""
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from title_odds.league import Season  # noqa: E402
from title_odds.replay import Board, League  # noqa: E402
from title_odds.sim import weekly_means  # noqa: E402

SEASONS = (2022, 2023, 2024, 2025, 2026)
CUTS = (4, 8, 12, 16)
OUT = ROOT / "results" / "lineups.json"


def job(arg):
    """[(year, league, week of the forecast, week, shortcut, exact, real points)] for every team."""
    year, seeds = arg
    s = Season(year)
    board, out = Board(s), []
    for seed in seeds:
        lg = League(board, seed)
        while lg.week <= max(CUTS):
            if lg.week in CUTS and board.learned("full").get(str(lg.week)):
                f, weeks, score = board.at(lg.week, "full"), range(lg.week, len(s.weeks)), lg.finish()[3]
                for t in lg.teams:
                    short, exact = (weekly_means(f, lg.rosters[t], weeks, bench) for bench in (False, True))
                    out += [(year, seed, lg.week, w, short[w], exact[w], score[t][w]) for w in weeks]
            lg.play_week()
    return out


def within(key, *columns):
    """Each column less its mean inside one league and week."""
    out = [c.astype(float).copy() for c in columns]
    for k in np.unique(key):
        m = key == k
        for c in out:
            c[m] -= c[m].mean()
    return out


def main(leagues=12):
    with Pool(6) as pool:
        parts = pool.map(job, [(y, range(k, leagues, 3)) for y in SEASONS for k in range(3)])
    r = np.array([row for p in parts for row in p])
    year, cut, week, short, exact, real = r[:, 0], r[:, 2], r[:, 3], r[:, 4], r[:, 5], r[:, 6]
    key = year * 1e6 + r[:, 1] * 1e4 + cut * 100 + week
    lift, miss = within(key, exact / short - 1, real / short - 1)

    def slope(m):
        x, y = lift[m], miss[m]
        b = (x * y).sum() / (x * x).sum()
        se = math.sqrt(((y - b * x) ** 2).sum() / (len(x) - 2) / (x * x).sum())
        return {"team_weeks": int(m.sum()), "slope": round(float(b), 2), "low": round(float(b - 1.96 * se), 2), "high": round(float(b + 1.96 * se), 2)}

    every = np.ones(len(r), bool)
    seasons = {f"{int(y) - 1}-{int(y) % 100:02d}": {"slope": slope(year == y)["slope"],
                                                    "error_cut": round(float((miss[year == y] ** 2).mean() - ((miss - lift)[year == y] ** 2).mean()), 6)}
               for y in SEASONS}
    out = {"seasons": list(seasons), "leagues": leagues * len(SEASONS), "team_weeks": len(r),
           "level": {"shortcut": round(float(real.sum() / short.sum()), 4), "exact": round(float(real.sum() / exact.sum()), 4)},
           "lift": {"mean": round(float((exact / short).mean() - 1), 4), "largest": round(float((exact / short).max() - 1), 4)},
           "slope": {"all": slope(every), "next_week": slope(week == cut), "four_weeks_on": slope(week >= cut + 4)},
           "by_season": seasons}
    out["ships"] = out["slope"]["all"]["low"] > 0 and sum(v["error_cut"] > 0 for v in seasons.values()) >= 4
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
