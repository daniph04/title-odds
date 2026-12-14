"""The browser engine must agree with the Python one on the same league."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from title_odds.league import ELIGIBLE, Rules
from title_odds.model import PARAMS, play_probability
from title_odds.sim import title_odds
from title_odds.lineup import best_lineup

ROOT = Path(__file__).resolve().parent.parent
JS = """
global.window = {};
require(process.argv[1] + "/docs/data/demo.js");
const { Engine } = require(process.argv[1] + "/docs/engine.js");
const e = new Engine(window.DEMO), L = window.DEMO.leagues[0], m = L.rosters.map((r) => e.weeklyMeans(r));
console.log(JSON.stringify({ m, odds: e.titleOdds(L, m, 20000).map((o) => o.title), champion: e.replay(L, L.rosters).champion }));
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Parity(unittest.TestCase):
    def test_same_numbers(self):
        demo = json.loads((ROOT / "docs/data/demo.js").read_text()[len("window.DEMO = "):].rstrip().rstrip(";"))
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
                        c.append((pid, p["mean"] * play_probability(d - first, p["streak"], p["rate"]),
                                  ELIGIBLE.get(p["pos"], ELIGIBLE["F"])))
                total += best_lineup(c, demo["rules"]["slots"])[0]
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


if __name__ == "__main__":
    unittest.main()
