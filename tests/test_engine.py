import itertools
import random
import unittest

from tests import fake
from title_odds.data import parse_log
from title_odds.league import DEFAULT_SLOTS, ELIGIBLE, Rules
from title_odds.lineup import best_lineup
from title_odds.model import Forecast, play_probability, points_per_game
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
