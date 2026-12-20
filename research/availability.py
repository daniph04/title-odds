"""Who plays: eight ideas from how NBA teams rest and how players get hurt. Written down before looking at
any result.

    python -m research.availability        needs numpy

The forecast to beat is the one the page uses: the learned chance to play, by fortnight, saved walk-forward
for every season (.cache/learned_YYYY.json). Every other Monday from week 3, each of the 150 best players gets
it for every game his team has left. Each idea moves that chance up or down, with its size fitted on the two
tuning seasons only, and is graded on the 11 exam seasons by the log loss of "did he play".

1. second_night: his team played the day before.
2. second_night_heavy: the same, and he averages 30 minutes or more.
3. second_night_veteran: the same, and he has 10 or more earlier seasons on file.
4. veteran: 10 or more earlier seasons on file (the file starts in 1996-97, so early seasons count fewer).
5. late_losing: one of the last 35 days of the regular season, and his team had won under 40% of its games
   on the Monday of the forecast.
6. late_winning: the same, and his team had won 65% or more.
7. fragile: over his last three seasons he played under 70% of his team's games.
8. back_lately: in the 30 days before the forecast he came back from 8 or more missed team games.

Rule for shipping: an idea must cut the log loss in the exam seasons, one observation per season, with
t >= 3.3 (a 5% test with eight tries, Bonferroni, 10 degrees of freedom). The exam seasons have been looked
at before, so a pass is a second look. Season 2023-24 is the final holdout and is not used here.

Added after the first run, before the second (20-12-2026). The first run also graded the last NBA week, which
fantasy leagues do not play and the model never forecasts; now every game stops where the fantasy season stops.
It also showed that rest grew over the years, so a size fitted on 2024-26 is too big for 2004-2023. A second
grading fits the size on every season but the one graded (13 seasons, leave one out), as the evaluation
research recommends. The same t >= 3.3 applies, and an idea that passes it still has to help on 2023-24,
opened once, before it ships.
"""
import json
import math
import statistics as st
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from title_odds.backtest import EXAM, WHOLE
from title_odds.data import CACHE, season, whole_games
from title_odds.fit import TUNE
from title_odds.league import Season

OUT = Path(__file__).resolve().parent.parent / "results" / "availability.json"
IDEAS = ("second_night", "second_night_heavy", "second_night_veteran", "veteran", "late_losing", "late_winning",
         "fragile", "back_lately")
WEEKS = range(3, 20, 2)
TOP = 150
T_NEEDED = 3.3


def first_seasons():
    """{player id: first season on file}"""
    first = {}
    for y in range(1997, 2028):
        path = CACHE / f"season_{y}.json"
        if path.exists():
            for pid in json.loads(path.read_text()):
                first.setdefault(pid, y)
    return first


def share_played(year, pid, older):
    """Games he played over team games, in the seasons before `year` where he played at all (last three)."""
    played = team = 0
    for raw, teams in older:
        g = raw.get(pid, {}).get("games", [])
        g = [x for x in g if x[4] > 0]
        if g:
            played += len(g)
            team += sum(teams[t] for t in {x[1] for x in g}) / len({x[1] for x in g})
    return played / team if team else None


def team_games(raw):
    days = {}
    for p in raw.values():
        for g in p["games"]:
            days.setdefault(g[1], set()).add(g[0])
    return {t: len(d) for t, d in days.items()}


def results(raw):
    """{(team, date): won} from the players' points."""
    score = {}
    for p in raw.values():
        for g in p["games"]:
            score[g[1], g[0]] = score.get((g[1], g[0]), 0) + g[5]
            score.setdefault((g[2], g[0]), score.get((g[2], g[0]), 0))
    out = {}
    for p in raw.values():
        for g in p["games"]:
            a, b = score.get((g[1], g[0])), score.get((g[2], g[0]))
            if a and b:
                out[g[1], g[0]] = a > b
    return out


def season_rows(job):
    year, first = job
    raw, s = season(year), Season(year)
    learned = json.loads((CACHE / f"learned_{year}.json").read_text())
    older = [(r, team_games(r)) for r in (season(y) for y in range(year - 3, year)) if r]
    won = results(raw)
    last = max(d for t in s.sched for d in s.sched[t])          # end of the NBA regular season
    stop = s.weeks[-1][-1]                                        # end of the fantasy season
    rows = []
    for week in WEEKS:
        if str(week) not in learned or week >= len(s.weeks):
            continue
        cut = s.weeks[week][0]
        date = s.date(cut).isoformat()
        record = {}
        for (t, d), w in won.items():
            if d < date:
                record.setdefault(t, []).append(w)
        best = sorted(learned[str(week)].items(), key=lambda kv: -kv[1][0])[:TOP]
        for pid, (_, chance) in best:
            pl = s.players.get(pid)
            if pl is None:
                continue
            past = pl.before(cut)
            if not past:
                continue
            team = s.team_of(pl, cut)
            played = {g[0] for g in pl.games}
            minutes = sum(g[3] for g in past) / len(past)
            seasons_before = year - first.get(pid, year)
            share = share_played(year, pid, older)
            done = sorted(d for d in s.sched[team] if d < cut)
            gaps, run, back = [], 0, False
            for d in done:
                if d in played:
                    if run >= 8 and d >= cut - 30:
                        back = True
                    run = 0
                else:
                    run += 1
            r = record.get(team, [])
            pct = sum(r) / len(r) if len(r) >= 10 else None
            for d in sorted(x for x in s.sched[team] if cut <= x <= stop):
                k = min((d - cut) // 14, len(chance) - 1)
                p = chance[k]
                if not p or p != p:
                    continue
                second = (d - 1) in s.sched[team]
                late = d > last - 35
                x = {"second_night": second, "second_night_heavy": second and minutes >= 30,
                     "second_night_veteran": second and seasons_before >= 10, "veteran": seasons_before >= 10,
                     "late_losing": late and pct is not None and pct < .40, "late_winning": late and pct is not None and pct >= .65,
                     "fragile": share is not None and share < .70, "back_lately": back}
                rows.append((year, min(max(p, .02), .98), int(d in played), [int(x[i]) for i in IDEAS], pid))
    return rows


def fit(o, x, y, ridge=1.0):
    b = np.zeros(x.shape[1])
    for _ in range(25):
        p = 1 / (1 + np.exp(-(o + x @ b)))
        g = x.T @ (y - p) - ridge * b
        h = (x * (p * (1 - p))[:, None]).T @ x + ridge * np.eye(x.shape[1])
        step = np.linalg.solve(h, g)
        b += step
        if abs(step).max() < 1e-7:
            break
    return b


def loss(o, x, y, b):
    p = 1 / (1 + np.exp(-(o + x @ b)))
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def by_season(values, digits=5):
    v = list(values.values())
    m, sd = st.mean(v), st.stdev(v)
    t = m / (sd / math.sqrt(len(v))) if sd else float("inf")
    half = 2.228 * sd / math.sqrt(len(v))
    return {"mean": round(m, digits), "low": round(m - half, digits), "high": round(m + half, digits),
            "t": round(t, 2), "seasons_up": sum(x > 0 for x in v), "seasons": len(v)}


def main():
    exam = [y for y in EXAM if whole_games(season(y)) >= WHOLE]
    first = first_seasons()
    with Pool(6) as pool:
        parts = pool.map(season_rows, [(y, first) for y in list(TUNE) + exam])
    rows = [r for part in parts for r in part]
    year = np.array([r[0] for r in rows])
    p = np.array([r[1] for r in rows])
    o, y = np.log(p / (1 - p)), np.array([r[2] for r in rows], float)
    x = np.array([r[3] for r in rows], float)
    tune, test = np.isin(year, TUNE), np.isin(year, exam)
    out = {"rows": {"tuning": int(tune.sum()), "exam": int(test.sum())},
           "calibration": {g: {"said": round(float(p[m].mean()), 4), "played": round(float(y[m].mean()), 4)}
                           for g, m in (("tuning", tune), ("exam", test))},
           "how_often": {k: round(float(x[test, i].mean()), 4) for i, k in enumerate(IDEAS)},
           "played_when_true": {k: {"said": round(float(p[test & (x[:, i] == 1)].mean()), 4), "played": round(float(y[test & (x[:, i] == 1)].mean()), 4)}
                                for i, k in enumerate(IDEAS) if (test & (x[:, i] == 1)).any()},
           "ideas": {}}
    base = loss(o, x[:, :0], y, np.zeros(0))
    for i, k in enumerate(IDEAS):
        b = fit(o[tune], x[tune][:, [i]], y[tune])
        new = loss(o, x[:, [i]], y, b)
        gain = {int(z): float((base[year == z] - new[year == z]).mean()) for z in exam}
        out["ideas"][k] = {"size_on_tuning": round(float(b[0]), 3), "exam": by_season(gain), "ship": by_season(gain)["t"] >= T_NEEDED}
    every = list(TUNE) + exam
    for i, k in enumerate(IDEAS):
        gain = {}
        for z in every:
            rest = year != z
            b = fit(o[rest], x[rest][:, [i]], y[rest])
            m = year == z
            gain[int(z)] = float((base[m] - loss(o[m], x[m][:, [i]], y[m], b)).mean())
        exam_gain = {z: v for z, v in gain.items() if z in exam}
        out["ideas"][k]["leave_one_out"] = {"size_all_seasons": round(float(fit(o, x[:, [i]], y)[0]), 3), "exam": by_season(exam_gain),
                                            "tuning": {str(z): round(gain[z], 5) for z in TUNE}, "ship": by_season(exam_gain)["t"] >= T_NEEDED}
    out["by_season"] = {str(int(z)): {k: {"said": round(float(p[(year == z) & (x[:, i] == 1)].mean()), 3), "played": round(float(y[(year == z) & (x[:, i] == 1)].mean()), 3)}
                                      for i, k in enumerate(IDEAS) if ((year == z) & (x[:, i] == 1)).any()} | {"all": {"said": round(float(p[year == z].mean()), 3), "played": round(float(y[year == z].mean()), 3)}}
                        for z in every}
    b = fit(o[tune], x[tune], y[tune])
    new = loss(o, x, y, b)
    out["all_together"] = {"sizes": dict(zip(IDEAS, [round(float(v), 3) for v in b])),
                           "exam": by_season({int(z): float((base[year == z] - new[year == z]).mean()) for z in exam})}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
