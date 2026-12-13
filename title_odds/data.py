"""Download and cache full NBA seasons of player game logs.

Every player who appeared in the season is included, not just the ones who are good today.
That matters for the backtest: picking the player pool with hindsight would flatter any model.

The raw logs stay in .cache/ and are never committed. Nothing here needs an account or a cookie.
"""
import datetime as dt
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / ".cache"
BASE = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/"
# One row per game: date, team, opponent, home, then the box score.
FIELDS = ["date", "team", "opp", "home", "MIN", "PTS", "REB", "AST", "STL", "BLK", "TO",
          "FGM", "FGA", "FTM", "FTA", "3PM"]


def _get(url, tries=4):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "title-odds/0.1"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode())
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(1.5 * (k + 1))


def _players(season):
    out, page, pages = {}, 1, 1
    while page <= pages:
        d = _get(BASE + f"statistics/byathlete?region=us&lang=en&isqualified=false&limit=50"
                        f"&page={page}&season={season}&seasontype=2")
        pages = d["pagination"]["pages"]
        for a in d["athletes"]:
            a = a["athlete"]
            out[a["id"]] = {"name": a["displayName"], "pos": (a.get("position") or {}).get("abbreviation", "F")}
        page += 1
    return out


def _us_date(stamp):
    """Tip-off times are in UTC. Seven hours back gives the calendar day the game belongs to."""
    t = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return (t - dt.timedelta(hours=7)).date().isoformat()


def parse_log(raw):
    """Regular-season games only: no preseason, play-in, playoffs or All-Star."""
    labels, events, rows = raw.get("labels", []), raw.get("events", {}), []
    for st in raw.get("seasonTypes", []):
        if not (st.get("displayName") or "").endswith(" Regular Season") or "Play In" in st["displayName"]:
            continue
        for cat in st.get("categories", []):
            for e in cat.get("events", []):
                ev = events.get(e["eventId"])
                if not ev or not ev.get("gameDate") or (ev.get("team") or {}).get("isAllStar"):
                    continue
                s = dict(zip(labels, e["stats"]))
                try:
                    fgm, fga = s["FG"].split("-")
                    ftm, fta = s["FT"].split("-")
                    tpm = s["3PT"].split("-")[0]
                    row = [_us_date(ev["gameDate"]), ev["team"]["abbreviation"],
                           ev["opponent"]["abbreviation"], int(ev.get("atVs") != "@")]
                    row += [int(float(x)) for x in (s["MIN"], s["PTS"], s["REB"], s["AST"], s["STL"],
                                                     s["BLK"], s["TO"], fgm, fga, ftm, fta, tpm)]
                except (KeyError, ValueError):
                    continue
                rows.append(row)
    rows.sort()
    return rows


def season(year, workers=12, verbose=True):
    """Season by its final year (2026 is 2025-26): {player_id: {name, pos, games: [rows]}}."""
    path = CACHE / f"season_{year}.json"
    if path.exists():
        return json.loads(path.read_text())
    CACHE.mkdir(exist_ok=True)
    players = _players(year)

    def one(pid):
        return pid, parse_log(_get(BASE + f"athletes/{pid}/gamelog?season={year}"))

    with ThreadPoolExecutor(workers) as ex:
        for pid, games in ex.map(one, list(players)):
            players[pid]["games"] = games
    players = {k: v for k, v in players.items() if v.get("games")}
    path.write_text(json.dumps(players, separators=(",", ":")))
    if verbose:
        print(f"{year - 1}-{year % 100:02d}: {len(players)} players, "
              f"{sum(len(p['games']) for p in players.values())} player-games")
    return players


if __name__ == "__main__":
    import sys
    for y in (int(a) for a in sys.argv[1:]):
        season(y)
