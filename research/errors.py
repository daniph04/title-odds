"""Where the forecast misses. Written down before looking at any result.

    python -m research.errors

Every Monday from week 3 to week 15, each of the 150 players with the best season average so far gets
the formula's forecast for the next 14 days and for the rest of the regular season. The miss in fantasy
points is split in three:

- games: he played more or fewer games than the model expected;
- minutes: he played more or fewer minutes per game than the model expected;
- rate: he scored more or fewer points per minute than the model expected.

The split is exact: (games miss) + (minutes miss) + (rate miss) = the whole miss, taking the three in that
order. The share of each is its part of the mean squared miss, cross terms split evenly. Season 2023-24
is the final holdout and is not used here.
"""
import json
import statistics as st
from multiprocessing import Pool
from pathlib import Path

from title_odds.backtest import EXAM, WHOLE
from title_odds.data import season, whole_games
from title_odds.fit import TUNE
from title_odds.league import Season
from title_odds.model import PARAMS, Forecast, _recent

OUT = Path(__file__).resolve().parent.parent / "results" / "errors.json"
WEEKS = range(3, 16, 2)
TOP = 150
HORIZONS = {"next_14_days": 14, "rest_of_season": 999}


def minutes_forecast(past, prev, p=PARAMS["points"]):
    """The minutes half of points_per_game(), with last season's minutes as its pull when known."""
    new = past[::-1]
    n = len(new)
    mins = p["recent_minutes"] * _recent([g[3] for g in new[:10]], 4) + (1 - p["recent_minutes"]) * sum(g[3] for g in new) / n
    if prev and prev[0] >= 10:
        k = p["last_season_games"]
        return (mins * n + prev[1] * k) / (n + k)
    return mins


def season_rows(year):
    s = Season(year)
    end = s.weeks[-1][-1]
    rows = []
    for week in WEEKS:
        cut = s.weeks[week][0]
        f = Forecast(s, cut)
        players = [(sum(g[4] for g in pl.before(cut)) / len(pl.before(cut)), pid) for pid, pl in s.players.items() if len(pl.before(cut)) >= 5]
        for _, pid in sorted(players, reverse=True)[:TOP]:
            pl = s.players[pid]
            mu = f.mean(pid)
            m_hat = minutes_forecast(pl.before(cut), pl.prev)
            if mu <= 0 or m_hat <= 0:
                continue
            values = f.values(pid)
            for name, h in HORIZONS.items():
                stop = min(end, cut + h - 1)
                g_hat = sum(v for d, v in values.items() if d <= stop) / mu
                ahead = [g for g in pl.games if cut <= g[0] <= stop]
                g_act = len(ahead)
                m_act = sum(g[3] for g in ahead) / g_act if g_act else m_hat
                p_act = sum(g[4] for g in ahead) / g_act if g_act else mu
                r_hat, r_act = mu / m_hat, p_act / m_act if m_act else mu / m_hat
                rows.append({"year": year, "week": week, "horizon": name, "said": mu * g_hat, "got": p_act * g_act,
                             "games": (g_act - g_hat) * mu, "minutes": g_act * (m_act - m_hat) * r_hat,
                             "rate": g_act * m_act * (r_act - r_hat)})
    return rows


def shares(rows):
    parts = ("games", "minutes", "rate")
    total = st.mean((r["got"] - r["said"]) ** 2 for r in rows)
    out = {}
    for a in parts:
        own = st.mean(r[a] ** 2 for r in rows)
        cross = sum(st.mean(r[a] * r[b] for r in rows) for b in parts if b != a)
        out[a] = round((own + cross) / total, 3)
    out["check"] = round(st.mean(abs(r["got"] - r["said"] - sum(r[p] for p in parts)) for r in rows), 6)
    out["root_mean_squared_miss"] = round(total ** .5, 1)
    out["mean_miss"] = {p: round(st.mean(r[p] for r in rows), 2) for p in parts}
    out["rows"] = len(rows)
    return out


def main():
    exam = [y for y in EXAM if whole_games(season(y)) >= WHOLE]     # the same 11 seasons as the exam
    years = list(TUNE) + exam
    with Pool(6) as pool:
        rows = [r for part in pool.map(season_rows, years) for r in part]
    out = {}
    for group, ys in (("tuning", TUNE), ("exam", exam)):
        out[group] = {h: shares([r for r in rows if r["horizon"] == h and r["year"] in ys]) for h in HORIZONS}
        out[group]["by_season"] = {str(y): {h: shares([r for r in rows if r["horizon"] == h and r["year"] == y]) for h in HORIZONS} for y in ys}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({g: {h: out[g][h] for h in HORIZONS} for g in out}, indent=1))


if __name__ == "__main__":
    main()
