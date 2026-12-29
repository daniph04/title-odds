"""Teammates and opponents: only what was known that morning, and the page and Python agree."""
import unittest

from title_odds import context as cx
from title_odds import live
from title_odds.model import Forecast, back_chance

from . import fake


def without(pid, first):
    """The same season, with one player missing every game from day `first` on."""
    def change(raw):
        rows = raw[pid]["games"]
        start = rows[0][0]
        import datetime as dt
        monday = dt.date.fromisoformat(min(p["games"][0][0] for p in raw.values() if p["games"]))
        monday -= dt.timedelta(days=monday.weekday())
        raw[pid]["games"] = [g for g in rows if (dt.date.fromisoformat(g[0]) - monday).days < first]
        return raw
    return change


class Context(unittest.TestCase):
    def test_future_games_do_not_matter(self):
        a, b = fake.season(), fake.season(change=lambda r: {k: {**p, "games": [g[:5] + [0] * 11 if g[0] > "2029-12-20" else g
                                                                                 for g in p["games"]]} for k, p in r.items()})
        cut = 50
        self.assertEqual(cx.defences(a, cut), cx.defences(b, cut))
        self.assertEqual(cx.absent(a, cut), cx.absent(b, cut))
        ga, gb = cx.missing(a), cx.missing(b)
        for pid in list(a.players)[:20]:
            self.assertEqual(cx.usual(a.players[pid], cut, ga), cx.usual(b.players[pid], cut, gb))

    def test_a_regular_out_is_missed(self):
        s = fake.season(change=without("0-0", 60))
        team_days = sorted(d for d in s.sched["T0"] if d >= 60)
        cut = team_days[2] + 1                          # he has missed three team games by then
        out = {pid: streak for pid, _, streak, _ in cx.absent(s, cut).get("T0", [])}
        self.assertIn("0-0", out)
        self.assertGreaterEqual(out["0-0"], 3)
        gone = cx.missing(s)
        points = sum(g[4] for g in s.players["0-0"].games) / len(s.players["0-0"].games)
        self.assertGreaterEqual(gone[("T0", team_days[1])], points - 1e-9)
        self.assertEqual(gone[("T0", team_days[0])] >= points, False)       # the first game out was not known that morning

    def test_small_players_pick_up_nothing(self):
        c = {"missing": -0.03, "missing_x_size": 0.072}
        self.assertEqual(cx.slope(c, 5), 0)
        self.assertGreater(cx.slope(c, 40), cx.slope(c, 25))

    def test_the_exam_and_the_page_agree(self):
        s = fake.season(change=without("0-0", 60))
        cut = sorted(d for d in s.sched["T0"] if d >= 60)[2] + 1
        c = {"opponent": .97, "home": .02, "missing": -.03, "missing_x_size": .07}
        teams = {str(i): a for i, a in enumerate(sorted(s.sched))}
        ids = {a: i for i, a in teams.items()}
        nba = {i: sorted(s.sched[a]) for i, a in teams.items()}
        vs = {i: {d: (ids[s.sched[a][d]], (a, d) in s.home) for d in nba[i]} for i, a in teams.items()}
        size = {f"{k}-1": 35.0 for k in range(len(teams))}
        matchup, mates = live.context(s, cut, {}, size, nba, teams, vs, c)
        around, moved = cx.Around(s, cut, cx.missing(s), {}, c), 0
        for pid, mu in size.items():
            team = s.team_of(s.players[pid], cut)
            ahead = [d for d in nba[ids[team]] if d >= cut]
            for d, x in around.lift(pid, mu, team, ahead).items():
                step = [v for day, v in mates.get(pid, []) if day <= d]
                page = 1 + (matchup[ids[team]][nba[ids[team]].index(d)] + (step[-1] if step else 0)) / 100
                self.assertAlmostEqual(x, page, delta=.0065)        # the page rounds, and skips steps under half a point
                moved += bool(step)
        self.assertGreater(moved, 0)

    def test_the_whole_forecast_ignores_the_future(self):
        def stop(raw):
            return {k: {**p, "games": [g if g[0] < "2029-12-20" else g[:5] + [0] * 11 for g in p["games"]]} for k, p in raw.items()}
        honest, wrecked = fake.season(), fake.season(change=stop)
        cut = 50
        learned = {pid: [25.0, [.9, .8]] for pid in list(honest.players)[:40]}
        c = {"opponent": .97, "home": .02, "missing": -.03, "missing_x_size": .07}
        see = lambda s: Forecast(s, cut, "full", learned, cx.Around(s, cut, cx.missing(s), {}, c))
        a, b = see(honest), see(wrecked)
        for pid in learned:
            self.assertEqual(a.values(pid), b.values(pid))

    def test_chance_matches_the_page(self):
        p = {"games": 8, "rate": .9, "streak": 4, "back": 50}
        self.assertEqual(live.chance(p, 49, 16), 0)
        self.assertEqual(live.chance(p, 50, 16), back_chance(0, 1))     # 8 of 8 before the 4 he has missed
        self.assertGreater(live.chance(p, 80, 16), live.chance(p, 50, 16))
        q = {"games": 8, "rate": .9, "streak": 0, "chance": [.9, .8, .7]}
        self.assertEqual([live.chance(q, d, 16) for d in (16, 30, 44, 200)], [.9, .8, .7, .7])


if __name__ == "__main__":
    unittest.main()
