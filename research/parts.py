"""Do the rest rule and the substitutes make the title odds better? Each one on and off.

    python -m research.parts

Both were sized on what they are about: the rest rule on whether a player played (research/rest.py), the
substitutes on a team's points in a week (research/lineups.py). This asks the question the page is for: when it
gives a team 30% to win the title, is that closer to the truth with each part than without? Made-up leagues on
fourteen real seasons, forecast at weeks 4, 8, 12 and 16. A season counts once.

  before   the page until December 2026: no rest rule, lineups taken as the best lineup of expected points
  rest     the rest rule only
  bench    the substitutes only
  full     both: what the page runs

Nothing is fitted here, and no rule was written beforehand: both parts had already passed their own. It is
kept as a check, and it found two things worth knowing. The rest rule was sized on 2021-22 to 2025-26 and
does not travel back to seasons when teams rested players less. And the favourites win a little less often
than the page says, with or without these parts.
"""
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from title_odds import data  # noqa: E402
from title_odds.backtest import by_season, label  # noqa: E402
from title_odds.fit import CUTS  # noqa: E402
from title_odds.league import Season  # noqa: E402
from title_odds.replay import Board, League  # noqa: E402
from title_odds.sim import title_odds, weekly_means  # noqa: E402

SEASONS = (2004, 2005, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2022, 2023, 2024, 2025, 2026)
RECENT = 2022            # the rest rule was sized on the seasons from here on
ARMS = {"before": ("before", False), "rest": ("full", False), "bench": ("before", True), "full": ("full", True)}
OUT = ROOT / "results" / "parts.json"


def play(job):
    year, league_seeds = job
    board = Board(Season(year))
    s, rows = board.season, []
    for seed in league_seeds:
        lg = League(board, seed)
        while lg.week <= max(CUTS):
            if lg.week in CUTS and board.learned("full").get(str(lg.week)):
                weeks, row = range(lg.week, len(s.weeks)), {"year": year, "champion": lg.finish()[0]}
                for arm, (method, bench) in ARMS.items():
                    f = board.at(lg.week, method)
                    odds = title_odds(s.rules, {t: weekly_means(f, lg.rosters[t], weeks, bench) for t in lg.teams}, lg.remaining(),
                                      lg.wins, lg.points, s.playoff_weeks, n=2000, seed=seed)
                    row[arm] = [odds[t]["title"] for t in lg.teams]
                rows.append(row)
            lg.play_week()
    return rows


def main(leagues=60):
    years = [y for y in SEASONS if (data.CACHE / f"learned_{y}.json").exists()]
    with Pool() as pool:
        rows = [r for part in pool.map(play, [(y, range(k, leagues, 6)) for y in years for k in range(6)], chunksize=1) for r in part]
    of = lambda y: [r for r in rows if r["year"] == y]
    loss = {y: {k: sum(-math.log(max(1e-3, r[k][r["champion"]])) for r in of(y)) / len(of(y)) for k in ARMS} for y in years}

    def favourites(k, y, least=.25):
        """Teams it gave 25% or more: how often they won, less how often it said."""
        top = [(p, t == r["champion"]) for r in of(y) for t, p in enumerate(r[k]) if p >= least]
        return sum(w - p for p, w in top) / len(top)

    groups = {"all": years, "recent": [y for y in years if y >= RECENT], "older": [y for y in years if y < RECENT]}
    out = {"seasons": [label(y) for y in years], "leagues": leagues * len(years), "forecasts": len(rows) * 10,
           "log_loss": {g: {k: round(sum(loss[y][k] for y in ys) / len(ys), 4) for k in ARMS} for g, ys in groups.items()},
           "better_than_before": {g: {k: by_season({y: loss[y]["before"] - loss[y][k] for y in ys}) for k in ARMS if k != "before"} for g, ys in groups.items()},
           "favourites_won_minus_said": {g: {k: by_season({y: favourites(k, y) for y in ys}, 3) for k in ARMS} for g, ys in groups.items()},
           "by_season": {label(y): {k: round(v, 3) for k, v in loss[y].items()} for y in years}}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("log_loss", "better_than_before", "favourites_won_minus_said")}, indent=1))


if __name__ == "__main__":
    main()
