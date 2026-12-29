import itertools
import math
import random
import unittest

from tests import fake
from title_odds.data import parse_log
from title_odds.league import DEFAULT_SLOTS, ELIGIBLE, Rules
from title_odds.lineup import best_lineup, expected_lineup
from title_odds.model import PARAMS, Forecast, back_chance, doubtful, late_shift, play_probability, points_per_game, rested
from title_odds.replay import Board, League, round_robin
from title_odds.sim import bracket, title_odds
from title_odds.trades import even_trades, swap


class Lineup(unittest.TestCase):
    def test_greedy_matches_brute_force(self):
        rng, slots = random.Random(1), ["PG", "C", "F", "UTIL"]
        for _ in range(150):
            cands = [(k, rng.uniform(1, 50), ELIGIBLE[rng.choice(["PG", "SG", "SF", "PF", "C"])]) for k in range(6)]
            best = max(sum(c[1] for c, s in zip(p, slots) if c and s in c[2])
                       for p in itertools.permutations(cands + [None] * 2, 4)
                       if all(c is None or s in c[2] for c, s in zip(p, slots)))
            self.assertAlmostEqual(best_lineup(cands, slots)[0], best)

    def test_nobody_plays_twice(self):
        cands = [(k, 10 + k, ELIGIBLE["C"]) for k in range(8)]
        total, used = best_lineup(cands, DEFAULT_SLOTS)
        self.assertEqual(len(set(used.values())), len(used))
        self.assertEqual(len(used), 4)      # one C slot and three UTIL


class Bench(unittest.TestCase):
    def test_exact_against_every_way_the_day_can_go(self):
        rng = random.Random(2)
        for _ in range(40):
            slots = rng.choice([DEFAULT_SLOTS, ["PG", "C", "F", "UTIL"]])
            cands = [(k, rng.uniform(5, 60), rng.choice([1, rng.uniform(.1, .95)]), ELIGIBLE[rng.choice(["PG", "SG", "SF", "PF", "C", "C"])])
                     for k in range(rng.randint(2, 12))]
            want = 0.0
            for there in itertools.product([0, 1], repeat=len(cands)):
                chance = 1.0
                for (_, _, c, _), yes in zip(cands, there):
                    chance *= c if yes else 1 - c
                if chance:
                    want += chance * best_lineup([(k, v, e) for (k, v, _, e), yes in zip(cands, there) if yes], slots)[0]
            self.assertAlmostEqual(expected_lineup(cands, slots), want, places=8)

    def test_a_substitute_is_worth_something(self):
        # Two centers, one place for a center: the short way benches the second for good.
        slots = ["C"]
        star, sub = ("a", 50, .6, ELIGIBLE["C"]), ("b", 30, .9, ELIGIBLE["C"])
        self.assertAlmostEqual(expected_lineup([star, sub], slots), .6 * 50 + .4 * .9 * 30)
        self.assertGreater(expected_lineup([star, sub], slots), best_lineup([("a", 30, ELIGIBLE["C"]), ("b", 27, ELIGIBLE["C"])], slots)[0])
        self.assertEqual(expected_lineup([], slots), 0)


class Rest(unittest.TestCase):
    R = PARAMS["rest"]

    def shift(self, c, *a, **k):
        logit = lambda x: math.log(x / (1 - x))
        return logit(rested(c, *a, **k)) - logit(c)

    def test_far_from_the_end_only_the_small_shifts(self):
        r, end = self.R, 170
        self.assertAlmostEqual(self.shift(.8, 40, [], [3, 20], end), r["every_game"])
        self.assertAlmostEqual(self.shift(.8, 40, [40], [3, 20], end), r["every_game"] + r["second_night"])
        self.assertEqual(rested(.8, 40, [40], [3, 20], end, None), .8)

    def test_the_end_of_the_season_comes_on_slowly(self):
        r, end, lost, won = self.R, 170, [10, 40], [30, 40]
        late = [self.shift(.8, d, [], lost, end) - r["every_game"] for d in (end - 70, end - 50, end - 20, end - 7, end)]
        self.assertAlmostEqual(late[0], 0)
        self.assertTrue(all(a > b for a, b in zip(late, late[1:4])))        # a little more every week
        self.assertAlmostEqual(late[3], late[4])
        self.assertAlmostEqual(late[4], late_shift(lost))
        self.assertLess(late_shift(lost), -.5)
        self.assertGreater(late_shift(won), 0)                              # the others play more than the model says

    def test_one_game_never_flips_it(self):
        steps = [late_shift([w, 40]) for w in range(41)]
        self.assertTrue(all(a <= b for a, b in zip(steps, steps[1:])))
        self.assertLess(max(b - a for a, b in zip(steps, steps[1:])), .3)   # the old rule jumped .69 at 40%
        self.assertAlmostEqual(late_shift([2, 4]), late_shift([20, 40]), delta=.25)      # few games: near .500
        self.assertAlmostEqual(late_shift(None), late_shift([5, 10]))

    def test_a_regular_who_missed_a_game_or_two(self):
        r, end = self.R, 170
        base = self.shift(.6, 40, [], [20, 40], end)
        self.assertAlmostEqual(self.shift(.6, 40, [], [20, 40], end, streak=1, rate=.95) - base, r["missed"])
        self.assertAlmostEqual(self.shift(.6, 40, [], [20, 40], end, streak=2, rate=.775) - base, r["missed"] / 2)
        for streak, rate in ((0, .95), (3, .95), (1, .6)):
            self.assertAlmostEqual(self.shift(.6, 40, [], [20, 40], end, streak=streak, rate=rate), base)


class Dates(unittest.TestCase):
    def test_a_return_date_slips(self):
        slip = PARAMS["return_slip"]
        whole = PARAMS["returned"] * play_probability(0, 0, .9)
        self.assertAlmostEqual(back_chance(0, .9), whole * (1 - slip["slip"]))
        days = [back_chance(d, .9) / (PARAMS["returned"] * play_probability(d, 0, .9)) for d in (0, 3, 10, 30, 90)]
        self.assertTrue(all(a < b for a, b in zip(days, days[1:])))         # the doubt fades
        self.assertGreater(days[-1], .99)
        self.assertAlmostEqual(back_chance(0, .9, {**PARAMS, "return_slip": None}), whole)
        self.assertAlmostEqual(back_chance(0, .9, due=True), whole * (1 - slip["today"]))        # still out on the day itself
        # He had played one game in ten before it: read as the lowest share the study saw, not as a tenth.
        self.assertEqual(back_chance(20, .1), back_chance(20, PARAMS["returned_from"]))
        self.assertLess(back_chance(20, PARAMS["returned_from"]), back_chance(20, .9))

    def test_day_to_day(self):
        first, second = PARAMS["day_to_day"]
        self.assertEqual([doubtful(.9, k) for k in range(3)], [first, second, .9])
        self.assertEqual(doubtful(.3, 0), .3)                               # never better than his own chance
        self.assertEqual(doubtful(.9, 0, {}), .9)


class NoPeeking(unittest.TestCase):
    """The most important test here: the future must not change the forecast."""

    def test_future_box_scores_do_not_matter(self):
        day = 70
        honest = fake.season()

        def wreck(raw):
            for p in raw.values():
                for g in p["games"]:
                    if honest.day(g[0]) >= day:
                        g[4:] = [1, 99] + [0] * 10
            return raw
        wrecked = fake.season(change=wreck)
        a, b = Forecast(honest, day), Forecast(wrecked, day)
        for pid in honest.players:
            self.assertEqual(a.info(pid), b.info(pid))
            self.assertEqual(a.values(pid), b.values(pid))


class Model(unittest.TestCase):
    def test_chance_to_play(self):
        self.assertGreater(play_probability(1, 0, .95), play_probability(1, 0, .5))
        self.assertGreater(play_probability(1, 0, .95), play_probability(90, 0, .95))
        self.assertGreater(play_probability(60, 12, .8), play_probability(1, 12, .8))
        for ahead, streak, rate in itertools.product((0, 30, 160), (0, 1, 5, 40), (0, .5, 1)):
            self.assertTrue(0 < play_probability(ahead, streak, rate) < 1)

    def test_last_season_pulls_a_short_sample(self):
        hot = [(d, "T0", "T1", 30, 50.0) for d in range(4)]
        self.assertLess(points_per_game(hot, (70, 30, 25.0)), 40)
        self.assertEqual(points_per_game([], None), 0.0)


class Season(unittest.TestCase):
    def test_round_robin(self):
        games = round_robin(range(10), range(9), random.Random(0))
        self.assertEqual(len({frozenset(g[1:]) for g in games}), 45)
        for w in range(9):
            self.assertEqual(sorted(t for g in games if g[0] == w for t in g[1:]), list(range(10)))

    def test_bracket(self):
        score = {t: {0: 100 - t, 1: 0} for t in range(4)}
        self.assertEqual(bracket([0, 1, 2, 3], score, [[0], [1]]), 0)      # the better seed wins a tie

    def test_odds_add_up(self):
        means = {t: {w: 1000 + 40 * (t == 0) for w in range(8)} for t in range(10)}
        o = title_odds(Rules(), means, round_robin(range(10), range(4), random.Random(0)),
                       {t: 0 for t in range(10)}, {t: 0.0 for t in range(10)}, [4, 5, 6, 7], n=800)
        self.assertAlmostEqual(sum(x["title"] for x in o.values()), 1)
        self.assertAlmostEqual(sum(x["playoffs"] for x in o.values()), 4)
        self.assertEqual(max(o, key=lambda t: o[t]["title"]), 0)

    def test_a_whole_league(self):
        board = Board(fake.season())
        lg = League(board, seed=3)
        for _ in range(6):
            lg.play_week()
        owned = [p for r in lg.rosters.values() for p in r]
        self.assertEqual(len(owned), len(set(owned)))
        self.assertEqual({len(r) for r in lg.rosters.values()}, {13})
        self.assertEqual(sum(lg.wins.values()), 30)
        champion, finalists, top, _ = lg.finish()
        self.assertIn(champion, finalists)
        self.assertTrue(set(finalists) <= set(top))

    def test_even_trades_are_even(self):
        board = Board(fake.season())
        lg = League(board, seed=4)
        for _ in range(6):
            lg.play_week()
        f = board.at(6)
        for them, give, get in even_trades(f, lg.rosters, 0):
            avg = [sum(g[4] for g in board.season.players[p].before(f.day)) /
                   len(board.season.players[p].before(f.day)) for p in (give, get)]
            self.assertLessEqual(abs(avg[0] - avg[1]), 1.0)
            new = swap(lg.rosters, 0, them, give, get)
            self.assertIn(get, new[0])
            self.assertIn(give, new[them])


class Parsing(unittest.TestCase):
    def test_only_the_regular_season(self):
        stats = ["30", "5-10", "50", "1-3", "33", "2-2", "100", "7", "4", "1", "2", "3", "1", "13"]
        labels = ["MIN", "FG", "FG%", "3PT", "3P%", "FT", "FT%", "REB", "AST", "BLK", "STL", "PF", "TO", "PTS"]
        ev = lambda star=False: {"gameDate": "2024-01-05T01:00:00.000+00:00", "atVs": "@", "opponent": {"abbreviation": "B"},
                                 "team": {"abbreviation": "A", "isAllStar": star}}
        kind = lambda name, e: {"displayName": name, "categories": [{"events": [{"eventId": e, "stats": stats}]}, {}]}
        raw = {"labels": labels, "events": {"1": ev(), "2": ev(), "3": ev(True), "4": ev()},
               "seasonTypes": [kind("2023-24 Regular Season", "1"), kind("2023-24 Preseason", "2"),
                               kind("2023-24 Regular Season", "3"), kind("2023-24 Play In Regular Season", "4")]}
        self.assertEqual(parse_log(raw), [["2024-01-04", "A", "B", 0, 30, 13, 7, 4, 2, 1, 1, 5, 10, 2, 2, 1]])


if __name__ == "__main__":
    unittest.main()
