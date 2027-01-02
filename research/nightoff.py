"""A player who only rested: what does the page say about the weeks after?

    python -m research.nightoff          # the check, into results/nightoff.json

A regular who missed his team's last game or two and is not hurt (title_odds/model.py, cleared) is read as a
healthy player. Until January 2027 that meant the plain formula for the whole season, while everybody else
healthy got the learned chance moved for rest. The formula fades further with time, so one night off in January
took points off the playoffs in March. The alternative: the learned chance he would have if he had not missed
those games (streak 0 in his row), moved for rest like anybody healthy.

Nobody kept injury lists before December 2026, so the old seasons cannot say who rested and who was hurt. Two
groups of regulars (22 minutes a game, 5 games) can still tell the two readings apart, every Monday:

  healthy       missed nothing: both readings are about them, and the better one is the better healthy player
  missed        missed the last game or two, hurt and rested together. The ones who only rested play at least as
                much as the group, so a reading below what the whole group did is too low for them

The learned chance is the walk-forward one, trained on earlier seasons only. For the second group there is no
walk-forward forecast without the missed games, so the shipped model says how much they move it, and that
difference goes on top. This season has no walk-forward file either: the shipped model never saw it.

Rule, written before looking: the learned reading ships if its log loss is lower for the healthy in at least
four of the five seasons, and lower for those who missed a game, from the third week on, in at least four of
five too. This season must not say the opposite. The first two weeks are left out for the second group because
there the hurt ones decide the number.
"""
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from title_odds import data, learned  # noqa: E402
from title_odds.league import Season, records, second_nights  # noqa: E402
from title_odds.model import play_probability, rested  # noqa: E402

SEASONS = (2022, 2023, 2024, 2025, 2026)
MINUTES, GAMES = 22, 5
WINDOWS = {"first two weeks": (0, 14), "weeks 3 and 4": (14, 28), "weeks 5 to 8": (28, 56), "later": (56, 999)}
OUT = ROOT / "results" / "nightoff.json"


def rows(year):
    """(group, days ahead, what the formula says, what the learned chance says, did he play)"""
    raw, older, model = data.season(year), data.season(year - 2), json.loads(learned.PATH.read_text())
    s = Season(year, raw=raw)
    path = data.CACHE / f"learned_{year}.json"
    table = json.loads(path.read_text()) if path.exists() else None
    nights, end, out = {t: set(d) for t, d in second_nights(s.sched).items()}, max(d for v in s.sched.values() for d in v), []
    season_end = max(end, 174) if table is None else end           # a season still going ends later than its last box score
    for week in range(3, min(21, len(s.weeks))):
        cut = s.weeks[week][0]
        if cut > end or table is not None and str(week) not in table:
            continue
        snap = [r for r in learned.snapshot(s, cut, week, raw, older) if r["x"][7] >= MINUTES and r["x"][4] >= GAMES and r["x"][5] <= 2]
        now, record = learned.forecast(snap, model), records(s, raw, cut)
        fit = {**now, **learned.forecast(learned.unmissed(snap), model)}
        for r in snap:
            pid, streak, rate = r["pid"], r["x"][5], r["x"][6]
            if table is not None and pid not in table[str(week)]:
                continue
            played, team = {g[0] for g in s.players[pid].games}, r["team"]
            for k, days in enumerate(r["days"]):
                if not days or not now[pid][1][k]:
                    continue
                base = table[str(week)][pid][1][k] if table else now[pid][1][k]
                c = min(.98, max(.02, base + fit[pid][1][k] - now[pid][1][k]))
                for d in days:
                    out.append(("missed" if streak else "healthy", d - cut, play_probability(d - cut, 0, rate),
                                rested(c, d, nights.get(team, ()), record.get(team), season_end), int(d in played)))
    return out


def loss(rows, k):
    return -sum(math.log(r[k] if r[4] else 1 - r[k]) for r in rows) / len(rows)


def group(rows):
    share = lambda k: round(sum(r[k] for r in rows) / len(rows), 3)
    return {"games": len(rows), "formula": share(2), "learned": share(3), "played": share(4),
            "log_loss_formula": round(loss(rows, 2), 4), "log_loss_learned": round(loss(rows, 3), 4)} if rows else {"games": 0}


def main():
    now = max(SEASONS) + 1
    years = [*SEASONS] + ([now] if (data.CACHE / f"season_{now}.json").exists() else [])
    with Pool(min(6, len(years))) as pool:
        parts = dict(zip(years, pool.map(rows, years)))
    pick = lambda y, name, least=0: [r for r in parts[y] if r[0] == name and r[1] >= least]
    gains = {name: [round(loss(v, 2) - loss(v, 3), 4) for v in (pick(y, name, least) for y in years)] for name, least in (("healthy", 0), ("missed", 14))}
    five = [r for y in SEASONS for r in parts[y]]
    out = {"seasons": [f"{y - 1}-{y % 100:02d}" for y in SEASONS],
           "log_loss_gain": {k: {"by_season": v[:5], "seasons_better": sum(x > 0 for x in v[:5]), "this_season": v[5] if len(v) > 5 else None} for k, v in gains.items()},
           "five_seasons": {n: {w: group([r for r in five if r[0] == n and a <= r[1] < b]) for w, (a, b) in WINDOWS.items()} for n in ("healthy", "missed")}}
    if now in parts:
        out["this_season"] = {n: {w: group([r for r in parts[now] if r[0] == n and a <= r[1] < b]) for w, (a, b) in WINDOWS.items()} for n in ("healthy", "missed")}
    out["ships"] = all(sum(x > 0 for x in v[:5]) >= 4 and (len(v) < 6 or v[5] >= 0) for v in gains.values())
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
