"""Two mistakes managers make, checked on box scores before either goes into the model. Rules written first.

    python -m research.streaks

1. A bad week. A good player scores far under his average for five games and gets dropped, because the
   "last 7 days" column says so. Does he stay cold? Regulars (15+ games, 24+ minutes and 25+ points a game so
   far), every Monday from week 4. Cold: last five games at most 75% of his season average. Hot: 130% or more.
   Graded on his next ten games against his season average, his last five and the formula.
   Rule: the numbers change only if the formula misses cold or hot players by more than 5% on the tuning
   seasons and the exam seasons agree (95% range, one observation per season). If not, the page only says
   what usually happens next.

2. A fill-in. A backup gets the minutes of a regular who is out, scores like a starter and gets picked up.
   When the regular comes back, so do the minutes. The formula leans on recent games and cannot know.
   Every Monday, for each regular who missed his team's last game (24+ minutes, 10+ games) and each teammate
   who has played at least 5 games with him and 3 without him this season: the teammate's points a game with
   and without him, each pulled toward the formula by 5 games of it. If two regulars are out, the one who
   moves him most. The teammate's next four weeks are graded with the formula moved a share alpha of the way
   to the right number for that night. alpha is fitted on the tuning seasons.
   Rule: it ships if the squared error it saves on those games is above zero over the exam seasons (95%
   range, one observation per season). Who played that night comes from the box score here. The page only
   has ESPN's return dates, so in use it will do somewhat worse than this.
"""
import json
import statistics as st
from multiprocessing import Pool
from pathlib import Path

from title_odds.backtest import EXAM, WHOLE, by_season
from title_odds.data import season, whole_games
from title_odds.fit import TUNE
from title_odds.league import Season
from title_odds.model import points_per_game

OUT = Path(__file__).resolve().parent.parent / "results" / "streaks.json"
GAMES, MINUTES, POINTS, COLD, HOT, NEXT = 15, 24, 25, .75, 1.30, 10
REGULAR, WITH, WITHOUT, PULL, AHEAD = 24, 5, 3, 5, 28


def streaks(s):
    """(cold, hot or normal; season average; last five; formula; next ten)"""
    rows = []
    for pl in s.players.values():
        for days in s.weeks[3:]:
            past = pl.before(days[0])
            nxt = pl.games[len(past):len(past) + NEXT]
            if len(past) < GAMES or len(nxt) < 5 or st.mean(g[3] for g in past) < MINUTES:
                continue
            avg, last = st.mean(g[4] for g in past), st.mean(g[4] for g in past[-5:])
            if avg >= POINTS:
                kind = "cold" if last <= COLD * avg else "hot" if last >= HOT * avg else "normal"
                rows.append((kind, avg, last, points_per_game(past, pl.prev), st.mean(g[4] for g in nxt)))
    return rows


def fillins(s):
    """One row per game in the next four weeks: (the regular played, formula, with him, without him, scored)"""
    played, rows = {}, []
    for pid, pl in s.players.items():
        for g in pl.games:
            played.setdefault((g[1], g[0]), set()).add(pid)
    for days in s.weeks[3:]:
        cut, out = days[0], {}
        for pid, pl in s.players.items():
            past = pl.before(cut)
            if len(past) >= 10 and st.mean(g[3] for g in past) >= REGULAR:
                done = [d for d in s.sched[past[-1][1]] if d < cut]
                if done[-1] > past[-1][0]:
                    out.setdefault(past[-1][1], []).append(pid)
        for pid, pl in s.players.items():
            past = pl.before(cut)
            if len(past) < 10 or past[-1][1] not in out or pid in out[past[-1][1]]:
                continue
            team, mu, best = past[-1][1], points_per_game(past, pl.prev), None
            for t in out[team]:
                w = [g[4] for g in past if g[1] == team and t in played[(team, g[0])]]
                wo = [g[4] for g in past if g[1] == team and t not in played[(team, g[0])]]
                if len(w) >= WITH and len(wo) >= WITHOUT:
                    fw, fo = (sum(w) + PULL * mu) / (len(w) + PULL), (sum(wo) + PULL * mu) / (len(wo) + PULL)
                    if best is None or abs(fw - fo) > abs(best[1] - best[2]):
                        best = (t, fw, fo)
            if best:
                t, fw, fo = best
                for g in pl.games[len(past):]:
                    if g[0] >= cut + AHEAD or g[1] != team:
                        break
                    rows.append((t in played[(team, g[0])], mu, fw, fo, g[4]))
    return rows


def run(year):
    s = Season(year)
    return year, streaks(s), fillins(s)


def groups(rows):
    out = {}
    for kind in ("cold", "normal", "hot"):
        q = [r for r in rows if r[0] == kind]
        out[kind] = {"n": len(q), "next_10_vs_season_average": round(sum(r[4] for r in q) / sum(r[1] for r in q), 3),
                     "next_10_vs_last_5": round(sum(r[4] for r in q) / sum(r[2] for r in q), 3),
                     "next_10_vs_formula": round(sum(r[4] for r in q) / sum(r[3] for r in q), 3),
                     "back_to_90pct_of_average": round(sum(r[4] >= .9 * r[1] for r in q) / len(q), 3)}
    return out


def guess(r, alpha):
    return r[1] + alpha * ((r[2] if r[0] else r[3]) - r[1])


def saved(rows, alpha):
    return 1 - sum((r[4] - guess(r, alpha)) ** 2 for r in rows) / sum((r[4] - r[1]) ** 2 for r in rows)


def fit(rows):
    """Least squares for the share of the way to go."""
    return sum((r[4] - r[1]) * ((r[2] if r[0] else r[3]) - r[1]) for r in rows) / \
        sum(((r[2] if r[0] else r[3]) - r[1]) ** 2 for r in rows)


def backups(rows, alpha):
    """The case that costs leagues: he scored 15%+ more without the regular, and the regular is back."""
    q = [r for r in rows if r[0] and r[3] >= 1.15 * r[2]]
    return {"n": len(q), "scored_vs_formula": round(sum(r[4] for r in q) / sum(r[1] for r in q), 3),
            "scored_vs_with_him": round(sum(r[4] for r in q) / sum(r[2] for r in q), 3),
            "scored_vs_this_model": round(sum(r[4] for r in q) / sum(guess(r, alpha) for r in q), 3)}


def main():
    years = [y for y in EXAM if whole_games(season(y, verbose=False)) >= WHOLE]
    with Pool(4) as pool:
        got = {y: (a, b) for y, a, b in pool.map(run, [*TUNE, *years, max(TUNE) + 1])}
    tune_s, tune_f = [r for y in TUNE for r in got[y][0]], [r for y in TUNE for r in got[y][1]]
    alpha = fit(tune_f)
    cold = {y: sum(r[4] for r in got[y][0] if r[0] == "cold") / sum(r[3] for r in got[y][0] if r[0] == "cold") - 1 for y in years}
    hot = {y: sum(r[4] for r in got[y][0] if r[0] == "hot") / sum(r[3] for r in got[y][0] if r[0] == "hot") - 1 for y in years}
    now = max(TUNE) + 1
    out = {"bad_weeks": {
               "rule": f"regulars with {GAMES}+ games, {MINUTES}+ minutes and {POINTS}+ points a game; cold: last 5 at most "
                       f"{COLD:.0%} of the season average, hot: {HOT:.0%} or more; graded on the next {NEXT} games",
               "tuning": groups(tune_s), "exam": groups([r for y in years for r in got[y][0]]),
               "this_season": groups(got[now][0]),
               "formula_misses_cold_by_season": by_season(cold, 3), "formula_misses_hot_by_season": by_season(hot, 3)},
           "fill_ins": {
               "rule": f"regulars out with {REGULAR}+ minutes; teammates with {WITH}+ games with him and {WITHOUT}+ without; "
                       f"pulled toward the formula by {PULL} games; next {AHEAD} days",
               "alpha": round(alpha, 3), "tuning_games": len(tune_f), "tuning_squared_error_saved": round(saved(tune_f, alpha), 4),
               "exam_games": sum(len(got[y][1]) for y in years),
               "exam_squared_error_saved": by_season({y: saved(got[y][1], alpha) for y in years}, 4),
               "this_season_squared_error_saved": round(saved(got[now][1], alpha), 4),
               "backups_after_the_regular_is_back": {"tuning": backups(tune_f, alpha),
                                                     "exam": backups([r for y in years for r in got[y][1]], alpha),
                                                     "this_season": backups(got[now][1], alpha)}}}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
