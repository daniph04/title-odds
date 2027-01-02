"""Connecting a real league: the projections in now.js, and reading what ESPN sends."""
import json
import math
import random
import shutil
import subprocess
import unittest
from pathlib import Path

from title_odds import learned, live
from title_odds.league import DEFAULT_SCORING
from title_odds.model import PARAMS, back_chance, late_shift, play_probability, points_per_game, rested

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
// Tonight: teams 1 and 3 play on day 16, one game starts at second 1000 and the other at 5000.
out.tips = [0, 3000, 6000].map((at) => {
  const D = X.convert(X.parsePaste(JSON.stringify(league)), { ...now, tips: { 1: { 16: 1000 }, 3: { 16: 5000 } } }, at * 1000);
  return [D.from, D.nba.T1[0], D.nba.T3[0], D.leagues[0].played[0]];
});
// An eleventh player in the injured place of a team with ten healthy ones.
const hurt = (id) => ({ playerId: id, lineupSlotId: 13, playerPoolEntry: { player: { fullName: "Player " + id, defaultPositionId: 2, proTeamId: 2, eligibleSlots: [1, 11, 12, 13], injuryStatus: "OUT" } } });
const sum = (v) => v.reduce((s, x) => s + x, 0);
out.reserve = [81, 82].map((id) => {
  const c = play((l) => l.teams[1].roster.entries.push(hurt(id))), R = c.L.rosters[1], cuts = c.E.drops(R), mine = c.E.weeklyMeans(R);
  const without = c.E.weeklyMeans(R.filter((p) => p !== String(id)));
  const means = c.L.rosters.map((r) => c.E.weeklyMeans(r)), places = c.E.places(c.L, c.L.rosters, means, 1, 300);
  const forced = sum(c.E.weeklyMeans(R, places.options[1].pid)), odds = c.E.titleOdds(c.L, means, 300)[1].title;
  c.D.rules.rosterSize = 0;
  return { places, forced, odds, none: a.E.places(a.L, a.L.rosters, a.L.rosters.map((r) => a.E.weeklyMeans(r)), 1, 300),
    rules: [c.D.rules.reserve, R.length], ir: c.D.players[id].ir, cuts, mine, without, free: sum(new Engine(c.D).weeklyMeans(R)), ten: a.E.weeklyMeans(a.L.rosters[1]), from: c.D.from, on: R.includes(cuts[0].pid) };
});
out.size = a.D.rules.rosterSize;
const d = play((l) => { l.teams[0].roster.entries[5].playerPoolEntry.player.injuryStatus = "DAY_TO_DAY"; });
out.doubt = [16, 18, 20].map((day) => [d.E.chance("6", day), a.E.chance("6", day)]);
const h = play((l) => { l.teams[0].roster.entries[7].playerPoolEntry.player.injuryStatus = "OUT"; });
out.cleared = [16, 30].map((day) => [a.E.chance("8", day), h.E.chance("8", day)]);
// Listed for rest: out until day 18 after playing his last game, out after missing one, day-to-day after missing
// one, day-to-day before sitting any out, and out for rest but with four games missed already.
out.resting = [{ back: 18, streak: 0 }, { back: 18, streak: 1 }, { doubt: true, streak: 1 }, { doubt: true, streak: 0 }, { back: 18, streak: 4 }].map((change) => {
  const one = new Engine(X.convert(X.parsePaste(JSON.stringify(league)), now)), two = new Engine(X.convert(X.parsePaste(JSON.stringify(league)), now));
  Object.assign(one.d.players["6"], { listed: true, resting: true, ...change }); Object.assign(two.d.players["6"], { listed: true, ...change });
  return [16, 18, 20, 34].map((day) => [one.chance("6", day), two.chance("6", day)]);
});
out.carried = [X.convert(X.parsePaste(JSON.stringify(league)), { ...now, players: { ...now.players, 6: { ...now.players[6], resting: true } } }).players["6"].resting, a.D.players["6"].resting];
// The learned chance, as it is and as if he had not missed his last game. Rested, hurt, and four games missed.
const two = { chance: [.6, .7, .65], well: [.95, .9, .85] }, calm = { nbaEnd: 60, nbaRecord: { T1: [20, 24] }, secondNights: {} };
out.well = [{ listed: false, streak: 1 }, { listed: true, streak: 1 }, { listed: true, streak: 1, resting: true, doubt: true }, { listed: false, streak: 4 }, { listed: false, streak: 0 }].map((change) => {
  const x = X.convert(X.parsePaste(JSON.stringify(league)), { ...now, ...calm, players: { ...now.players, 8: { ...now.players[8], ...two } } });
  const kept = x.players["8"].well; Object.assign(x.players["8"], change);
  return [kept, [16, 30, 44, 58].map((day) => new Engine(x).chance("8", day))];
});
out.free = X.convert(X.parsePaste(JSON.stringify(league)), { ...now, players: { ...now.players, 999: { ...now.players[8], ...two, games: 20, name: "Free", slots: [1, 11], team: "T1" } } }).players["999"].well;
// Out, and the date ESPN gives for his return is today.
const due = X.convert(X.parsePaste(JSON.stringify(league)), { ...now, players: { ...now.players, 2: { ...now.players[2], back: 16 } } });
out.due = new Engine(due).chance("2", 16);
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
    players["8"].update(streak=1, regular=True)                 # missed his team's last game; ESPN does not list him
    players["1"]["recent"] = list(players["1"]["average"])
    players["3"]["mates"] = [[20, 4.0], [30, -2.0]]
    players["5"].update(chance=[.9, .8, .7], team="T2")         # on team T2: a second night on day 30, losing, season ends on day 60
    for i, back in ((81, 30), (82, None)):                      # nobody's yet: the tests put them in an injured place
        players[str(i)] = {**players["9"], "name": f"Player {i}", "streak": 12, **({"back": back} if back else {})}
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
        # On his return date he is a player who just came back (not one still out), less the chance that the
        # date slips. Ten days on, most of that doubt is gone.
        p = self.now["players"]["2"]
        before = min(1, p["games"] / max(p["games"], p["games"] / p["rate"] - p["streak"]))
        self.assertAlmostEqual(self.out["four"]["back"], back_chance(0, before), places=9)
        self.assertAlmostEqual(self.out["four"]["later"], back_chance(10, before), places=9)
        self.assertGreater(self.out["four"]["later"], self.out["four"]["back"])
        self.assertLess(self.out["four"]["back"], .75 * PARAMS["returned"])

    def test_chance_is_the_same_in_python(self):
        for d, (two, five) in zip([16, 30, 49, 50, 51, 70, 200], self.out["four"]["chances"]):
            self.assertAlmostEqual(two, live.chance(self.now["players"]["2"], d, 16), places=9)
            self.assertAlmostEqual(five, live.chance(self.now["players"]["5"], d, 16, self.now), places=9)

    def test_rest(self):
        # Learned chance .9, .8, .7 by fortnight, on a team that has won 3 of 12 with the season ending on day 60.
        # Every game: the small shift, and the end of the season, which grows from day -10 to day 53.
        # Day 30 is also a second night. Without the rest sizes nothing moves.
        chances = dict(zip([16, 30, 49, 50, 51, 70, 200], (five for _, five in self.out["four"]["chances"])))
        r = live.PARAMS["rest"]
        logit = lambda c: math.log(c / (1 - c))
        late = lambda d: min(1, (d + 10) / 63) * late_shift([3, 12])
        self.assertAlmostEqual(logit(chances[16]), logit(.9) + r["every_game"] + late(16), places=9)
        self.assertAlmostEqual(logit(chances[30]), logit(.8) + r["every_game"] + r["second_night"] + late(30), places=9)
        self.assertAlmostEqual(logit(chances[49]), logit(.7) + r["every_game"] + late(49), places=9)
        self.assertAlmostEqual(logit(chances[200]), logit(.7) + r["every_game"] + late_shift([3, 12]), places=9)
        self.assertEqual(rested(.9, 30, [30], [3, 12], 60, None), .9)

    def test_tonight(self):
        # Before the first game, between the two, and after both have started: day 16 counts for the team that
        # has not started yet, and the points already scored today are in.
        self.assertEqual(self.out["tips"], [[16, 16, 16, 150], [16, 18, 16, 150], [17, 18, 18, 150]])

    def test_injured_place(self):
        self.assertEqual(self.out["size"], 10)
        dated, open_ = self.out["reserve"]
        for case, day in ((dated, 30), (open_, dated["from"])):
            # One place too many from the day he can be back: somebody goes, whoever costs least.
            self.assertEqual((case["rules"], case["ir"], len(case["cuts"]), case["cuts"][0]["day"], case["on"]), ([1, 11], True, 1, day, True))
            self.assertLessEqual(sum(case["mine"]), case["free"] + 1e-9)               # never more than with eleven players
            self.assertGreaterEqual(sum(case["mine"]), sum(case["without"]) - 1e-9)    # he could always let the injured one go
            self.assertLess(sum(case["mine"]), case["free"])
        self.assertAlmostEqual(dated["mine"][0], dated["ten"][0])                      # this week nothing changes: he is out

    def test_who_to_let_go(self):
        for i, case in enumerate(self.out["reserve"]):
            places = case["places"]
            self.assertIsNone(case["none"])                                            # ten players, ten places
            self.assertEqual((places["hurt"], places["day"]), (str(81 + i), case["cuts"][0]["day"]))
            costs = [o["cost"] for o in places["options"]]
            self.assertEqual((len(costs), costs), (4, sorted(costs)))
            self.assertEqual(places["options"][0]["pid"], case["cuts"][0]["pid"])      # the one the forecast counts on
            self.assertEqual(places["options"][0]["title"], case["odds"])              # and with him gone, the forecast itself
            self.assertLessEqual(case["forced"], sum(case["mine"]) + 1e-9)             # any other choice costs points

    def test_rested_is_not_hurt(self):
        # A regular who missed one game. Not on ESPN's list: he plays like anybody healthy. On it: the old doubt.
        p = self.now["players"]["8"]
        for (fine, hurt), ahead in zip(self.out["cleared"], (0, 14)):
            self.assertEqual(fine, play_probability(ahead, 0, p["rate"]))
            self.assertEqual(hurt, play_probability(ahead, 1, p["rate"]))
            self.assertEqual(fine, live.chance({**p, "listed": False}, 16 + ahead, 16))
            self.assertEqual(hurt, live.chance({**p, "listed": True}, 16 + ahead, 16))
        self.assertGreater(self.out["cleared"][0][0], self.out["cleared"][0][1] + .2)

    def test_a_night_off_is_not_an_injury(self):
        p, days = {**self.now["players"]["6"], "listed": True}, self.now["nba"]["3"]
        cases = [{"back": 18, "streak": 0}, {"back": 18, "streak": 1}, {"doubt": True, "streak": 1}, {"doubt": True, "streak": 0}, {"back": 18, "streak": 4}]
        for change, rows in zip(cases, self.out["resting"]):
            for d, (rest, hurt) in zip((16, 18, 20, 34), rows):                       # the page and live.py agree
                self.assertAlmostEqual(rest, live.chance({**p, **change, "resting": True}, d, 16, None, days), places=9)
                self.assertAlmostEqual(hurt, live.chance({**p, **change}, d, 16, None, days), places=9)
        out, missed, tag, before, long = self.out["resting"]
        healthy = [play_probability(d - 16, 0, p["rate"]) for d in (16, 18, 20, 34)]
        self.assertEqual(out[0][0], 0)                                                # still out tonight
        for rows in (out, missed):
            for (rest, hurt), fine in list(zip(rows, healthy))[1:]:
                self.assertAlmostEqual(rest, fine, places=9)                          # from his date, like anybody healthy
                self.assertGreater(rest, hurt)
        self.assertEqual([r for r, _ in tag], healthy)
        self.assertEqual(before[0], [PARAMS["day_to_day"][0]] * 2)                    # he may still sit tonight
        self.assertTrue(all(rest == hurt for rest, hurt in long))                     # four missed games is no night off
        self.assertEqual(self.out["carried"], [True, None])

    def test_one_night_off_costs_nothing_later(self):
        # The learned chance without the missed game for the one who rested, with it for the one who is hurt.
        chance, well, days = [.6, .7, .65], [.95, .9, .85], (16, 30, 44, 58)
        p = {**self.now["players"]["8"], "chance": chance, "well": well, "team": "T1"}
        when = {**self.now, "nbaEnd": 60, "nbaRecord": {**self.now["nbaRecord"], p["team"]: [20, 24]}, "secondNights": {}}
        cases = [{"listed": False, "streak": 1}, {"listed": True, "streak": 1}, {"listed": True, "streak": 1, "resting": True, "doubt": True},
                 {"listed": False, "streak": 4}, {"listed": False, "streak": 0}]
        for change, (kept, rows) in zip(cases, self.out["well"]):
            self.assertEqual(kept, well)
            for d, c in zip(days, rows):                                              # the page and live.py agree
                self.assertAlmostEqual(c, live.chance({**p, **change}, d, 16, when, self.now["nba"]["1"]), places=9)
        rested_, hurt, listed, long, healthy = (rows for _, rows in self.out["well"])
        for k, d in enumerate(days):
            want = lambda steps, streak: rested(steps[min(2, k)], d, (), when["nbaRecord"][p["team"]], 60, streak=streak, rate=p["rate"])
            self.assertAlmostEqual(rested_[k], want(well, 0), places=9)               # nothing is added for the missed game
            self.assertAlmostEqual(hurt[k], want(chance, 1), places=9)
            self.assertAlmostEqual(long[k], want(chance, 4), places=9)
            self.assertAlmostEqual(healthy[k], want(chance, 0), places=9)
        self.assertEqual(listed, rested_)                                             # listed for rest: the same
        self.assertEqual(self.out["free"], well)                                      # free agents carry it too

    def test_as_if_he_had_not_missed(self):
        row = lambda streak: {"pid": str(streak), "x": [0, 0, 0, 0, 20, streak, .8, 30], "cut": 50, "days": [[50, 54], [66], []], "said": [.1, .1, .1]}
        out = learned.unmissed([row(0), row(1), row(2), row(3)])
        self.assertEqual([(r["pid"], r["x"][5], r["x"][6]) for r in out], [("1", 0, .8), ("2", 0, .8)])
        self.assertAlmostEqual(out[0]["said"][0], (play_probability(0, 0, .8) + play_probability(4, 0, .8)) / 2)
        self.assertAlmostEqual(out[0]["said"][1], play_probability(16, 0, .8))
        self.assertTrue(math.isnan(out[0]["said"][2]))
        self.assertEqual(row(1)["x"][5], 1)

    def test_due_back_today(self):
        p = {**self.now["players"]["2"], "back": 16}
        self.assertAlmostEqual(self.out["due"], live.chance(p, 16, 16), places=9)
        self.assertGreater(self.out["due"], self.out["four"]["back"] + .2)      # much likelier than a date still ahead

    def test_day_to_day(self):
        first, second = PARAMS["day_to_day"]
        (a, was), (b, _), (c, same) = self.out["doubt"]
        self.assertEqual((a, b, c), (first, second, same))
        self.assertGreater(was, first)
        p, days = {**self.now["players"]["6"], "doubt": True}, self.now["nba"]["3"]
        self.assertEqual([live.chance(p, d, 16, None, days) for d in (16, 18, 20)], [a, b, c])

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
