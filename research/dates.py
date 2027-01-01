"""Do ESPN's return dates hold? A first look, with the injury lists saved since 20 December 2026.

    python -m research.dates          # the check, into results/dates.json
    python -m research.dates write    # and the sizes into title_odds/params.json
    python -m research.dates rest     # only the players listed for rest, into the same file

history/injuries/ keeps ESPN's list twice a day. Every time a rotation player (18 minutes a game, 5 games)
is listed Out with a return date still ahead, that is one case: did he play his team's first game on or
after that date, and the two after it? The page gave those games the chance of a player who is back
(params.json "returned" times a healthy player's chance). Rule written down before looking: if he plays the
first game less than two thirds as often as the page says, the page gets a discount that fades with the days
since the date, sized on these cases, and marked as provisional until a full season of lists is in.

One case per player and date, so a player whose date moves three times counts three times; the range below
resamples players, not cases.

The same lists answer three smaller questions, with the lists taken before that day's games (12:00 to 21:00
UTC) so that a game already under way cannot leak in:

  day-to-day    How often does a player listed day-to-day play his team's next three games? The page caps his
                chance for the next two at what these players did.
  due today     Listed Out, and the date is that same day: does he play? Far more often than when the date
                is still ahead, so the discount for these is its own number.
  not listed    A regular (22 minutes a game) who missed his team's last game or two and is not on the list
                at all: rested, not hurt. The page reads him as a healthy player. Below 22 minutes the missed
                game is more often the coach's choice, and those keep the usual doubt.

Players ESPN lists for rest are counted apart, and left out of the injuries above:

  rest          Listed Out for rest, with a date: does he play his team's first game on or after it? And
                listed day-to-day for rest, the day after sitting one out: does he play the next? One case per
                player and game.

All of it is a few days of lists. It ships because the misses are large, and it is marked provisional.
"""
import datetime as dt
import glob
import json
import math
import random
import sys
from pathlib import Path

from title_odds import data
from title_odds.model import PARAMS, play_probability

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "dates.json"
MINUTES, GAMES, AFTER = 18, 5, 3
REGULAR = 22             # minutes a game: the page's own line for a regular (live.regular)


def cases(raw, lists):
    last = max(g[0] for p in raw.values() for g in p["games"])
    team_days = {}
    for p in raw.values():
        for g in p["games"]:
            team_days.setdefault(g[1], set()).add(g[0])
    out, dtd, seen = [], {}, set()
    for path in lists:
        d = json.loads(Path(path).read_text())
        taken = d["taken"][:10]
        for x in d["players"]:
            p = raw.get(x["id"] or "")
            if not p:
                continue
            games = [g for g in p["games"] if g[4] > 0]
            if len(games) < GAMES or sum(g[4] for g in games) / len(games) < MINUTES:
                continue
            team, played = games[-1][1], {g[0] for g in games}
            if x.get("type") == "Rest":
                continue
            if x["status"] == "Day-To-Day":
                nxt = sorted(day for day in team_days[team] if taken <= day <= last)
                if nxt:
                    dtd[x["id"], nxt[0]] = int(nxt[0] in played)
            back = (x["back"] or "")[:10]
            if x["status"] != "Out" or not back or back <= taken or (x["id"], back) in seen:
                continue
            days = sorted(day for day in team_days[team] if back <= day <= last)[:AFTER]
            if not days:
                continue
            seen.add((x["id"], back))
            before = [g for g in games if g[0] < taken]
            done = [day for day in team_days[team] if day < taken]
            streak = sum(day > before[-1][0] for day in done) if before else len(done)
            rate = len(before) / max(1, len(done) - streak)
            first = dt.date.fromisoformat(back)
            said = [PARAMS["returned"] * play_probability((dt.date.fromisoformat(day) - first).days, 0, min(1, rate)) for day in days]
            out.append({"pid": x["id"], "listed": taken, "back": back, "ahead": (first - dt.date.fromisoformat(taken)).days,
                        "days": [(dt.date.fromisoformat(day) - first).days for day in days], "said": said, "played": [int(day in played) for day in days]})
    return out, dtd


def listed(raw, lists):
    """The three smaller questions. {group: [(player, played?, ...)]}"""
    last = max(g[0] for p in raw.values() for g in p["games"])
    team_days = {}
    for p in raw.values():
        for g in p["games"]:
            team_days.setdefault(g[1], set()).add(g[0])
    out = {"day_to_day": [], "due_today": [], "not_listed": []}
    for path in lists:
        d = json.loads(Path(path).read_text())
        taken = d["taken"][:10]
        if not 12 <= int(d["taken"][11:13]) < 21:
            continue
        status = {x["id"]: x for x in d["players"] if x["id"]}
        for pid, p in raw.items():
            games = [g for g in p["games"] if g[4] > 0 and g[0] < taken]
            if len(games) < GAMES or sum(g[4] for g in games) / len(games) < MINUTES:
                continue
            team, played = games[-1][1], {g[0] for g in p["games"] if g[4] > 0}
            ahead = sorted(day for day in team_days[team] if taken <= day <= last)[:AFTER]
            if not ahead:
                continue
            done = sorted(day for day in team_days[team] if day < taken)
            streak = sum(day > games[-1][0] for day in done)
            rate = len(games) / max(1, len(done) - streak)
            x = status.get(pid)
            if x and x.get("type") == "Rest":
                continue
            if x is None:
                if streak in (1, 2) and sum(g[4] for g in games) / len(games) >= REGULAR:
                    out["not_listed"].append((pid, int(ahead[0] in played), play_probability(0, 0, min(1, len(games) / len(done)))))
            elif x["status"] == "Day-To-Day":
                out["day_to_day"].append((pid, [int(day in played) for day in ahead]))
            elif x["status"] == "Out" and (x["back"] or "")[:10] == taken == ahead[0]:
                said = PARAMS["returned"] * play_probability(0, 0, max(PARAMS.get("returned_from", 0), min(1, rate)))
                out["due_today"].append((pid, int(ahead[0] in played), said))
    return out


def rest(raw, lists):
    """Players listed for rest. {(player, game): (out or day-to-day, played?, chance as a healthy player,
    chance as an injured one)}. No line for minutes: ESPN says it is rest, so nobody has to guess."""
    last = max(g[0] for p in raw.values() for g in p["games"])
    team_days = {}
    for p in raw.values():
        for g in p["games"]:
            team_days.setdefault(g[1], set()).add(g[0])
    slip, out = PARAMS["return_slip"]["slip"], {"out": {}, "day_to_day": {}}
    for path in lists:
        d = json.loads(Path(path).read_text())
        taken = d["taken"][:10]
        for x in d["players"]:
            p = raw.get(x["id"] or "")
            games = [g for g in p["games"] if g[4] > 0 and g[0] < taken] if p else []
            if x.get("type") != "Rest" or len(games) < GAMES:
                continue
            team, played = games[-1][1], {g[0] for g in p["games"] if g[4] > 0}
            done = [day for day in team_days[team] if day < taken]
            streak = sum(day > games[-1][0] for day in done)
            group, back = "out" if x["status"] == "Out" else "day_to_day", (x["back"] or "")[:10]
            if streak > 2 or (back <= taken if group == "out" else not streak):
                continue
            nxt = sorted(day for day in team_days[team] if (back if group == "out" else taken) <= day <= last)
            if nxt:
                fine = play_probability(0, 0, min(1, len(games) / max(1, len(done) - streak)))
                hurt = PARAMS["returned"] * fine * (1 - slip) if group == "out" else min(fine, PARAMS["day_to_day"][0])
                out[group][x["id"], nxt[0]] = (int(nxt[0] in played), fine, hurt)
    return out


def rest_only():
    """Adds "rest" to results/dates.json and leaves what the page's sizes came from as it was."""
    raw = data.season(max(int(p.stem.split("_")[1]) for p in data.CACHE.glob("season_*.json")))
    lists = sorted(glob.glob(str(ROOT / "history" / "injuries" / "*.json")))
    mean = lambda v: round(sum(v) / len(v), 3) if v else None
    out = json.loads(OUT.read_text())
    out["rest"] = {"lists": len(lists), "from": Path(lists[0]).stem[:10], "to": Path(lists[-1]).stem[:10],
                   **{k: {"cases": len(v), "played": sum(y for y, *_ in v.values()), "said_as_healthy": mean([f for _, f, _ in v.values()]),
                          "said_as_injured": mean([h for *_, h in v.values()])} for k, v in rest(raw, lists).items()}}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["rest"], indent=1))


def fit(rows):
    """Chance = what the page said x (1 - slip x exp(-days since the date / tau)), by least squares on a grid."""
    best = None
    for slip in [k / 100 for k in range(0, 91, 2)]:
        for tau in (5, 8, 12, 17, 25, 40, 80):
            e = sum((s * (1 - slip * math.exp(-d / tau)) - y) ** 2 for r in rows for d, s, y in zip(r["days"], r["said"], r["played"]))
            if best is None or e < best[0] - 1e-9:
                best = (e, slip, tau)
    return best[1], best[2]


def main(write=False):
    year = max(int(p.stem.split("_")[1]) for p in data.CACHE.glob("season_*.json"))
    raw = data.season(year)
    lists = sorted(glob.glob(str(ROOT / "history" / "injuries" / "*.json")))
    rows, _ = cases(raw, lists)
    players = sorted({r["pid"] for r in rows})
    first = lambda rs: (sum(r["played"][0] for r in rs) / len(rs), sum(r["said"][0] for r in rs) / len(rs))
    rng, draws = random.Random(1), []
    for _ in range(2000):
        pick = [rng.choice(players) for _ in players]
        rs = [r for p in pick for r in rows if r["pid"] == p]
        draws.append(first(rs)[0])
    draws.sort()
    played, said = first(rows)
    slip, tau = fit(rows)
    later = [(y, s) for r in rows for y, s in zip(r["played"][1:], r["said"][1:])]
    more = listed(raw, lists)
    share = lambda v: round(sum(v) / len(v), 3) if v else None
    doubt = [{"cases": sum(len(g) > k for _, g in more["day_to_day"]), "played": share([g[k] for _, g in more["day_to_day"] if len(g) > k])} for k in range(AFTER)]
    due, fine = more["due_today"], more["not_listed"]
    out = {"lists": len(lists), "from": Path(lists[0]).stem[:10], "to": Path(lists[-1]).stem[:10], "cases": len(rows), "players": len(players),
           "first_game": {"said": round(said, 3), "played": round(played, 3), "low": round(draws[50], 3), "high": round(draws[1949], 3)},
           "next_two_games": {"games": len(later), "said": round(sum(s for _, s in later) / len(later), 3), "played": round(sum(y for y, _ in later) / len(later), 3)},
           "by_days_ahead": {k: {"cases": len(rs), "played": round(first(rs)[0], 3)} for k, rs in
                             (("0-1", [r for r in rows if r["ahead"] <= 1]), ("2-4", [r for r in rows if 2 <= r["ahead"] <= 4]), ("5+", [r for r in rows if r["ahead"] >= 5])) if rs},
           "discount": {"slip": slip, "tau": tau, "ships": played < 2 / 3 * said},
           "day_to_day": {"players": len({p for p, _ in more["day_to_day"]}), "next_three_games": doubt},
           "due_today": {"cases": len(due), "players": len({p for p, *_ in due}), "said": share([s for *_, s in due]), "played": share([y for _, y, _ in due])},
           "not_listed": {"cases": len(fine), "players": len({p for p, *_ in fine}), "said_as_healthy": share([s for *_, s in fine]), "played": share([y for _, y, _ in fine])}}
    out["due_today"]["slip"] = round(max(0, 1 - out["due_today"]["played"] / out["due_today"]["said"]), 2) if due else None
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    rest_only()
    if write and out["discount"]["ships"]:
        path = ROOT / "title_odds" / "params.json"
        params = json.loads(path.read_text())
        params["return_slip"] = {"slip": slip, "today": out["due_today"]["slip"], "tau": tau}
        params["day_to_day"] = [round(g["played"], 2) for g in doubt[:2]]
        path.write_text(json.dumps(params, indent=2) + "\n")


if __name__ == "__main__":
    rest_only() if "rest" in sys.argv[1:] else main("write" in sys.argv[1:])
