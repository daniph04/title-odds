"""ESPN's NBA injury list as it stands now, saved in history/injuries/, because ESPN keeps no history of it.

With a season of these, research/ can learn how often a player listed day-to-day plays, and how often a
return date holds. Only the facts are kept: who, his team, his status, the injury and the date ESPN expects
him back. .github/workflows/injuries.yml runs it twice a day in season: in the morning, and before the games.
"""
import datetime as dt
import json
import re
from pathlib import Path

from . import data
from .live import INJURIES

OUT = Path(__file__).resolve().parent.parent / "history" / "injuries"


def facts(raw):
    """[{player id, name, team id, status, ...}] from ESPN's answer, in a fixed order."""
    out = []
    for team in raw.get("injuries", []):
        for i in team.get("injuries", []):
            found = re.search(r"/id/(\d+)", " ".join(x.get("href", "") for x in i.get("athlete", {}).get("links", [])))
            d = i.get("details") or {}
            out.append({"id": found.group(1) if found else None, "name": i.get("athlete", {}).get("displayName"),
                        "team": team.get("id"), "status": i.get("status"),
                        "fantasy": (d.get("fantasyStatus") or {}).get("abbreviation"), "type": d.get("type"),
                        "detail": d.get("detail"), "side": d.get("side"), "back": d.get("returnDate"), "listed": i.get("date")})
    return sorted(out, key=lambda x: (int(x["team"] or 0), x["name"] or ""))


def main(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    raw = data._get(INJURIES)
    players = facts(raw)
    path = OUT / f"{now:%Y-%m-%d-%H%M}Z.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"taken": now.strftime("%Y-%m-%dT%H:%MZ"), "espn": raw.get("timestamp"), "players": players},
                               separators=(",", ":")) + "\n")
    print(path.name, len(players), "players listed")
