"""Write docs/data/demo.js: a few made-up leagues on a real past season, for the dashboard.

    python -m title_odds demo

They are the first eight leagues of the backtest, in order, not the ones where the model looks good.
The season (2023-24) is one the model was never fitted on, and it is not part of the exam either.
"""
import json
from pathlib import Path

from .league import ELIGIBLE, Season
from .model import PARAMS
from .replay import Board, League
from .sim import title_odds, weekly_means

YEAR, CUT, LEAGUES = 2024, 8, 8
OUT = Path(__file__).resolve().parent.parent / "docs" / "data" / "demo.js"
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
    """Copy the saved exam results next to the demo, so the page can show them without a server."""
    results = OUT.parent.parent.parent / "results"
    exam = json.loads((results / "backtest.json").read_text())
    exam["tuning_trades"] = json.loads((results / "tuning.json").read_text())["trades"]
    if (results / "ml.json").exists():
        exam["ml"] = json.loads((results / "ml.json").read_text())
    (OUT.parent / "backtest.js").write_text("window.BACKTEST = " + json.dumps(exam, separators=(",", ":")) + ";\n")


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("window.DEMO = " + json.dumps(build(), separators=(",", ":")) + ";\n")
    print(OUT, f"{OUT.stat().st_size / 1024:.0f} KB")
    track_record()


if __name__ == "__main__":
    main()
