"""Write docs/data/now.js: this season as of this morning, so the dashboard can read real leagues.

    python -m title_odds live

Every league scores in its own way, so players are stored as projected box scores (points, rebounds and
so on per game). The browser turns them into fantasy points with the rules of whoever connects a league.
That gives the same number as projecting the fantasy points directly: the formula is linear in them.

One thing here was not in the backtest, because nobody kept the old injury reports: a player with a
return date on ESPN's injury list has no chance to play before it, and scores less in his first game back
after a long absence (research/ramp.py).

Each game also gets a nudge for the defence in front of him, home or away, and the regulars missing around
him against the ones missing lately (title_odds/context.py, tested in research/context.py).

It also grades itself: what the same model would have said on every earlier Monday of this season, against
what happened since. And it adds a made-up league in ESPN's own format, so the page can show itself off.
"""
import datetime as dt
import json
import re
from pathlib import Path

from . import context as cx
from . import data, learned
from .data import FIELDS
from .league import DEFAULT_SCORING, ELIGIBLE, Season, fantasy_weeks, records, second_nights
from .model import PARAMS, Forecast, back_chance, cleared, doubtful, play_probability, points_per_game, rested, resting
from .replay import Board, League

OUT = Path(__file__).resolve().parent.parent / "docs" / "data" / "now.js"
GAME = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/{}?view=proTeamSchedules_wl"
INJURIES = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
# ESPN's own number for every box score stat this can project.
STATS = {"PTS": 0, "BLK": 1, "STL": 2, "AST": 3, "REB": 6, "TO": 11, "FGM": 13, "FGA": 14, "FTM": 15, "FTA": 16,
         "3PM": 17, "FGMI": 23, "FTMI": 24, "DD": 37, "TD": 38, "MIN": 40}
SLOTS = {"PG": 0, "SG": 1, "SF": 2, "PF": 3, "C": 4, "G": 5, "F": 6, "UTIL": 11}
NAMES = ["Bank Shots", "Buzzer Beaters", "Corner Threes", "Fast Breakers", "Full Court Press",
         "Glass Cleaners", "Pick and Rolls", "Sixth Men", "Splash Zone", "Triple Doubles"]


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
    """ESPN's fantasy calendar: (Monday of opening week, shift, {team id: [days]}, {team id: abbreviation},
    {team id: {day: (opponent id, at home)}}). Days count from that Monday, and `shift` turns ESPN's own
    day number into ours."""
    teams = [t for t in raw["settings"]["proTeams"] if t["id"]]
    games = [(t["id"], g["scoringPeriodId"], g["date"]) for t in teams
             for day in t.get("proGamesByScoringPeriod", {}).values() for g in day]
    local = lambda ms: (dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc) - dt.timedelta(hours=7)).date()
    _, period, ms = min(games, key=lambda g: g[2])
    first = local(ms)
    shift = first.weekday() - period
    nba = {t["id"]: sorted({p + shift for i, p, _ in games if i == t["id"]}) for t in teams}
    vs = {}
    for t in teams:
        for day in t.get("proGamesByScoringPeriod", {}).values():
            for g in day:
                home = g["homeProTeamId"] == t["id"]
                vs.setdefault(t["id"], {})[g["scoringPeriodId"] + shift] = (g["awayProTeamId"] if home else g["homeProTeamId"], home)
    return first - dt.timedelta(days=first.weekday()), shift, nba, {t["id"]: t["abbrev"].upper() for t in teams}, vs


def returns(raw, monday, day):
    """{player id: first day he could be back}, for the players ESPN lists as out. A date that is today
    still counts: he is out until somebody says otherwise."""
    out = {}
    for team in raw.get("injuries", []):
        for i in team.get("injuries", []):
            found = re.search(r"/id/(\d+)", " ".join(x.get("href", "") for x in i["athlete"].get("links", [])))
            back = (i.get("details") or {}).get("returnDate")
            if found and back and i.get("status") == "Out":
                d = (dt.date.fromisoformat(back[:10]) - monday).days
                if d >= day:
                    out[found.group(1)] = d
    return out


def listed(raw):
    """({player ids on ESPN's injury list this morning}, {the ones listed day-to-day})"""
    every, doubt = set(), set()
    for team in raw.get("injuries", []):
        for i in team.get("injuries", []):
            found = re.search(r"/id/(\d+)", " ".join(x.get("href", "") for x in i["athlete"].get("links", [])))
            if found:
                every.add(found.group(1))
                if i.get("status") == "Day-To-Day":
                    doubt.add(found.group(1))
    return every, doubt


def nights_off(raw):
    """{player ids ESPN lists for rest, not for an injury}"""
    out = set()
    for team in raw.get("injuries", []):
        for i in team.get("injuries", []):
            found = re.search(r"/id/(\d+)", " ".join(x.get("href", "") for x in i["athlete"].get("links", [])))
            if found and (i.get("details") or {}).get("type") == "Rest":
                out.add(found.group(1))
    return out


def tips(raw, shift, day, ahead=2):
    """{team id: {day: when its game starts, in seconds}} for today and the next days, so the page knows
    during the evening which of today's games are still to come."""
    out = {}
    for t in raw["settings"]["proTeams"]:
        for games in t.get("proGamesByScoringPeriod", {}).values():
            for g in games:
                if t["id"] and day <= g["scoringPeriodId"] + shift <= day + ahead:
                    out.setdefault(t["id"], {})[g["scoringPeriodId"] + shift] = g["date"] // 1000
    return out


def recent(games, enough=15, last=5):
    """Average box score of his last five games, once he has played enough for a bad or good week to stand
    out from his season. The page compares the two (research/streaks.py)."""
    if len(games) < enough:
        return None
    now = [box(g) for g in games[-last:]]
    return [round(sum(b[k] for b in now) / len(now), 3) for k in range(len(STATS))]


def regular(games, prev, minutes=22):
    """Plays enough for a long absence to show in his first game back: 22 minutes a game this season, or last
    season if he has hardly played. docs/engine.js finds that game, because it has ESPN's latest return dates."""
    now, last = ([g[4] for g in rows] for rows in (games, prev))
    rows = now if len(now) >= 5 else last if len(last) >= 15 else []
    return bool(rows) and sum(rows) / len(rows) >= minutes


def chance(p, d, day, rest=None, days=()):
    """docs/engine.js's chance to play, so the points missing around a player agree with the page.
    rest: now.js's secondNights, nbaRecord and nbaEnd, if known. days: his team's games, for a player listed
    day-to-day."""
    if p.get("back") and d < p["back"]:
        return 0.0
    if p.get("back") and not resting(p):
        g, r = p["games"], p["rate"]
        return back_chance(d - p["back"], min(1, g / max(g, g / r - p["streak"])) if g and r else .85, due=p["back"] <= day)
    fine = cleared(p)
    steps = p.get("well") if fine else p.get("chance")
    if steps:
        c, team = steps[min(len(steps) - 1, (d - day) // 14)], p.get("team")
        if rest is not None and rest.get("nbaEnd") is not None:
            c = rested(c, d, (rest.get("secondNights") or {}).get(team, ()), (rest.get("nbaRecord") or {}).get(team), rest["nbaEnd"],
                       streak=0 if fine else p["streak"], rate=p["rate"])
    else:
        c = play_probability(d - day, 0 if fine else p["streak"], p["rate"])
    # Back from a night off, ESPN still calls him day-to-day for a day. Before it, the tag means he may sit.
    return doubtful(c, sum(day <= x < d for x in days)) if p.get("doubt") and not (resting(p) and p["streak"]) else c


def context(s, day, players, size, nba, abbrev, vs, c=PARAMS.get("context"), rest=None):
    """({team id: percent more or less per game, for its defence and home}, {player: [[day, percent], ...]}).
    The second is the regulars missing around him, against the ones missing in his last ten games: it
    changes only when somebody is due back, so each player gets the days it changes on."""
    if not c:
        return None, {}
    defence = cx.defences(s, day)
    matchup = {t: [round(100 * (c["opponent"] * defence.get(abbrev[vs[t][d][0]], 0.0) + c["home"] * (.5 if vs[t][d][1] else -.5)), 1)
                   for d in days] for t, days in nba.items()}
    away, team_id = cx.absent(s, day), {a: t for t, a in abbrev.items()}
    known = {q for v in away.values() for q, *_ in v}
    for pid, p in players.items():           # hurt in his last game: he played it, but ESPN has him out
        if p.get("back") and pid not in known and pid in s.players:
            past = s.players[pid].before(day)
            if len(past) >= 5 and sum(g[3] for g in past) / len(past) >= cx.REGULAR:
                away.setdefault(past[-1][1], []).append((pid, sum(g[4] for g in past) / len(past), 0, 1.0))
    gone, mates = cx.missing(s), {}
    for pid, mu in size.items():
        pl = s.players[pid]
        team = s.team_of(pl, day)
        k = cx.slope(c, mu)
        if not k or team not in team_id:
            continue
        before = cx.usual(pl, day, gone)
        out = [(players.get(q), fp, streak, rate) for q, fp, streak, rate in away.get(team, ()) if q != pid]
        steps, last = [], 0
        for d in nba[team_id[team]]:
            if d < day:
                continue
            now = sum(fp * (1 - (chance(p, d, day, rest, nba[team_id[team]]) if p else cx.chance(d - day, streak, rate))) for p, fp, streak, rate in out)
            v = round(k * (now - before), 1) + 0.0         # no -0.0
            if abs(v - last) >= .5 or (v == 0) != (last == 0):
                steps.append([d, v])
                last = v
        if steps:
            mates[pid] = steps
    return matchup, mates


def check(s, raw, older, weeks, sched, day, model):
    """This season's forecasts so far against what happened since. Each one only saw the games before it.
    The chance to play is the page's: the learned one, moved for rest."""
    second, end = {t: set(d) for t, d in second_nights(sched).items()}, max(d for v in sched.values() for d in v)
    out, said, played, games = [], 0.0, 0, 0
    for w, days in enumerate(weeks):
        cut = days[0]
        if w < 3 or cut + 7 > day:
            continue
        miss = {"model": 0.0, "average": 0.0}
        n = 0
        rows = learned.snapshot(s, cut, w, raw, older, sched, weeks[-1][-1], top=170)
        record = records(s, raw, cut)
        for pid, (mu, chance) in learned.forecast(rows, model).items():
            row = next(r for r in rows if r["pid"] == pid)
            since = [g for g in s.players[pid].games if cut <= g[0] < day]
            there = {g[0] for g in since}
            for bucket, p in zip(row["days"], chance):
                for d in bucket:
                    if d < day:
                        q = rested(p, d, second.get(row["team"], ()), record.get(row["team"]), end, streak=row["x"][5], rate=row["x"][6])
                        said, played, games = said + q, played + (d in there), games + 1
            if len(since) >= 3:
                real = sum(g[4] for g in since) / len(since)
                miss["model"] += abs(real - mu) * len(since)
                miss["average"] += abs(real - row["avg"]) * len(since)
                n += len(since)
        out.append({"day": cut, **{k: round(v / n, 2) for k, v in miss.items()}})
    return {"mondays": out, "games": games, "said": round(said / games, 3), "played": round(played / games, 3)} if out else None


def sample(s, weeks, day, year, shift, abbrev, injured):
    """A made-up league drafted on last season's numbers and played with this season's real box scores,
    written the way ESPN writes a league. None once its playoffs start."""
    s.weeks = weeks[:24]
    now = next((w for w, d in enumerate(s.weeks) if d[0] <= day <= d[-1]), None)
    if now is None or now >= len(s.weeks) - 4:
        return None
    board = Board(s)
    lg = League(board, 0)
    while lg.week < now:
        lg.play_week()
    lg._pickups(now)
    f, team_id = board.at(now), {a: t for t, a in abbrev.items()}
    order = {"PG": 1, "G": 1, "SG": 2, "SF": 3, "F": 3, "PF": 4, "C": 5}

    def entry(pid):
        p = s.players[pid]
        return {"playerId": int(pid), "playerPoolEntry": {"player": {
            "fullName": p.name, "defaultPositionId": order.get(p.pos, 3), "proTeamId": team_id[s.team_of(p, day)],
            "eligibleSlots": sorted(SLOTS[x] for x in p.slots) + [12], "injuryStatus": "OUT" if pid in injured else "ACTIVE"}}}

    def side(t, w):
        days = {d - shift: round(board.day(f, lg.rosters[t], d), 1) for d in s.weeks[w] if d < day} if w == now else {}
        return {"teamId": t + 1, "pointsByScoringPeriod": days}
    schedule = [{"matchupPeriodId": w + 1, "home": side(a, w), "away": side(b, w),
                 "winner": "UNDECIDED" if w >= now else "HOME" if lg.history[w][a] >= lg.history[w][b] else "AWAY"}
                for w, a, b in lg.schedule]
    return {"seasonId": year, "scoringPeriodId": day - shift, "status": {"currentMatchupPeriod": now + 1}, "schedule": schedule,
            "teams": [{"id": t + 1, "name": NAMES[t], "roster": {"entries": [entry(p) for p in lg.rosters[t]]}, "record": {"overall": {
                "wins": lg.wins[t], "losses": now - lg.wins[t], "ties": 0, "pointsFor": round(lg.points[t], 1)}}} for t in lg.teams],
            "settings": {"name": "Demo league", "scoringSettings": {"scoringType": "H2H_POINTS", "scoringItems": [
                             {"statId": STATS[k], "points": v} for k, v in DEFAULT_SCORING.items()]},
                         "rosterSettings": {"lineupSlotCounts": {**{str(k): 1 for k in range(7)}, "11": 3, "12": 3}},
                         "scheduleSettings": {"matchupPeriodCount": 20, "playoffTeamCount": 4, "playoffSeedingRule": "TOTAL_POINTS_SCORED", "divisions": [{}],
                                              "matchupPeriods": {**{str(p): [p] for p in range(1, 21)}, "21": [21, 22], "22": [23, 24]}}}}


def build(year=None, date=None):
    date = date or today()
    year = year or date.year + (date.month >= 8)
    espn = data._get(GAME.format(year))
    monday, shift, nba, abbrev, vs = calendar(espn)
    day = (date - monday).days
    raw, prev, older = data.season(year, fresh=True), data.season(year - 1), data.season(year - 2)
    s = Season(year, raw=raw, prev=prev)
    if s.monday != monday:
        raise SystemExit(f"The two calendars do not agree: {s.monday} and {monday}")
    f, players, weeks = Forecast(s, day), {}, fantasy_weeks(nba)
    sched, model = {abbrev[t]: d for t, d in nba.items()}, json.loads(learned.PATH.read_text())
    week = next((w for w, d in enumerate(weeks) if d[0] <= day <= d[-1]), len(weeks) - 1)
    snap = learned.snapshot(s, day, week, raw, older, sched, weeks[-1][-1])
    better, well = learned.forecast(snap, model), learned.forecast(learned.unmissed(snap), model)
    for pid in sorted(set(raw) | set(prev), key=int):
        rows = [g for g in raw.get(pid, {}).get("games", []) if g[4] > 0 and s.day(g[0]) < day]
        old = [g for g in prev.get(pid, {}).get("games", []) if g[4] > 0]
        if not rows and len(old) < 10:
            continue
        projected, average = project(rows, old)
        # Nobody who has not played yet this season has a streak we can count, so he starts as a long absence.
        _, streak, rate, _ = f.info(pid) if rows else (0, 99, 0.0, "")
        source = raw.get(pid) or prev[pid]
        team = rows[-1][1] if rows else None
        pos = source.get("pos", "F")
        players[pid] = {"name": source["name"], "pos": pos, "team": team,
                        "slots": sorted(SLOTS[x] for x in ELIGIBLE.get(pos, {"F", "UTIL"})),
                        "mean": projected, "average": average,
                        "games": len(rows), "streak": streak, "rate": round(rate, 4)}
        if regular(rows, old):
            players[pid]["regular"] = True
        if (last5 := recent(rows)) is not None:
            players[pid]["recent"] = last5
        if pid in better:
            # Learned in ESPN's default points, so it goes into the box score as "this much more of everything".
            mu, chance = better[pid]
            k = min(1.3, max(.75, mu / f.mean(pid)))
            players[pid].update(mean=[round(k * x, 3) for x in projected], chance=[round(c, 3) for c in chance])
        if pid in well:
            # The same chance if he had not missed his last game or two, for when it turns out he only rested.
            players[pid]["well"] = [round(c, 3) for c in well[pid][1]]
    hurt = data._get(INJURIES)
    for pid, d in returns(hurt, monday, day).items():
        if pid in players:
            players[pid]["back"] = d
    (every, doubt), off = listed(hurt), nights_off(hurt)
    for pid, p in players.items():
        p["listed"] = pid in every
        if pid in doubt:
            p["doubt"] = True
        if pid in off:
            p["resting"] = True
    size = {pid: better[pid][0] if pid in better else f.mean(pid) for pid, p in players.items() if p["games"] >= 3}
    # For the rest the page takes off the chance to play: back-to-backs, the end of the regular season, records.
    rest = {"secondNights": second_nights(sched), "nbaEnd": max(d for v in nba.values() for d in v),
            "nbaRecord": records(s, raw, day)}
    matchup, mates = context(s, day, players, size, nba, abbrev, vs, rest=rest)
    for pid, steps in mates.items():
        players[pid]["mates"] = steps
    return {"year": year, "season": f"{year - 1}-{year % 100:02d}", "date": date.isoformat(), "day": day, **rest, "tips": tips(espn, shift, day),
            "monday": monday.isoformat(), "shift": shift, "stats": list(STATS.values()), "params": PARAMS,
            "weeks": weeks, "nba": nba, "matchup": matchup, "abbrev": abbrev, "players": players, "within": model.get("within"),
            "learned_from": {"seasons": len(model["trained_on"]), "first": model["trained_on"][0], "rows": model["rows"]},
            "games": sum(len(p["games"]) for p in raw.values()), "check": check(s, raw, older, weeks, sched, day, model),
            "demo": sample(s, weeks, day, year, shift, abbrev, {p for p, x in players.items() if "back" in x})}


def main():
    now = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("window.NOW = " + json.dumps(now, separators=(",", ":")) + ";\n")
    print(f"{now['date']}: {len(now['players'])} players, {OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
