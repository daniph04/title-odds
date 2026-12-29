"""The browser engine must agree with the Python one on the same league."""
import json
import random
import shutil
import subprocess
import unittest
from pathlib import Path

from title_odds.league import ELIGIBLE, Rules
from title_odds.model import PARAMS, play_probability
from title_odds.sim import title_odds
from title_odds.lineup import expected_lineup

ROOT = Path(__file__).resolve().parent.parent
LINEUPS = """
const { Engine } = require(process.argv[1] + "/docs/engine.js"), days = JSON.parse(require("fs").readFileSync(0, "utf8"));
console.log(JSON.stringify(days.map(({ slots, players }) => {
  const d = { weeks: [[0]], cut: 0, playoffWeeks: [0], rules: { slots, roundWeeks: 1 }, eligible: {}, params: {}, nba: { A: [0] }, players: {} };
  players.forEach(([value, chance, fills], i) => { d.players[i] = { team: "A", mean: value, slots: new Set(fills), chance: [chance] }; });
  return new Engine(d).weeklyMeans(Object.keys(d.players))[0];
})));
"""
JS = """
const demo = require(process.argv[1] + "/tests/demo.json");
const { Engine } = require(process.argv[1] + "/docs/engine.js");
const e = new Engine(demo), L = demo.leagues[0], m = L.rosters.map((r) => e.weeklyMeans(r));
console.log(JSON.stringify({ m, odds: e.titleOdds(L, m, 20000).map((o) => o.title), champion: e.replay(L, L.rosters).champion }));
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Parity(unittest.TestCase):
    def test_same_numbers(self):
        demo = json.loads((ROOT / "tests/demo.json").read_text())
        js = json.loads(subprocess.run(["node", "-e", JS, str(ROOT)], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(demo["params"], PARAMS)
        lg, first, weeks = demo["leagues"][0], demo["weeks"][demo["cut"]][0], range(demo["cut"], len(demo["weeks"]))

        def week_mean(roster, w):
            total = 0.0
            for d in demo["weeks"][w]:
                c = []
                for pid in roster:
                    p = demo["players"][pid]
                    if d in demo["nba"][p["team"]]:
                        c.append((pid, p["mean"], play_probability(d - first, p["streak"], p["rate"]), ELIGIBLE.get(p["pos"], ELIGIBLE["F"])))
                total += expected_lineup(c, demo["rules"]["slots"])
            return total
        means = {t: {w: week_mean(r, w) for w in weeks} for t, r in enumerate(lg["rosters"])}
        for t, row in enumerate(js["m"]):
            for w, x in zip(weeks, row):
                self.assertAlmostEqual(x, means[t][w], places=6)
        odds = title_odds(Rules(), means, lg["schedule"], dict(enumerate(lg["wins"])), dict(enumerate(lg["points"])),
                          demo["playoffWeeks"], n=20000)
        for t, x in enumerate(js["odds"]):
            self.assertAlmostEqual(x, odds[t]["title"], delta=0.015)
        self.assertEqual(js["champion"], lg["champion"])


    def test_same_lineups(self):
        # Days with more players than places, of every kind, some sure to play and some who fit nowhere.
        rng, days = random.Random(5), []
        for trial in range(60):
            slots = rng.choice([["PG", "SG", "SF", "PF", "C", "G", "F", "UTIL", "UTIL", "UTIL"], ["PG", "SG", "SF", "PF", "C"], ["G", "F", "C", "C", "UTIL"]])
            fills = lambda: sorted(set().union(*(ELIGIBLE[x] for x in rng.sample(["PG", "SG", "SF", "PF", "C"], rng.choice([1, 1, 2, 3])))) & set(slots))
            days.append({"slots": slots, "players": [[rng.uniform(5, 60), rng.choice([1, .97, rng.uniform(.05, .95)]), fills() if rng.random() > .05 else ["IR"]]
                                                     for _ in range(rng.randint(3, 15))]})
        js = json.loads(subprocess.run(["node", "-e", LINEUPS, str(ROOT)], input=json.dumps(days), capture_output=True, text=True, check=True).stdout)
        for day, x in zip(days, js):
            want = expected_lineup([(i, v, c, frozenset(f)) for i, (v, c, f) in enumerate(day["players"])], day["slots"])
            self.assertAlmostEqual(x, want, places=6)


if __name__ == "__main__":
    unittest.main()
