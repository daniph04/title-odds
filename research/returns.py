"""How often does a player play once he is back from a long absence?

    python research/returns.py

A real league knows ESPN's return date, so the page sets the chance to play to zero before it. After it,
the page used to keep the curve for players who are still out, which climbs back over months. This
measures what really happens after a return of 8 or more missed team games, fits one number on the
tuning seasons, and checks it on the exam seasons and on this season so far. It writes the number into
title_odds/params.json and the check into results/returns.json.

    python -m research.returns rest

The rest the page takes off the learned chance (back-to-backs, and the end of the season on a losing team)
used to skip players with a return date. This checks whether it belongs there too, with the sizes already in
params.json and nothing fitted. The small cut for every game is left out: `returned` was fitted on games that
already had it. Rule, written before looking: the log loss must fall on the five latest full seasons, one
observation per season, with a 95% range that leaves zero out, and it must not rise this season.

    python -m research.returns low

The study above only has players who had played 60% of their team's games before the absence. The page used
the same formula for everybody, so a player who had missed most of the season before it was read as somebody
who would keep missing games. This looks at the few who were below 60%: what the formula said, what they did,
and the log loss with the share read as never below 60%. One observation per player. Nothing is fitted: 60%
is where the study's own data starts.

What this cannot test: whether a player comes back on ESPN's date. Nobody kept old return dates then; the
lists saved since December 2026 are in research/dates.py.
"""
import json
import math
import statistics as st
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from title_odds import data          # noqa: E402
from title_odds.backtest import EXAM, by_season          # noqa: E402
from title_odds.fit import TUNE               # noqa: E402
from title_odds.league import Season          # noqa: E402
from title_odds.live import records, second_nights  # noqa: E402
from title_odds.model import PARAMS, play_probability, rested  # noqa: E402

MISSED, MINUTES, RATE = 8, 22, .6     # a regular who missed at least 8 team games in a row


def comebacks(s, least=RATE):
    """(player, index of his first game back, share of team games played before the absence), for regulars."""
    end = s.weeks[-1][-1]
    for pl in s.players.values():
        for k in range(1, len(pl.days)):
            day, last, team = pl.days[k], pl.days[k - 1], pl.games[k][1]
            if pl.games[k - 1][1] != team:
                continue
            sched = [d for d in s.sched[team] if d <= end]
            missed, before = sum(last < d < day for d in sched), [d for d in sched if d <= last]
            if missed < MISSED or len(before) < 10:
                continue
            there = set(pl.days)
            rate = sum(d in there for d in before) / len(before)
            if rate >= least and st.mean(g[3] for g in pl.games[max(0, k - 10):k]) >= MINUTES:
                yield pl, k, rate


def returns(year):
    """Every team game after a return: (days since the return, share of games played before the absence,
    the same share counting the absence, games missed, played?)"""
    s, out = Season(year), []
    end = s.weeks[-1][-1]
    for pl, k, rate in comebacks(s):
        there, day, last = set(pl.days), pl.days[k], pl.days[k - 1]
        sched = sorted(d for d in s.sched[pl.games[k][1]] if d <= end)
        missed, before = sum(last < d < day for d in sched), sum(d <= last for d in sched)
        seen = rate * before / (before + missed)
        out += [(d - day, rate, seen, missed, d in there) for d in sched if d > day]
    return out


def rest_check(year):
    """(year, [(chance without rest, chance with it, second night?, late and losing?, played?)]) for every team
    game after a return. The team's record is the one of the day he came back."""
    raw = data.season(year)
    s, size = Season(year, raw=raw), {**PARAMS["rest"], "every_game": 0.0}
    nights, over, known = second_nights(s.sched), max(d for v in s.sched.values() for d in v), {}
    out = []
    for pl, k, before in comebacks(s):
        day, team = pl.days[k], pl.games[k][1]
        if day not in known:
            known[day] = records(s, raw, day)
        for d in s.sched[team]:
            if day < d <= s.weeks[-1][-1]:
                p = min(.97, max(.02, PARAMS["returned"] * play_probability(d - day, 0, before)))
                q = rested(p, d, nights[team], known[day].get(team), over, size)
                late = rested(p, d, (), known[day].get(team), over, size) != p
                out.append((p, q, d in nights[team], late, d in set(pl.days)))
    return year, out


def rest():
    latest, now = [y for y in range(2022, max(TUNE) + 1)], max(TUNE) + 1
    with Pool(6) as pool:
        rows = dict(pool.map(rest_check, [*latest, now]))
    loss = lambda q, i: -st.mean(math.log(r[i] if r[4] else 1 - r[i]) for r in q)
    group = lambda q: {"games": len(q), "played": round(st.mean(r[4] for r in q), 3), "said_before": round(st.mean(r[0] for r in q), 3),
                       "said_now": round(st.mean(r[1] for r in q), 3)} if q else None
    every = [r for y in latest for r in rows[y]]
    better = by_season({y: loss(rows[y], 0) - loss(rows[y], 1) for y in latest})
    this = loss(rows[now], 0) - loss(rows[now], 1)
    out = {"log_loss_cut": better, "this_season": round(this, 4), "all": group(every), "second_night": group([r for r in every if r[2]]),
           "late_losing": group([r for r in every if r[3]]), "other": group([r for r in every if not r[2] and not r[3]]),
           "this_season_games": group(rows[now]), "ship": better["low"] > 0 and this >= 0}
    path = ROOT / "results" / "returns.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "rest": out}, indent=2) + "\n")
    print(json.dumps(out))


def low_rows(year):
    """(player, days since the return, share of games before the absence, played?) for players under RATE."""
    s, out = Season(year), []
    end = s.weeks[-1][-1]
    name = {id(pl): pid for pid, pl in s.players.items()}
    for pl, k, rate in comebacks(s, 0.0):
        if rate < RATE:
            there, day = set(pl.days), pl.days[k]
            out += [((year, name[id(pl)]), d - day, rate, d in there) for d in s.sched[pl.games[k][1]] if day < d <= end]
    return out


def low():
    years = [y for y in range(2004, max(TUNE) + 1) if (data.CACHE / f"season_{y}.json").exists()]
    with Pool(6) as pool:
        rows = [r for part in pool.map(low_rows, years) for r in part]
    said = lambda r, floor: min(.97, max(.02, PARAMS["returned"] * play_probability(r[1], 0, max(floor, r[2]))))
    loss = lambda q, y: -math.log(q if y else 1 - q)
    players = sorted({r[0] for r in rows})
    gain = [st.mean(loss(said(r, 0), r[3]) - loss(said(r, RATE), r[3]) for r in rows if r[0] == p) for p in players]
    half = 1.96 * st.stdev(gain) / math.sqrt(len(gain))
    out = {"seasons": len(years), "players": len(players), "games": len(rows), "played": round(st.mean(r[3] for r in rows), 3),
           "said": round(st.mean(said(r, 0) for r in rows), 3), "said_with_floor": round(st.mean(said(r, RATE) for r in rows), 3),
           "log_loss_cut_per_player": {"mean": round(st.mean(gain), 4), "low": round(st.mean(gain) - half, 4), "high": round(st.mean(gain) + half, 4),
                                       "players_better": sum(g > 0 for g in gain)}, "floor": RATE}
    path = ROOT / "results" / "returns.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "low_share": out}, indent=2) + "\n")
    print(json.dumps(out))


def chance(rows, share):
    """share=None is the old way: the curve for a player still out, asked the day before he returns."""
    if share is None:
        return [play_probability(a + 1, missed, seen) for a, _, seen, missed, _ in rows]
    return [min(.97, max(.02, share * play_probability(a, 0, rate))) for a, rate, *_ in rows]


def report(rows, share):
    loss = lambda p: -st.mean(math.log(q if y else 1 - q) for q, (*_, y) in zip(p, rows))
    old, new = chance(rows, None), chance(rows, share)
    return {"games": len(rows), "played": round(st.mean(y for *_, y in rows), 3),
            "said_before": round(st.mean(old), 3), "said_now": round(st.mean(new), 3),
            "log_loss_before": round(loss(old), 4), "log_loss_now": round(loss(new), 4),
            "first_week": {"played": round(st.mean(y for a, *_, y in rows if a <= 7), 3),
                           "said_before": round(st.mean(q for q, r in zip(old, rows) if r[0] <= 7), 3),
                           "said_now": round(st.mean(q for q, r in zip(new, rows) if r[0] <= 7), 3)}}


def main():
    tune = [r for y in TUNE for r in returns(y)]
    loss = lambda k: -sum(math.log(q if y else 1 - q) for q, (*_, y) in zip(chance(tune, k), tune))
    share = min((k / 100 for k in range(80, 101)), key=loss)
    exam = [r for y in EXAM for r in returns(y)]
    out = {"share": share, "rule": f"{MISSED}+ team games missed, {MINUTES}+ minutes and {RATE:.0%}+ of games before",
           "tuning": report(tune, share), "exam": report(exam, share)}
    now = returns(max(TUNE) + 1)
    if now:
        out["this_season"] = report(now, share)
    saved = ROOT / "results" / "returns.json"
    if saved.exists():
        out.update({k: v for k, v in json.loads(saved.read_text()).items() if k in ("rest", "low_share")})
    saved.write_text(json.dumps(out, indent=2) + "\n")
    path = ROOT / "title_odds" / "params.json"
    params = json.loads(path.read_text())
    params["returned"] = share
    path.write_text(json.dumps(params, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    {"rest": rest, "low": low}.get("".join(sys.argv[1:]), main)()
