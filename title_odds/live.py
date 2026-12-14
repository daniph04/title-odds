"""Write docs/data/now.js: this season as of this morning, so the dashboard can read real leagues.

    python -m title_odds live

Every league scores in its own way, so players are stored as projected box scores (points, rebounds and
so on per game). The browser turns them into fantasy points with the rules of whoever connects a league.
That gives the same number as projecting the fantasy points directly: the formula is linear in them.

One thing here was not in the backtest, because nobody kept the old injury reports: a player with a
return date on ESPN's injury list has no chance to play before it.
"""
import datetime as dt
import json
import re
from pathlib import Path

from . import data
from .data import FIELDS
from .league import Season, fantasy_weeks
from .model import PARAMS, Forecast, points_per_game

OUT = Path(__file__).resolve().parent.parent / "docs" / "data" / "now.js"
GAME = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/{}?view=proTeamSchedules_wl"
INJURIES = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
# ESPN's own number for every box score stat this can project.
STATS = {"PTS": 0, "BLK": 1, "STL": 2, "AST": 3, "REB": 6, "TO": 11, "FGM": 13, "FGA": 14, "FTM": 15, "FTA": 16,
         "3PM": 17, "FGMI": 23, "FTMI": 24, "DD": 37, "TD": 38, "MIN": 40}


def today():
    """The NBA day, which ends in the small hours."""
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=9)).date()


def box(row):
    """Every stat in STATS for one game row."""
    b = dict(zip(FIELDS[4:], row[4:]))
    tens = sum(b[k] >= 10 for k in ("PTS", "REB", "AST", "STL", "BLK"))
    b.update(FGMI=b["FGA"] - b["FGM"], FTMI=b["FTA"] - b["FTM"], DD=int(tens >= 2), TD=int(tens >= 3))
    return [b[k] for k in STATS]


def project(games, prev):
    """(projected box score per game, season average box score), both from game rows, oldest first."""
    now, old = [box(g) for g in games], [box(g) for g in prev]
    projected = []
    for k in range(len(STATS)):
        past = [(0, "", "", g[4], b[k]) for g, b in zip(games, now)]
        last = (len(old), 0, sum(b[k] for b in old) / len(old)) if old else None
        projected.append(round(points_per_game(past, last), 3))
    average = [round(sum(b[k] for b in now) / len(now), 3) for k in range(len(STATS))] if now else None
    return projected, average


def calendar(raw):
    """ESPN's fantasy calendar: (Monday of opening week, {team id: [days]}, {team id: abbreviation}).
    Days count from that Monday, and `shift` turns ESPN's own day number into ours."""
    teams = [t for t in raw["settings"]["proTeams"] if t["id"]]
    games = [(t["id"], g["scoringPeriodId"], g["date"]) for t in teams
             for day in t.get("proGamesByScoringPeriod", {}).values() for g in day]
    local = lambda ms: (dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc) - dt.timedelta(hours=7)).date()
    _, period, ms = min(games, key=lambda g: g[2])
    first = local(ms)
    shift = first.weekday() - period
    nba = {t["id"]: sorted({p + shift for i, p, _ in games if i == t["id"]}) for t in teams}
    return first - dt.timedelta(days=first.weekday()), shift, nba, {t["id"]: t["abbrev"].upper() for t in teams}


def returns(raw, monday, day):
    """{player id: first day he could be back}, only for dates still ahead."""
    out = {}
    for team in raw.get("injuries", []):
        for i in team.get("injuries", []):
            found = re.search(r"/id/(\d+)", " ".join(x.get("href", "") for x in i["athlete"].get("links", [])))
            back = (i.get("details") or {}).get("returnDate")
            if found and back and i.get("status") == "Out":
                d = (dt.date.fromisoformat(back[:10]) - monday).days
                if d > day:
                    out[found.group(1)] = d
    return out


def build(year=None, date=None):
    date = date or today()
    year = year or date.year + (date.month >= 8)
    monday, shift, nba, abbrev = calendar(data._get(GAME.format(year)))
    day = (date - monday).days
    raw, prev = data.season(year, fresh=True), data.season(year - 1)
    s = Season(year, raw=raw, prev=prev)
    if s.monday != monday:
        raise SystemExit(f"The two calendars do not agree: {s.monday} and {monday}")
    f, players = Forecast(s, day), {}
    for pid in sorted(set(raw) | set(prev), key=int):
        rows = [g for g in raw.get(pid, {}).get("games", []) if g[4] > 0 and s.day(g[0]) < day]
        old = [g for g in prev.get(pid, {}).get("games", []) if g[4] > 0]
        if not rows and len(old) < 10:
            continue
        projected, average = project(rows, old)
        # Nobody who has not played yet this season has a streak we can count, so he starts as a long absence.
        _, streak, rate, _ = f.info(pid) if rows else (0, 99, 0.0, "")
        players[pid] = {"name": (raw.get(pid) or prev[pid])["name"], "mean": projected, "average": average,
                        "games": len(rows), "streak": streak, "rate": round(rate, 4)}
    for pid, d in returns(data._get(INJURIES), monday, day).items():
        if pid in players:
            players[pid]["back"] = d
    return {"year": year, "season": f"{year - 1}-{year % 100:02d}", "date": date.isoformat(), "day": day,
            "monday": monday.isoformat(), "shift": shift, "stats": list(STATS.values()), "params": PARAMS,
            "weeks": fantasy_weeks(nba), "nba": nba, "abbrev": abbrev, "players": players}


def main():
    now = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("window.NOW = " + json.dumps(now, separators=(",", ":")) + ";\n")
    print(f"{now['date']}: {len(now['players'])} players, {OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
