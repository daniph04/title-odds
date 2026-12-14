"""Download and cache full NBA seasons of player game logs.

Every player who appeared in the season is included, not just the ones who are good today.
That matters for the backtest: picking the player pool with hindsight would flatter any model.

The raw logs stay in .cache/ and are never committed. Nothing here needs an account or a cookie.
"""
import datetime as dt
import gzip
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
            req = urllib.request.Request(url, headers={"User-Agent": "title-odds/0.1", "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
            return json.loads(gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body)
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
        names = next(c["names"] for c in d["categories"] if c["name"] == "general")
        for row in d["athletes"]:
            a = row["athlete"]
            totals = next(c["values"] for c in row["categories"] if c["name"] == "general")
            out[a["id"]] = {"name": a["displayName"], "pos": (a.get("position") or {}).get("abbreviation", "F"),
                            "official": int(totals[names.index("gamesPlayed")])}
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
                try:
                    rows.append([_us_date(ev["gameDate"]), ev["team"]["abbreviation"],
                                 ev["opponent"]["abbreviation"], int(ev.get("atVs") != "@"),
                                 *_box(dict(zip(labels, e["stats"])))])
                except (KeyError, ValueError):
                    continue
    rows.sort()
    return rows


def _box(s):
    fgm, fga = s["FG"].split("-")
    ftm, fta = s["FT"].split("-")
    return [int(float(x)) for x in (s["MIN"], s["PTS"], s["REB"], s["AST"], s["STL"], s["BLK"], s["TO"],
                                    fgm, fga, ftm, fta, s["3PT"].split("-")[0])]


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
    path.write_text(json.dumps(players, separators=(",", ":")))
    if verbose:
        print(f"{year - 1}-{year % 100:02d}: {len(players)} players, "
              f"{sum(len(p['games']) for p in players.values())} player-games, "
              f"{completeness(players):.1%} of the official total, {whole_games(players):.1%} whole", flush=True)
    return players


def completeness(players):
    """Share of official player-games that have a box score here."""
    total = sum(p.get("official", 0) for p in players.values())
    return sum(min(len(p.get("games", [])), p["official"]) for p in players.values()) / total if total else 0.0


def whole_games(players):
    """Share of team-games on file whose minutes add up to a full game (five men, 48 minutes).

    ESPN has lost every Chicago and New Orleans game of some seasons. Those seasons still work, as a
    28-team NBA with a shorter schedule, except that a player traded to a lost team seems to vanish.
    Scattered holes would be worse, because every missing row looks like an injury. This checks for those,
    and cannot see lost teams: the backtest also reports the seasons with all 30 teams on their own.
    """
    minutes = {}
    for p in players.values():
        for g in p.get("games", []):
            minutes[g[0], g[1]] = minutes.get((g[0], g[1]), 0) + g[4]
    return sum(m >= 234 for m in minutes.values()) / len(minutes)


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
    path.write_text(json.dumps(players, separators=(",", ":")))
    if verbose:
        print(f"{year - 1}-{year % 100:02d}: {len(players)} players, "
              f"{sum(len(p['games']) for p in players.values())} player-games, "
              f"{completeness(players):.1%} of the official total, {whole_games(players):.1%} whole", flush=True)
    return players


def completeness(players):
    """Share of official player-games that have a box score here."""
    total = sum(p.get("official", 0) for p in players.values())
    return sum(min(len(p.get("games", [])), p["official"]) for p in players.values()) / total if total else 0.0


def without_lost_teams(players):
    """Completeness once whole lost teams are set aside. Returns (share, team-games per team).

    ESPN has lost every Chicago and New Orleans game of some seasons. Those seasons still work as a
    smaller NBA: the other teams simply have about 76 games instead of 82. Scattered holes would not
    be fine, because a missing game would look like an injury.
    """
    days, rows = {}, {}
    for p in players.values():
        for g in p.get("games", []):
            days.setdefault(g[1], set()).add(g[0])
            rows[g[1]] = rows.get(g[1], 0) + 1
    kept = {t: len(d) for t, d in days.items() if len(d) >= 20}
    per_game = sorted(rows[t] / kept[t] for t in kept)
    return per_game[0] / per_game[len(per_game) // 2], kept


if __name__ == "__main__":
    import sys
    for y in (int(a) for a in sys.argv[1:]):
        season(y)
