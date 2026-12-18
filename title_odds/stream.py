"""Plan one rotating roster spot under an add limit.

Consolidated from the earlier private fantasy engine. The planner uses Title Odds'
lineup values, not the earlier projection model. It never submits transactions.
"""
import math
from functools import lru_cache

from .lineup import best_lineup


def daily_gains(forecast, base_roster, days, candidates):
    """Marginal lineup points for each candidate on each remaining day.

base_roster excludes the spot being rotated. A bench player contributes only
when they improve the best legal lineup, not simply whenever they have a game.
"""
    days, roster = list(days), list(base_roster)
    if any(day < forecast.day for day in days):
        raise ValueError("Only remaining days can be planned.")
    slots, players = forecast.season.rules.slots, forecast.season.players

    def score(pids, day):
        return best_lineup([(pid, forecast.values(pid).get(day, 0), players[pid].slots)
                            for pid in pids], slots)[0]

    base = [score(roster, day) for day in days]
    out = {}
    for pid in candidates:
        if pid in roster:
            raise ValueError("A candidate cannot already occupy another roster spot.")
        out[pid] = [max(0.0, score(roster + [pid], day) - base[i]) for i, day in enumerate(days)]
    return out


def plan_slot(gains, max_adds, current=None, available_from=None):
    """Best plan among the supplied players, using each new player at most once.

gains maps player IDs to equal-length vectors of nonnegative daily points.
available_from maps IDs to the first pickup day (zero-based); verify these dates
and your remaining add budget in your league. The currently held player costs
no add and can be kept for the whole horizon. Once dropped, they cannot return.
Ties prefer fewer adds. Returns points above the fixed base roster and segments
with inclusive day indices. Up to 12 players and 14 days are supported.
"""
    if not isinstance(max_adds, int) or isinstance(max_adds, bool) or not 0 <= max_adds <= 14:
        raise ValueError("The add limit must be an integer from 0 to 14.")
    if not gains:
        if current is not None:
            raise ValueError("The current player must be included in gains.")
        return {"points": 0.0, "adds": 0, "segments": []}
    pids = list(gains)
    if len(pids) > 12:
        raise ValueError("Choose at most 12 players, including the current player.")
    days = len(gains[pids[0]])
    if not 1 <= days <= 14 or any(len(gains[p]) != days for p in pids):
        raise ValueError("Provide equal-length forecasts for 1 to 14 days.")
    if any(not math.isfinite(v) or v < 0 for p in pids for v in gains[p]):
        raise ValueError("Daily points must be finite and nonnegative.")
    if current is not None and current not in gains:
        raise ValueError("The current player must be included in gains.")
    available = available_from or {}
    if any(not isinstance(d, int) or isinstance(d, bool) or d < 0 for d in available.values()):
        raise ValueError("Pickup days must be nonnegative integer indices.")
    initial = pids.index(current) if current is not None else -1
    initial_mask = 1 << initial if initial >= 0 else 0
    initial_count = int(initial >= 0)
    counts = [i.bit_count() for i in range(1 << len(pids))]
    choices = {}

    @lru_cache(None)
    def solve(day, held, used):
        if day == days:
            return 0.0, 0
        points, adds = solve(day + 1, held, used)
        points += gains[pids[held]][day] if held >= 0 else 0.0
        choice = held
        if counts[used] - initial_count < max_adds:
            for i, pid in enumerate(pids):
                if used & (1 << i) or available.get(pid, 0) > day:
                    continue
                rest, count = solve(day + 1, i, used | (1 << i))
                score, cost = rest + gains[pid][day], count + 1
                if score > points + 1e-9 or (abs(score - points) <= 1e-9 and cost < adds):
                    points, adds, choice = score, cost, i
        choices[day, held, used] = choice
        return points, adds

    points, adds = solve(0, initial, initial_mask)
    segments, held, used = [], initial, initial_mask
    for day in range(days):
        picked = choices[day, held, used]
        if picked >= 0:
            pid = pids[picked]
            if segments and segments[-1]["player"] == pid and segments[-1]["end"] == day - 1:
                segments[-1]["end"] = day
                segments[-1]["points"] += gains[pid][day]
            else:
                segments.append({"start": day, "end": day, "player": pid,
                                 "points": gains[pid][day], "add": picked != initial})
            used |= 1 << picked
        held = picked
    return {"points": points, "adds": adds, "segments": segments}
