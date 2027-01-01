"""Trades as the page makes them, the learned correction, and injury return dates."""
import datetime as dt
import json
import math
import shutil
import subprocess
import unittest
from pathlib import Path

from title_odds import learned, live

ROOT = Path(__file__).resolve().parent.parent
NODE = """
const demo = require(process.argv[1] + "/tests/demo.json");
const { Engine } = require(process.argv[1] + "/docs/engine.js");
const e = new Engine(demo), L = demo.leagues[0], R = L.rosters, m = R.map((r) => e.weeklyMeans(r)), out = {};
out.before = R.map((r) => r.slice());
out.two = e.swap(R, 0, 3, [R[0][0], R[0][1]], [R[3][2], R[3][4]]);
out.one = e.swap(R, 0, 3, R[0][0], R[3][2]);
out.fair = e.fairTrades(R, m, 0, 10).map((t) => ({ ...t, again: e.theirs(R, m, 0, t) }));
out.even = e.evenTrades(R, 0).map((t) => [t.them, t.give, t.get].join());
out.weeks = R.map((_, t) => e.thisWeek(L, m, t));
out.untouched = JSON.stringify(R) === JSON.stringify(out.before);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Trades(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run(["node", "-e", NODE, str(ROOT)], capture_output=True, text=True, check=True)
        cls.out = json.loads(run.stdout)

    def test_two_for_two_moves_all_four(self):
        before, after = self.out["before"], self.out["two"]
        give, get = before[0][:2], [before[3][2], before[3][4]]
        self.assertTrue(set(get) <= set(after[0]) and not set(give) & set(after[0]))
        self.assertTrue(set(give) <= set(after[3]) and not set(get) & set(after[3]))
        self.assertEqual([len(r) for r in after], [len(r) for r in before])
        self.assertEqual(sorted(sum(after, [])), sorted(sum(before, [])))      # nobody appears or vanishes
        self.assertEqual(after[1:3], before[1:3])
        self.assertTrue(self.out["untouched"])                                  # the old rosters stay as they were

    def test_one_for_one_is_the_same_as_a_list_of_one(self):
        self.assertIn(self.out["before"][3][2], self.out["one"][0])
        self.assertIn(self.out["before"][0][0], self.out["one"][3])

    def test_fair_trades_leave_the_other_team_no_worse(self):
        for t in self.out["fair"]:
            self.assertGreaterEqual(t["theirs"]["season"], 0)
            self.assertGreaterEqual(t["theirs"]["playoffs"], 0)
            self.assertEqual(t["theirs"], t["again"])
            self.assertIn(",".join(map(str, [t["them"], t["give"], t["get"]])), self.out["even"])
        self.assertEqual(self.out["fair"], sorted(self.out["fair"], key=lambda t: -t["edge"]))

    def test_this_week_adds_up(self):
        weeks = self.out["weeks"]
        for t, w in enumerate(weeks):
            self.assertTrue(0 < w["win"] < 1)
            back = weeks[w["them"]]
            self.assertEqual(back["them"], t)                                   # each game is seen from both sides
            self.assertAlmostEqual(w["win"] + back["win"], 1, places=6)
            self.assertEqual(w["win"] > .5, w["mine"] > w["his"])


class Learned(unittest.TestCase):
    TREES = {"bias": 1.0, "trees": [[[[0, 5.0], [1, 0.5]], [10, 20, 30, 40]]]}

    def test_each_answer_picks_its_leaf(self):
        self.assertEqual(learned.total(self.TREES, [1, 0]), 11)       # no, no
        self.assertEqual(learned.total(self.TREES, [9, 0]), 21)       # yes, no
        self.assertEqual(learned.total(self.TREES, [1, 1]), 31)       # no, yes
        self.assertEqual(learned.total(self.TREES, [9, 1]), 41)       # yes, yes
        self.assertEqual(learned.total(self.TREES, [math.nan, math.nan]), 11)  # missing means no

    def test_forecast_keeps_chances_sensible(self):
        model = {"points": {"bias": 2.0, "trees": []}, "games": {"bias": 0.5, "trees": []}}
        x = [0.0] * 60
        out = learned.forecast([{"pid": "7", "x": x, "formula": 30.0, "said": [0.9, 0.2, math.nan]}], model)
        self.assertEqual(out["7"][0], 32.0)
        self.assertEqual(out["7"][1], [0.98, 0.7, 0])                 # never certain, and no games means 0

    def test_the_shipped_model_reads(self):
        model = json.loads(learned.PATH.read_text())
        self.assertEqual(model["trained_on"], sorted(model["trained_on"]))
        for part in ("points", "games"):
            for questions, leaves in model[part]["trees"]:
                self.assertEqual(len(leaves), 2 ** len(questions))


class Injuries(unittest.TestCase):
    def test_only_future_return_dates(self):
        monday = dt.date(2026, 10, 19)
        hurt = lambda pid, status, back: {"athlete": {"links": [{"href": f"https://espn.com/nba/player/_/id/{pid}/x"}]},
                                          "status": status, "details": {"returnDate": back}}
        raw = {"injuries": [{"injuries": [hurt(1, "Out", "2026-12-23"), hurt(2, "Out", "2026-12-01"),
                                          hurt(3, "Day-To-Day", "2026-12-23"), hurt(4, "Out", None)]}]}
        self.assertEqual(live.returns(raw, monday, 56), {"1": 65})
        self.assertEqual(live.returns(raw, monday, 65), {"1": 65})       # due back today: still out until ESPN says otherwise
        self.assertEqual(live.returns(raw, monday, 66), {})
        self.assertEqual(live.listed(raw), ({"1", "2", "3", "4"}, {"3"}))
        raw["injuries"][0]["injuries"][0]["details"]["type"], raw["injuries"][0]["injuries"][2]["details"]["type"] = "Knee", "Rest"
        self.assertEqual(live.nights_off(raw), {"3"})


if __name__ == "__main__":
    unittest.main()
