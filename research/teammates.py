"""When a teammate is out, do the others score more? And when he comes back, less?
And does losing a passer hurt the shooters, as some analysts say?

    python research/teammates.py

For every game a regular played, the model's points per game from the games before it is the baseline.
That baseline already carries the team as it was in his recent games. What changes is the team today:
the fantasy points of regulars (20+ minutes) who are out today and were out last game too, so it was known
in the morning. The feature is today's missing points minus the average over his last ten games.
The effects are fitted on the tuning seasons and scored on the exam seasons, which they never saw.
It writes results/teammates.json.
"""
import bisect
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from title_odds import data                   # noqa: E402
from title_odds.backtest import EXAM          # noqa: E402
from title_odds.fit import TUNE               # noqa: E402
from title_odds.league import Season          # noqa: E402
from title_odds.model import points_per_game  # noqa: E402

REGULAR, RECENT = 20, 10
FEATURES = ["missing_points", "missing_points_x_his_size", "missing_assists", "missing_assists_x_his_threes"]


def missing(s, extra):
    """{(team, day): (fantasy points, assists) per game of the regulars who are out, known that morning}"""
    played, members = {}, {}
    for pid, pl in s.players.items():
        for day, team, *_ in pl.games:
            played.setdefault((team, day), set()).add(pid)
            members.setdefault(team, set()).add(pid)
    sums = {pid: ([0.0], [0.0], [0.0]) for pid in s.players}
    for pid, pl in s.players.items():
        mins, pts, ast = sums[pid]
        for g, (a, _) in zip(pl.games, extra[pid]):
            mins.append(mins[-1] + g[3])
            pts.append(pts[-1] + g[4])
            ast.append(ast[-1] + a)
    out = {}
    for team, days in s.sched.items():
        days = sorted(days)
        for i, day in enumerate(days[1:], 1):
            gone = [0.0, 0.0]
            for pid in members.get(team, ()):
                pl = s.players[pid]
                k = bisect.bisect_left(pl.days, day)
                if k < 5 or pl.games[k - 1][1] != team or pid in played.get((team, day), ()) \
                        or pid in played.get((team, days[i - 1]), ()):
                    continue
                mins, pts, ast = sums[pid]
                if mins[k] / k >= REGULAR:
                    gone[0] += pts[k] / k
                    gone[1] += ast[k] / k
            out[(team, day)] = gone
    return out


def rows(year):
    raw = data.season(year, verbose=False)
    s = Season(year, raw=raw)
    extra = {pid: [(g[7], g[15]) for g in raw[pid]["games"] if g[4] > 0] for pid in s.players}   # assists, threes
    gone = missing(s, extra)
    out = []
    for pl in s.players.values():
        for k, (day, team, _, _, pts) in enumerate(pl.games):
            past = pl.games[:k]
            if len(past) < 10 or day < 21 or (team, day) not in gone:
                continue
            base = points_per_game(past, pl.prev)
            if base < 5:
                continue
            before = [gone.get((g[1], g[0]), (0.0, 0.0)) for g in past[-RECENT:]]
            change = (gone[(team, day)][0] - sum(b[0] for b in before) / len(before)) / 100
            dast = (gone[(team, day)][1] - sum(b[1] for b in before) / len(before)) / 10
            threes = sum(x[1] for x in extra[pl.pid][:k]) / k
            out.append((base, pts, [change, change * base / 30, dast, dast * threes / 2]))
    return out


def fit(sample):
    """Least squares for actual - base = base * (b . x + c)."""
    n = len(FEATURES) + 1
    a = [[0.0] * n for _ in range(n)]
    v = [0.0] * n
    for base, pts, x in sample:
        z = [base * xi for xi in x] + [base]
        for i in range(n):
            v[i] += z[i] * (pts - base)
            for j in range(n):
                a[i][j] += z[i] * z[j]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(a[r][i]))
        a[i], a[p], v[i], v[p] = a[p], a[i], v[p], v[i]
        for r in range(n):
            if r != i:
                f = a[r][i] / a[i][i]
                a[r] = [x - f * y for x, y in zip(a[r], a[i])]
                v[r] -= f * v[i]
    return [v[i] / a[i][i] for i in range(n)]


def score(sample, b, only=None):
    sample = [r for r in sample if only is None or only(r)]
    e0 = e1 = s0 = s1 = 0.0
    for base, pts, x in sample:
        adj = base * (1 + sum(bi * xi for bi, xi in zip(b, x)) + b[-1])
        e0, e1 = e0 + abs(pts - base), e1 + abs(pts - adj)
        s0, s1 = s0 + (pts - base) ** 2, s1 + (pts - adj) ** 2
    n = len(sample)
    return {"games": n, "miss_before": round(e0 / n, 3), "miss_after": round(e1 / n, 3), "better_by": f"{1 - e1 / e0:.2%}",
            "rmse_before": round(math.sqrt(s0 / n), 3), "rmse_after": round(math.sqrt(s1 / n), 3)}


def main():
    tune = [r for y in TUNE for r in rows(y)]
    b = fit(tune)
    exam = [r for y in EXAM for r in rows(y)]
    big = lambda r: abs(r[2][0]) >= .3              # 30+ fantasy points more or less missing than lately
    star = {"his_points": 40, "missing": 50}
    lift = b[0] * star["missing"] / 100 + b[1] * star["missing"] / 100 * star["his_points"] / 30
    shooter = b[2] * 0.8 + b[3] * 0.8 * 3 / 2         # 8 assists a game go missing, for a player who makes 3 threes
    out = {"effects": dict(zip(FEATURES + ["constant"], [round(x, 4) for x in b])),
           "example": f"a 40-point player whose 50-point teammate goes out: {lift:+.1%}",
           "playmaker_out_for_a_shooter": f"8 assists a game go missing, for a player who makes 3 threes: {shooter:+.1%} on top",
           "tuning": score(tune, b), "exam": score(exam, b), "exam_when_it_changes": score(exam, b, big)}
    (ROOT / "results" / "teammates.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
