"""How often does a player play once he is back from a long absence?

    python research/returns.py

A real league knows ESPN's return date, so the page sets the chance to play to zero before it. After it,
the page used to keep the curve for players who are still out, which climbs back over months. This
measures what really happens after a return of 8 or more missed team games, fits one number on the
tuning seasons, and checks it on the exam seasons and on this season so far. It writes the number into
title_odds/params.json and the check into results/returns.json.

What this cannot test: whether a player comes back on ESPN's date. Nobody kept old return dates.
"""
import json
import math
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from title_odds.backtest import EXAM          # noqa: E402
from title_odds.fit import TUNE               # noqa: E402
from title_odds.league import Season          # noqa: E402
from title_odds.model import play_probability  # noqa: E402

MISSED, MINUTES, RATE = 8, 22, .6     # a regular who missed at least 8 team games in a row


def returns(year):
    """Every team game after a return: (days since the return, share of games played before the absence,
    the same share counting the absence, games missed, played?)"""
    s, out = Season(year), []
    end = s.weeks[-1][-1]
    for pl in s.players.values():
        there = set(pl.days)
        for k in range(1, len(pl.days)):
            day, last, team = pl.days[k], pl.days[k - 1], pl.games[k][1]
            if pl.games[k - 1][1] != team:
                continue
            sched = sorted(d for d in s.sched[team] if d <= end)
            missed, before = [d for d in sched if last < d < day], [d for d in sched if d <= last]
            if len(missed) < MISSED or len(before) < 10:
                continue
            rate = sum(d in there for d in before) / len(before)
            if rate < RATE or st.mean(g[3] for g in pl.games[max(0, k - 10):k]) < MINUTES:
                continue
            seen = rate * len(before) / (len(before) + len(missed))
            out += [(d - day, rate, seen, len(missed), d in there) for d in sched if d > day]
    return out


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
    (ROOT / "results" / "returns.json").write_text(json.dumps(out, indent=2) + "\n")
    path = ROOT / "title_odds" / "params.json"
    params = json.loads(path.read_text())
    params["returned"] = share
    path.write_text(json.dumps(params, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
