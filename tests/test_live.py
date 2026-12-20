"""Connecting a real league: the projections in now.js, and reading what ESPN sends."""
import json
import math
import random
import shutil
import subprocess
import unittest
from pathlib import Path

from title_odds import live
from title_odds.league import DEFAULT_SCORING
from title_odds.model import points_per_game, rested

ROOT = Path(__file__).resolve().parent.parent
NODE = """
const { Engine } = require(process.argv[1] + "/docs/engine.js"), X = require(process.argv[1] + "/docs/espn.js");
const { now, league } = JSON.parse(require("fs").readFileSync(0, "utf8")), out = {};
const fails = (f) => { try { f(); return null; } catch (e) { return e instanceof X.Problem ? e.message : "CRASH " + e; } };
const play = (change) => {
  const l = JSON.parse(JSON.stringify(league)); change(l);
  const D = X.convert(X.parsePaste("junk " + JSON.stringify(l)), now), L = D.leagues[0], E = new Engine(D);
  const o = E.titleOdds(L, L.rosters.map((r) => E.weeklyMeans(r)), 1500);
  return { D, L, E, o, sum: o.reduce((s, x) => s + x.title, 0), playoffs: o.reduce((s, x) => s + x.playoffs, 0) };
};
const a = play(() => {});
out.four = { sum: a.sum, playoffs: a.playoffs, from: a.D.from, played: a.L.played, records: a.L.records, games: a.L.schedule.length, rounds: a.D.rounds,
  value: a.D.players["1"].mean, hurt: a.E.chance("2", a.D.from), back: a.E.chance("2", 50), later: a.E.chance("2", 60), weeks: a.E.weeklyMeans(a.L.rosters[0]),
  chances: [16, 30, 49, 50, 51, 70, 200].map((d) => [a.E.chance("2", d), a.E.chance("5", d)]),
  firsts: [[3, 26, 8, true], [2, 26, 8, true], [3, 26, 8, false], [99, 26, 0, true], [9, 0, 8, true]].map(([streak, back, games, regular]) => a.E.firstGame({ team: a.D.players["7"].team, streak, back, games, regular })),
  rusty: [27, 29].map((d) => [a.E.lift("7", d), now.matchup["4"][now.nba["4"].indexOf(d)]]),
  recent: [a.D.players["1"].recent, a.D.players["1"].average, a.D.players["4"].recent === undefined],
  lift: [19, 25, 31].map((d) => a.E.lift("3", d)), valued: [a.E.values("3")[25], a.D.players["3"].mean * a.E.chance("3", 25)] };
const b = play((l) => { l.settings.scheduleSettings.playoffTeamCount = 6; l.settings.scheduleSettings.matchupPeriods = { 1: [1], 2: [2], 3: [3], 4: [4], 5: [5], 6: [6], 7: [7] }; l.settings.scheduleSettings.matchupPeriodCount = 4; l.schedule = l.schedule.filter((m) => m.matchupPeriodId < 5); });
out.six = { sum: b.sum, playoffs: b.playoffs, rounds: b.D.rounds };
const e = b.E, order = [0, 1, 2, 3, 4, 5, 6, 7], wins = [9, 8, 7, 6, 5, 4, 3, 2], pts = order.map(() => 0);
const score = (t, w) => ({ 5: 50, 4: 40 })[t] || 1;             // only the two lowest seeds can score
out.upset = e.bracket(order.slice(), wins, pts, score);
out.tie = e.bracket(order.slice(), [5, 5, 4, 3, 2, 1, 0, 0], [10, 20, 0, 0, 0, 0, 0, 0], () => 0, order.map((i) => order.map((j) => +(i === 0 && j === 1)))).top.slice(0, 2);
out.links = [X.parseLink("https://fantasy.espn.com/basketball/team?leagueId=123456&teamId=4&seasonId=2030"), X.parseLink(" 123456 ")];
out.problems = {
  football: fails(() => X.parseLink("https://fantasy.espn.com/football/league?leagueId=1234")), nothing: fails(() => X.parseLink("hello")),
  half: fails(() => X.parsePaste('{"settings": {"na')), signedOut: fails(() => X.parsePaste('{"messages":["You are not authorized to view this League."]}')),
  categories: fails(() => play((l) => { l.settings.scoringSettings.scoringType = "H2H_CATEGORY"; })), season: fails(() => play((l) => { l.seasonId--; })),
  started: fails(() => play((l) => { l.status.currentMatchupPeriod = 6; })), undrafted: fails(() => play((l) => { l.teams[0].roster.entries = []; })),
};
out.missing = play((l) => l.settings.scoringSettings.scoringItems.push({ statId: 9, points: -1 })).D.missing;
console.log(JSON.stringify(out));
"""


def fake():
    """Eight invented teams in week 3 of a tiny season: 5 regular weeks, then two rounds of one week."""
    rng = random.Random(3)
    weeks = [list(range(7 * w, 7 * w + 7)) for w in range(8)]
    weight = {live.STATS[k]: v for k, v in DEFAULT_SCORING.items()}
    players = {str(i): {"name": f"Player {i}", "mean": [rng.uniform(0, 12) for _ in live.STATS],
                        "average": [rng.uniform(0, 12) for _ in live.STATS], "games": 8, "streak": 0, "rate": .9} for i in range(1, 81)}
    players["2"].update(back=50, streak=4)
    players["7"].update(back=26, streak=4, regular=True)
    players["1"]["recent"] = list(players["1"]["average"])
    players["3"]["mates"] = [[20, 4.0], [30, -2.0]]
    players["5"].update(chance=[.9, .8, .7], team="T2")         # on team T2: a second night on day 30, losing, season ends on day 60
    now = {"year": 2030, "season": "2029-30", "date": "2029-11-07", "day": 16, "monday": "2029-10-22", "shift": -1, "stats": list(live.STATS.values()),
           "params": live.PARAMS, "weeks": weeks, "nba": {str(t): [d for d in range(56) if (d + t) % 2] for t in range(1, 5)},
           "abbrev": {str(t): f"T{t}" for t in range(1, 5)}, "players": players,
           "secondNights": {"T2": [30]}, "nbaRecord": {"T2": [3, 12]}, "nbaEnd": 60}
    now["matchup"] = {t: [1.0 if d % 4 else -1.0 for d in days] for t, days in now["nba"].items()}
    entry = lambda i: {"playerId": i, "playerPoolEntry": {"player": {"fullName": f"Player {i}", "defaultPositionId": i % 5 + 1, "proTeamId": i % 4 + 1,
                                                                        "eligibleSlots": [i % 5, 11, 12], "injuryStatus": "ACTIVE"}}}
    teams = [{"id": t + 10, "name": f"Team {t}", "abbrev": f"T{t}", "record": {"overall": {"wins": 1, "losses": 1, "ties": 0, "pointsFor": 1500 + t}},
              "roster": {"entries": [entry(10 * t + k) for k in range(1, 11)]}} for t in range(8)]
    side = lambda t, w: {"teamId": t + 10, "pointsByScoringPeriod": {"15": 100 + t, "16": 50} if w == 3 else {}}
    schedule = [{"matchupPeriodId": w, "home": side((k + w) % 8, w), "away": side((7 - k + w) % 8, w), "winner": "HOME" if w < 3 else "UNDECIDED"}
                for w in range(1, 6) for k in range(4)]
    league = {"seasonId": 2030, "scoringPeriodId": 17, "status": {"currentMatchupPeriod": 3}, "teams": teams, "schedule": schedule,
              "settings": {"name": "Test league", "tradeSettings": {}, "rosterSettings": {"lineupSlotCounts": {**{str(s): 1 for s in range(5)}, "11": 2, "12": 3, "13": 1}},
                           "scoringSettings": {"scoringType": "H2H_POINTS", "scoringItems": [{"statId": i, "points": v} for i, v in weight.items()]},
                           "scheduleSettings": {"matchupPeriodCount": 5, "matchupPeriods": {str(p): [p] for p in range(1, 8)}, "playoffTeamCount": 4,
                                                "playoffSeedingRule": "H2H_RECORD", "divisions": [{}]}}}
    return now, league, weight


class Projections(unittest.TestCase):
    def test_box_scores_add_up_to_the_same_points(self):
        rng = random.Random(1)
        row = lambda: ["2029-11-01", "T1", "T2", 1, rng.randint(10, 40), *[rng.randint(0, 25) for _ in range(11)]]
        now, old = [row() for _ in range(17)], [row() for _ in range(40)]
        score = lambda g: sum(v * x for v, x in zip((DEFAULT_SCORING[k] for k in live.FIELDS[5:]), g[5:]))
        want = points_per_game([(0, "", "", g[4], score(g)) for g in now], (40, 0, sum(map(score, old)) / 40))
        got = dict(zip(live.STATS, live.project(now, old)[0]))
        self.assertAlmostEqual(want, sum(v * got[k] for k, v in DEFAULT_SCORING.items()), delta=0.02)

    def test_double_doubles(self):
        line = dict(zip(live.STATS, live.box(["", "", "", 1, 33, 20, 11, 10, 0, 0, 4, 8, 15, 4, 6, 0])))
        self.assertEqual((line["DD"], line["TD"], line["FGMI"], line["FTMI"], line["MIN"]), (1, 1, 7, 2, 33))


@unittest.skipUnless(shutil.which("node"), "needs Node")
class RealLeague(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.now, cls.league, cls.weight = fake()
        run = subprocess.run(["node", "-e", NODE, str(ROOT)], input=json.dumps({"now": cls.now, "league": cls.league}), capture_output=True, text=True)
        assert run.returncode == 0, run.stderr
        cls.out = json.loads(run.stdout)

    def test_reads_the_league(self):
        four = self.out["four"]
        self.assertAlmostEqual(four["sum"], 1)
        self.assertAlmostEqual(four["playoffs"], 4)
        self.assertEqual((four["games"], four["rounds"], four["records"][0]), (12, [[5], [6]], "1–1"))
        self.assertEqual(sorted(four["played"]), [150 + t for t in range(8)])
        self.assertEqual(four["from"], 16)
        mean = dict(zip(self.now["stats"], self.now["players"]["1"]["mean"]))
        self.assertAlmostEqual(four["value"], sum(v * mean[i] for i, v in self.weight.items()))

    def test_return_dates(self):
        self.assertEqual(self.out["four"]["hurt"], 0)
        self.assertGreater(self.out["four"]["later"], 0)
        # Back on his return date, he plays like someone who just came back, not like someone still out.
        self.assertGreater(self.out["four"]["back"], .75)
        self.assertGreaterEqual(self.out["four"]["back"], self.out["four"]["later"])

    def test_chance_is_the_same_in_python(self):
        for d, (two, five) in zip([16, 30, 49, 50, 51, 70, 200], self.out["four"]["chances"]):
            self.assertAlmostEqual(two, live.chance(self.now["players"]["2"], d, 16), places=9)
            self.assertAlmostEqual(five, live.chance(self.now["players"]["5"], d, 16, self.now), places=9)

    def test_rest(self):
        # Learned chance .9 on day 16: only the small shift for every game. Day 30: a second night, and the last
        # five weeks for a team that has won 3 of 12. Without the rest sizes nothing moves.
        chances = dict(zip([16, 30, 49, 50, 51, 70, 200], (five for _, five in self.out["four"]["chances"])))
        r = live.PARAMS["rest"]
        logit = lambda c: math.log(c / (1 - c))
        self.assertAlmostEqual(logit(chances[16]), logit(.9) + r["every_game"], places=9)
        self.assertAlmostEqual(logit(chances[30]), logit(.8) + r["every_game"] + r["second_night"] + r["late_losing"], places=9)
        self.assertAlmostEqual(logit(chances[49]), logit(.7) + r["every_game"] + r["late_losing"], places=9)
        self.assertEqual(rested(.9, 30, [30], [3, 12], 60, None), .9)
        self.assertEqual(rested(.9, 30, [], [6, 12], 60), rested(.9, 31, [], [6, 12], 60))      # 50% is not losing
        self.assertEqual(rested(.9, 30, [], [3, 9], 60), rested(.9, 30, [], None, 60))          # too few games to tell

    def test_opponent_and_teammates(self):
        # Player 3 is on team 4. Day 19: +1% for the opponent, no teammates yet; then +4%, then -2%.
        self.assertEqual([round(x, 6) for x in self.out["four"]["lift"]], [1.01, 1.05, .99])
        mine, plain = self.out["four"]["valued"]
        self.assertAlmostEqual(mine, plain * 1.05)

    def test_first_game_back(self):
        # Player 7 is on team 4. Only his first game back is discounted.
        (first, a), (second, b) = self.out["four"]["rusty"]
        self.assertAlmostEqual(first, live.PARAMS["first_game"] * (1 + a / 100))
        self.assertAlmostEqual(second, 1 + b / 100)

    def test_who_is_back_from_a_long_absence(self):
        # Team 4 plays on odd days and the forecast is for day 16. Missed so far, return day, season games, regular.
        self.assertEqual(self.out["four"]["firsts"], [27, None, None, 27, None])
        game, last = ["", "", "", 1, 30.0], ["", "", "", 1, 10.0]
        self.assertTrue(live.regular([game] * 5, []))
        self.assertFalse(live.regular([last] * 5, [game] * 70))
        self.assertTrue(live.regular([last] * 4, [game] * 15))
        self.assertFalse(live.regular([], [game] * 14))

    def test_last_five_games(self):
        # The page compares them with the season to flag a bad or a good week (research/streaks.py).
        last5, average, none = self.out["four"]["recent"]
        self.assertAlmostEqual(last5, average)
        self.assertTrue(none)
        game = lambda pts: ["2029-11-01", "T1", "T2", 1, 30, pts, 5, 3, 1, 1, 2, 8, 16, 2, 3, 1]
        self.assertIsNone(live.recent([game(20)] * 14))
        rows = [game(30)] * 15 + [game(10)] * 5
        self.assertEqual(live.recent(rows), live.box(game(10)))
        self.assertNotEqual(live.recent(rows), live.box(game(30)))

    def test_playoff_formats(self):
        self.assertAlmostEqual(self.out["six"]["sum"], 1)
        self.assertAlmostEqual(self.out["six"]["playoffs"], 6)
        # Seeds 5 and 6 win their first games, then beat the two teams that had a bye.
        self.assertEqual((self.out["upset"]["champion"], sorted(self.out["upset"]["finalists"])), (5, [4, 5]))
        self.assertEqual(self.out["tie"], [0, 1])       # fewer points, but he won the game between them

    def test_links_and_problems(self):
        self.assertEqual(self.out["links"], [{"id": "123456", "team": 4}, {"id": "123456", "team": None}])
        for name, message in self.out["problems"].items():
            self.assertTrue(message and not message.startswith("CRASH"), f"{name}: {message}")
        self.assertEqual(self.out["missing"], ["fouls"])


if __name__ == "__main__":
    unittest.main()
