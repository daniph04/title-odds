"""The learned chance to play, moved for rest: how each size was found.

    python -m research.rest          # the check, into results/rest.json
    python -m research.rest write    # and the sizes into title_odds/params.json

One row per (Monday, one of the 150 best players that Monday, game still to come): the learned chance for that
game, trained only on earlier seasons, and whether he played. Five seasons, 2021-22 to 2025-26. A logistic
regression on top of the learned chance, with five terms:

  every game      the learned chance runs a little high
  second night    the second game in two days
  late, losing    the last ten weeks of the NBA season, on a team that is losing
  late, other     the same weeks on every other team
  missed          a regular who missed his team's last game or two

The page used to cut the chance only in the last five weeks, and only if the team had won under 40% of its
games: a cliff. A team at 39% and one at 41% are the same team, and teams start resting players long before
the last five weeks. Here the effect grows from 70 days before the end to its full size at 7, and slides with
the record, pulled toward .500 so that a 3-7 start is not read as a lost season. The shape (70 days, 46%, how
fast it slides) was picked on these same five seasons, so the leave-one-season-out numbers below flatter it a
little. The sizes are refitted without the season they are graded on.

Rule, written before looking: a term stays if the log loss falls in at least four of the five seasons left out.
"""
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from title_odds import data, learned  # noqa: E402
from title_odds.league import Season, records, second_nights  # noqa: E402

SEASONS = (2022, 2023, 2024, 2025, 2026)
TOP = 150
SHAPE = {"late_days": 70, "late_full": 7, "losing": 0.46, "losing_width": 0.03, "record_prior": 6, "missed_from": 0.7, "missed_to": 0.85}
BEFORE = {"every_game": -0.09, "second_night": -0.343, "late_losing": -0.691, "late_days": 35, "late_games": 10, "late_below": 0.4}
OUT = ROOT / "results" / "rest.json"
COLS = ("year", "chance", "played", "second", "to_end", "won", "games", "streak", "rate")


def rows(year):
    """This season has no walk-forward file: the shipped model, which never saw it, stands in."""
    raw = data.season(year)
    s = Season(year, raw=raw)
    last, stop = max(d for days in s.sched.values() for d in days), s.weeks[-1][-1]
    path = data.CACHE / f"learned_{year}.json"
    if path.exists():
        table = json.loads(path.read_text())
    else:
        model, older, table = json.loads(learned.PATH.read_text()), data.season(year - 2), {}
        for w in range(3, len(s.weeks)):
            snap = learned.snapshot(s, s.weeks[w][0], w, raw, older) if s.weeks[w][0] <= last else None
            if snap:
                table[str(w)] = learned.forecast(snap, model)
    nights, out = {t: set(d) for t, d in second_nights(s.sched).items()}, []
    for week in range(3, min(21, len(s.weeks))):
        if str(week) not in table:
            continue
        cut = s.weeks[week][0]
        record = records(s, raw, cut)
        for pid, (_, chance) in sorted(table[str(week)].items(), key=lambda kv: -kv[1][0])[:TOP]:
            pl = s.players.get(pid)
            past = pl.before(cut) if pl else None
            if not past:
                continue
            team = s.team_of(pl, cut)
            done, played = [d for d in s.sched[team] if d < cut], {g[0] for g in pl.games}
            streak, rate = sum(d > past[-1][0] for d in done), min(1.0, len(past) / len(done))
            won, games = record.get(team, (0, 0))
            for d in s.sched[team]:
                p = chance[min((d - cut) // 14, len(chance) - 1)] if cut <= d <= stop else None
                if p:
                    out.append((year, min(max(p, .02), .98), d in played, d in nights[team], last - d, won, games, streak, rate))
    return out


def terms(a):
    """The five columns, and the old cliff."""
    late = np.clip((SHAPE["late_days"] - a["to_end"]) / (SHAPE["late_days"] - SHAPE["late_full"]), 0, 1)
    share = (a["won"] + SHAPE["record_prior"] / 2) / (a["games"] + SHAPE["record_prior"])
    losing = 1 / (1 + np.exp((share - SHAPE["losing"]) / SHAPE["losing_width"]))
    missed = ((a["streak"] == 1) | (a["streak"] == 2)) * np.clip((a["rate"] - SHAPE["missed_from"]) / (SHAPE["missed_to"] - SHAPE["missed_from"]), 0, 1)
    one, second = np.ones(len(late)), a["second"].astype(float)
    cliff = ((a["to_end"] < BEFORE["late_days"]) & (a["games"] >= BEFORE["late_games"])
             & (a["won"] / np.maximum(a["games"], 1) < BEFORE["late_below"])).astype(float)
    return {"none": np.c_[one, second], "cliff": np.c_[one, second, cliff], "gradual": np.c_[one, second, late * losing, late * (1 - losing)],
            "all": np.c_[one, second, late * losing, late * (1 - losing), missed]}, missed > 0


def fit(o, x, y, ridge=1.0):
    b = np.zeros(x.shape[1])
    for _ in range(30):
        p = 1 / (1 + np.exp(-(o + x @ b)))
        step = np.linalg.solve((x * (p * (1 - p))[:, None]).T @ x + ridge * np.eye(len(b)), x.T @ (y - p) - ridge * b)
        b += step
        if abs(step).max() < 1e-8:
            break
    return b


def loss(o, x, y, b):
    p = 1 / (1 + np.exp(-(o + x @ b)))
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())


def gain(v):
    v = np.array(v)
    return {"mean": round(float(v.mean()), 5), "t": round(float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))), 2),
            "seasons_better": int((v > 0).sum()), "by_season": [round(float(x), 5) for x in v]}


def main(write=False):
    now = max(SEASONS) + 1
    years = [*SEASONS] + ([now] if (data.CACHE / f"season_{now}.json").exists() else [])
    with Pool(min(6, len(years))) as pool:
        parts = pool.map(rows, years)
    a = {c: np.array([r[i] for p in parts for r in p]) for i, c in enumerate(COLS)}
    o, y, x = np.log(a["chance"] / (1 - a["chance"])), a["played"].astype(float), None
    x, missed = terms(a)
    old = x["cliff"] @ np.array([BEFORE["every_game"], BEFORE["second_night"], BEFORE["late_losing"]])
    left = {k: [] for k in ("gradual_v_cliff", "gradual_v_none", "missed", "all_v_shipped")}
    for season in SEASONS:
        train, test = np.isin(a["year"], SEASONS) & (a["year"] != season), a["year"] == season
        l = {k: loss(o[test], v[test], y[test], fit(o[train], v[train], y[train])) for k, v in x.items()}
        left["gradual_v_cliff"].append(l["cliff"] - l["gradual"])
        left["gradual_v_none"].append(l["none"] - l["gradual"])
        left["missed"].append(l["gradual"] - l["all"])
        left["all_v_shipped"].append(loss(o[test] + old[test], x["all"][test, :0], y[test], np.zeros(0)) - l["all"])
    five = np.isin(a["year"], SEASONS)
    b = fit(o[five], x["all"][five], y[five])
    sizes = dict(zip(("every_game", "second_night", "late_losing", "late_other", "missed"), (round(float(v), 3) for v in b)))
    new = x["all"] @ b
    said = lambda shift, m: round(float((1 / (1 + np.exp(-(o[m] + shift[m])))).mean()), 3)
    group = lambda m: {"games": int(m.sum()), "said_before": said(old, m), "says_now": said(new, m), "played": round(float(y[m].mean()), 3)}
    late, losing = x["gradual"][:, 2] + x["gradual"][:, 3] > .4, x["gradual"][:, 2] > .7 * (x["gradual"][:, 2] + x["gradual"][:, 3])
    out = {"seasons": [f"{s - 1}-{s % 100:02d}" for s in SEASONS], "games": int(five.sum()), "sizes": sizes, "shape": SHAPE,
           "left_one_season_out": {k: gain(v) for k, v in left.items()},
           "ships": {"gradual": sum(v > 0 for v in left["gradual_v_cliff"]) >= 4, "missed": sum(v > 0 for v in left["missed"]) >= 4},
           "check": {"late_and_losing": group(five & late & losing), "late_other_teams": group(five & late & ~losing),
                     "missed_one_or_two": group(five & missed), "all": group(five)}}
    if now in years:
        m = a["year"] == now
        out["this_season"] = {"all": group(m), "missed_one_or_two": group(m & missed), "note": "no late games yet to check"}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    if write and all(out["ships"].values()):
        path = ROOT / "title_odds" / "params.json"
        params = json.loads(path.read_text())
        params["rest"] = {"fitted_on": out["seasons"], **sizes, **SHAPE}
        path.write_text(json.dumps(params, indent=2) + "\n")


if __name__ == "__main__":
    main("write" in sys.argv[1:])
