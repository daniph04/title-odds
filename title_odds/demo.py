"""Write tests/demo.json, one made-up league on a real past season, and docs/data/backtest.js.

    python -m title_odds demo

The tests play that league with the Python engine and with the browser engine, and expect the same numbers.
The second file copies the exam results next to the page, so it can show them without a server.
"""
import json
from pathlib import Path

from .league import ELIGIBLE, Season
from .model import PARAMS
from .replay import Board, League
from .sim import title_odds, weekly_means

YEAR, CUT, LEAGUES = 2024, 8, 1
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "demo.json"
NAMES = ["Bank Shots", "Buzzer Beaters", "Corner Threes", "Fast Breakers", "Full Court Press",
         "Glass Cleaners", "Pick and Rolls", "Sixth Men", "Splash Zone", "Triple Doubles"]


def odds_path(board, lg):
    """Title odds every Monday from the forecast on, for the same rosters, until the champion is known."""
    s, path = board.season, []
    rosters = {t: list(r) for t, r in lg.rosters.items()}
    champion = lg.finish(rosters)[0]
    while lg.week < len(s.weeks):
        if lg.week <= s.playoff_weeks[0]:
            weeks = range(lg.week, len(s.weeks))
            means = {t: weekly_means(board.at(lg.week), rosters[t], weeks) for t in lg.teams}
            o = title_odds(s.rules, means, lg.remaining(), lg.wins, lg.points, s.playoff_weeks, n=4000)
            path.append([round(o[t]["title"], 4) for t in lg.teams])
        else:
            break
        lg.play_week(pickups=False)
    return champion, path


def build():
    board = Board(Season(YEAR))
    s = board.season
    f, leagues, used = board.at(CUT), [], set()
    for seed in range(LEAGUES):
        lg = League(board, seed)
        while lg.week < CUT:
            lg.play_week()
        row = {"rosters": [lg.rosters[t][:] for t in lg.teams], "wins": [lg.wins[t] for t in lg.teams],
               "points": [round(lg.points[t], 1) for t in lg.teams],
               "schedule": [list(g) for g in lg.remaining()]}
        row["champion"], row["path"] = odds_path(board, lg)
        leagues.append(row)
        used |= {p for r in row["rosters"] for p in r}
    first, weeks = s.weeks[CUT][0], range(CUT, len(s.weeks))
    players = {}
    for pid in sorted(used):
        pl = s.players[pid]
        mu, streak, rate, team = f.info(pid)
        past = pl.before(first)
        players[pid] = {
            "name": pl.name, "pos": pl.pos, "team": team, "mean": round(mu, 3), "streak": streak,
            "rate": round(rate, 4), "games": len(past),
            "average": round(sum(g[4] for g in past) / len(past), 2) if past else None,
            "monday": [round(board.at(w).mean(pid), 1) for w in weeks],
            "real": {d: v for d, v in board.actual[pid].items() if d >= first}}
    return {
        "season": f"{YEAR - 1}-{YEAR % 100}", "monday": s.monday.isoformat(), "cut": CUT, "names": NAMES,
        "weeks": s.weeks, "playoffWeeks": s.playoff_weeks, "params": PARAMS,
        "rules": {"slots": s.rules.slots, "playoffTeams": s.rules.playoff_teams, "roundWeeks": s.rules.round_weeks},
        "eligible": {p: sorted(v) for p, v in ELIGIBLE.items()},
        "nba": {t: sorted(d for d in g if first <= d <= s.weeks[-1][-1]) for t, g in s.sched.items()},
        "players": players, "leagues": leagues}


def track_record():
    """Copy the saved exam results next to the page."""
    results = ROOT / "results"
    exam = json.loads((results / "backtest.json").read_text())
    exam["tuning_trades"] = json.loads((results / "tuning.json").read_text())["trades"]
    if (results / "ml.json").exists():
        exam["ml"] = json.loads((results / "ml.json").read_text())
    (ROOT / "docs" / "data" / "backtest.js").write_text("window.BACKTEST = " + json.dumps(exam, separators=(",", ":")) + ";\n")


def main():
    OUT.write_text(json.dumps(build(), separators=(",", ":")) + "\n")
    print(OUT, f"{OUT.stat().st_size / 1024:.0f} KB")
    track_record()


if __name__ == "__main__":
    main()
