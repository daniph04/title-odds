"""Pickup budgets, availability, lineup value and Python/browser agreement."""
import itertools
import json
import random
import shutil
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace

from title_odds.stream import daily_gains, plan_slot


def exhaustive(gains, budget, current=None, available=None):
    """Independent tiny-horizon check: enumerate complete daily assignments."""
    available = available or {}
    horizon = len(next(iter(gains.values())))
    best = (0, 0)
    for path in itertools.product([None, *gains], repeat=horizon):
        used = {current} if current else set()
        held, adds, score, valid = current, 0, 0, True
        for day, pid in enumerate(path):
            if pid != held:
                if pid is None or pid in used or available.get(pid, 0) > day:
                    valid = False
                    break
                adds += 1
                used.add(pid)
            held = pid
            score += gains[pid][day] if pid else 0
        if valid and adds <= budget:
            best = max(best, (score, -adds))
    return best[0], -best[1]


class PickupPlanning(unittest.TestCase):
    def test_zero_budget_keeps_the_current_player(self):
        out = plan_slot({"held": [2, 3], "new": [50, 50]}, 0, "held")
        self.assertEqual((out["points"], out["adds"]), (5, 0))
        self.assertEqual([s["player"] for s in out["segments"]], ["held"])

    def test_reserves_the_best_player_for_later(self):
        # Choosing only the best player for each interval misses B, C, A.
        out = plan_slot({"A": [10, 0, 100], "B": [9, 0, 0], "C": [0, 50, 0]}, 3)
        self.assertEqual((out["points"], out["adds"]), (159, 3))
        self.assertEqual([s["player"] for s in out["segments"]], ["B", "C", "A"])

    def test_waiver_date_prevents_an_early_pickup(self):
        out = plan_slot({"held": [1, 1, 1], "waiver": [100, 100, 100]}, 1, "held", {"waiver": 2})
        self.assertEqual((out["points"], out["adds"]), (102, 1))
        self.assertEqual(out["segments"][-1]["start"], 2)

    def test_dropped_players_cannot_be_reacquired(self):
        out = plan_slot({"held": [10, 0, 10], "new": [0, 20, 0]}, 2, "held")
        self.assertEqual((out["points"], out["adds"]), (30, 1))
        pids = [s["player"] for s in out["segments"]]
        self.assertEqual(len(pids), len(set(pids)))

    def test_equal_points_do_not_waste_an_add(self):
        out = plan_slot({"held": [2, 2], "new": [2, 2]}, 3, "held")
        self.assertEqual(out["adds"], 0)

    def test_invalid_forecasts_and_empty_pool(self):
        self.assertEqual(plan_slot({}, 0), {"points": 0, "adds": 0, "segments": []})
        for gains, budget in [({"p": [-1]}, 1), ({"p": [float("nan")]}, 1),
                              ({"p": [1], "q": [1, 2]}, 1), ({"p": [1]}, -1)]:
            with self.assertRaises(ValueError):
                plan_slot(gains, budget)

    def test_complete_sequences_agree_with_the_optimizer(self):
        rng = random.Random(12)
        for _ in range(35):
            gains = {p: [rng.randrange(8) for _ in range(4)] for p in ("a", "b", "c")}
            budget, held = rng.randrange(4), rng.choice(["a", None])
            available = {p: rng.randrange(5) for p in gains}
            want = exhaustive(gains, budget, held, available)
            out = plan_slot(gains, budget, held, available)
            self.assertEqual((out["points"], out["adds"]), want)

    def test_only_points_that_improve_the_lineup_count(self):
        players = {p: SimpleNamespace(slots={"UTIL"}) for p in ("base", "bench", "better")}
        values = {"base": {0: 10, 1: 10}, "bench": {0: 8, 1: 8}, "better": {0: 15, 1: 20}}
        forecast = SimpleNamespace(day=0, season=SimpleNamespace(players=players, rules=SimpleNamespace(slots=("UTIL",))), values=lambda p: values[p])
        self.assertEqual(daily_gains(forecast, ["base"], [0, 1], ["bench", "better"]),
                         {"bench": [0, 0], "better": [5, 10]})


@unittest.skipUnless(shutil.which("node"), "needs Node")
class BrowserPlanning(unittest.TestCase):
    def test_unrostered_pool_uses_public_projections_without_members(self):
        from tests.test_live import fake
        now, league, _ = fake()
        public = dict(now["players"]["1"], name="Unrostered Player", team="T1", pos="PG", slots=[0, 5, 11])
        now["players"].update(free=public, missing_team={**public, "team": None}, too_few_games={**public, "games": 1})
        league["members"] = [{"displayName": "PRIVATE TEST MEMBER"}]
        script = """
const X = require('./docs/espn.js'), {now,league} = JSON.parse(require('fs').readFileSync(0,'utf8'));
const d = X.convert(league,now);
console.log(JSON.stringify({pool:d.freeAgents, roster:d.leagues[0].rosters.flat().length,
  slots:[...d.players.free.slots], hasMembers:'members' in d, includesMember:JSON.stringify(d).includes('PRIVATE TEST MEMBER')}));
"""
        run = subprocess.run(["node", "-e", script], cwd=Path(__file__).resolve().parent.parent,
                             input=json.dumps({"now": now, "league": league}), text=True, capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), {"pool": ["free"], "roster": 80, "slots": ["0", "5", "11"],
                                                  "hasMembers": False, "includesMember": False})

    def test_random_plans_match_python_and_lineup_integration(self):
        rng = random.Random(9)
        cases = []
        for _ in range(40):
            cases.append({"gains": {p: [rng.randrange(9) for _ in range(5)] for p in ("a", "b", "c")},
                          "max": rng.randrange(4), "current": rng.choice([None, "a"]),
                          "available": {p: rng.randrange(6) for p in ("a", "b", "c")}})
        script = """
const {Engine, planSlot} = require('./docs/engine.js');
const cases = JSON.parse(require('fs').readFileSync(0,'utf8'));
const plans = cases.map(c => planSlot(c.gains,c.max,c.current,c.available));
const d = {first:0,from:0,cut:0,weeks:[[0,1]],playoffWeeks:[0],eligible:{F:['UTIL']},
  rules:{slots:['UTIL'],roundWeeks:1},nba:{T:[0,1]},params:{},players:{
  base:{mean:10,team:'T',pos:'F',chance:[1]}, held:{mean:8,team:'T',pos:'F',chance:[1]},
  better:{mean:15,team:'T',pos:'F',chance:[1]}}};
const e = new Engine(d);
console.log(JSON.stringify({plans, gains:e.pickupGains(['base','held'],'held',['better']),
  plan:e.planPickups(['base','held'],'held',['better'],1,{better:1})}));
"""
        root = Path(__file__).resolve().parent.parent
        run = subprocess.run(["node", "-e", script], cwd=root, input=json.dumps(cases), text=True, capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout)
        for c, got in zip(cases, out["plans"]):
            want = plan_slot(c["gains"], c["max"], c["current"], c["available"])
            self.assertEqual((got["points"], got["adds"]), (want["points"], want["adds"]))
        self.assertEqual(out["gains"]["gains"], {"held": [0, 0], "better": [5, 5]})
        self.assertEqual((out["plan"]["improvement"], out["plan"]["adds"]), (5, 1))


if __name__ == "__main__":
    unittest.main()
