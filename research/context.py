"""Teammates and opponents, on top of the forecast the dashboard really uses.

    python research/context.py

research/teammates.py and research/matchups.py found the effects against the simple formula. The page uses
the learned forecast, which already sees how many minutes of teammates are out on the day it is made, so
part of the effect may be in there already. This checks it the way the page will use it:

  - on every Monday, the learned forecast made with only the seasons before (research/train.py),
  - for every game he plays from then to the end of the season,
  - the defence he faces (as it was that Monday) and home or away,
  - the regulars out that Monday, each still missing with the chance he does not play that day yet,
    against the points his team was missing in his last ten games.

Fitted on the tuning seasons, scored on the exam seasons. Writes results/context.json and the "context"
key of title_odds/params.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from title_odds import context as cx           # noqa: E402
from title_odds import data                    # noqa: E402
from title_odds.backtest import EXAM           # noqa: E402
from title_odds.fit import TUNE                # noqa: E402
from title_odds.league import Season           # noqa: E402

PARAMS = ROOT / "title_odds" / "params.json"
FEATURES = ["opponent", "home", "missing", "missing_x_size"]


def rows(year):
    """(forecast, points, features, days ahead) for every game after every Monday."""
    path = ROOT / ".cache" / f"learned_{year}.json"
    if not path.exists():
        return None
    raw = data.season(year, verbose=False)
    s = Season(year, raw=raw)
    home = {(pid, s.day(g[0])): g[3] for pid, p in raw.items() for g in p["games"]}
    gone, end, out = cx.missing(s), s.weeks[-1][-1], []
    for w, table in json.loads(path.read_text()).items():
        cut = s.weeks[int(w)][0]
        defence, away = cx.defences(s, cut), cx.absent(s, cut)
        for pid, (mu, _) in table.items():
            pl = s.players[pid]
            past = pl.before(cut)
            if mu < 5 or len(past) < 3:
                continue
            team, before = past[-1][1], cx.usual(pl, cut, gone)
            mates = [(fp, streak, rate, table.get(q, (0, None))[1]) for q, fp, streak, rate in away.get(team, ()) if q != pid]
            for day, t, opp, _, pts in pl.games[len(past):]:
                if t != team or day > end:
                    break
                now = sum(fp * (1 - cx.chance(day - cut, streak, rate, ch)) for fp, streak, rate, ch in mates)
                x = [defence.get(opp, 0.0), .5 if home.get((pid, day)) else -.5, (now - before) / 100, (now - before) / 100 * mu / 30]
                out.append((mu, pts, x, day - cut))
    return out


def fit(sample):
    """Least squares for points - forecast = forecast * (b . x + c)."""
    n = len(FEATURES) + 1
    a, v = [[0.0] * n for _ in range(n)], [0.0] * n
    for mu, pts, x, _ in sample:
        z = [mu * xi for xi in x] + [mu]
        for i in range(n):
            v[i] += z[i] * (pts - mu)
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
    return dict(zip(FEATURES + ["constant"], (v[i] / a[i][i] for i in range(n))))


def score(sample, c, keep=lambda r: True):
    """Average miss per game, before and after. The constant is left out, as on the page: it is the
    forecast's own small bias, not something about the game."""
    e0 = e1 = 0.0
    n = 0
    for mu, pts, x, ahead in sample:
        if not keep((mu, pts, x, ahead)):
            continue
        k = c["opponent"] * x[0] + c["home"] * x[1] + cx.slope(c, mu) * x[2]
        e0, e1, n = e0 + abs(pts - mu), e1 + abs(pts - mu * (1 + k)), n + 1
    return {"games": n, "miss_before": round(e0 / n, 3), "miss_after": round(e1 / n, 3), "better_by": f"{1 - e1 / e0:.2%}"} if n else None


def main():
    tune = [r for y in TUNE for r in rows(y) or ()]
    c = fit(tune)
    out = {"effects": {k: round(v, 4) for k, v in c.items()}, "tuning": score(tune, c), "exam": {}, "exam_seasons": {}}
    big = lambda r: abs(r[2][2]) >= .3
    soon = lambda r: r[3] < 28
    total = {"all": [0, 0.0, 0.0], "next_4_weeks": [0, 0.0, 0.0], "teammates_change_30_points": [0, 0.0, 0.0]}
    better = 0
    for y in EXAM:
        sample = rows(y)
        if not sample:
            continue
        label = f"{y - 1}-{y % 100:02d}"
        out["exam_seasons"][label] = score(sample, c)
        better += out["exam_seasons"][label]["miss_after"] < out["exam_seasons"][label]["miss_before"]
        for key, keep in (("all", lambda r: True), ("next_4_weeks", soon), ("teammates_change_30_points", big)):
            r = score(sample, c, keep)
            if r:
                t = total[key]
                t[0] += r["games"]
                t[1] += r["miss_before"] * r["games"]
                t[2] += r["miss_after"] * r["games"]
        print(label, out["exam_seasons"][label], flush=True)
    out["exam"] = {k: {"games": n, "miss_before": round(a / n, 3), "miss_after": round(b / n, 3), "better_by": f"{1 - b / a:.2%}"}
                   for k, (n, a, b) in total.items() if n}
    out["exam_seasons_better"] = f"{better} of {len(out['exam_seasons'])}"
    (ROOT / "results" / "context.json").write_text(json.dumps(out, indent=2) + "\n")
    params = json.loads(PARAMS.read_text())
    params["context"] = {k: round(c[k], 4) for k in FEATURES}
    PARAMS.write_text(json.dumps(params, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
