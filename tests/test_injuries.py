"""Saving ESPN's injury list: only the facts, in a fixed order."""
import unittest

from title_odds.injuries import facts

LINK = lambda pid: {"links": [{"href": f"https://www.espn.com/nba/player/_/id/{pid}/someone"}], "displayName": f"Player {pid}"}
RAW = {"injuries": [
    {"id": "12", "injuries": [{"athlete": LINK(9), "status": "Day-To-Day", "date": "2027-01-02T18:00Z", "longComment": "news",
                               "details": {"fantasyStatus": {"abbreviation": "GTD"}, "type": "Ankle", "returnDate": "2027-01-03"}}]},
    {"id": "3", "injuries": [{"athlete": LINK(7), "status": "Out", "date": "2027-01-01T18:00Z",
                              "details": {"fantasyStatus": {"abbreviation": "OUT"}, "type": "Knee", "detail": "Sprain", "side": "Left"}}]}]}


class Injuries(unittest.TestCase):
    def test_facts(self):
        out = facts(RAW)
        self.assertEqual([x["id"] for x in out], ["7", "9"])                 # team 3 before team 12
        self.assertEqual((out[0]["status"], out[0]["fantasy"], out[0]["type"], out[0]["back"]), ("Out", "OUT", "Knee", None))
        self.assertEqual((out[1]["fantasy"], out[1]["back"], out[1]["team"]), ("GTD", "2027-01-03", "12"))
        self.assertTrue(all("news" not in str(x) for x in out))              # no news text, only facts

    def test_nothing_listed(self):
        self.assertEqual(facts({}), [])


if __name__ == "__main__":
    unittest.main()
