"""Best legal lineup for one day."""


def best_lineup(cands, slots):
    """cands: [(key, value, eligible slots)]. Returns (total value, {slot index: key}).

    Taking players from best to worst, and keeping each one if the others can shuffle to make room,
    is exactly optimal here: sets of players that fit the slots form a transversal matroid, and
    greedy is optimal on matroids. No search needed.
    """
    used, by_key, total = {}, {}, 0.0

    def place(key, elig, seen):
        for i, s in enumerate(slots):
            if s in elig and i not in seen:
                seen.add(i)
                if i not in used or place(used[i], by_key[used[i]], seen):
                    used[i] = key
                    return True
        return False

    for key, value, elig in sorted(cands, key=lambda c: -c[1]):
        if value <= 0 or len(used) == len(slots):
            break
        by_key[key] = elig
        if place(key, elig, set()):
            total += value
    return total, used


def expected_lineup(cands, slots):
    """Expected points of the day when the manager starts the best lineup among the players who turn up.
    cands: [(key, points if he plays, chance that he plays, eligible slots)], each independent of the others.

    Putting expected points straight into best_lineup counts a doubtful star as a sure fraction of himself
    and leaves the man behind him on the bench for good. In real life the substitute plays when the star
    sits, so deep rosters are worth more than that says (research/lineups.py). This is exact: go down from
    the best player, keeping the chance of every set of players already in the lineup. Sets only differ by
    which slots their players can fill, so there are few of them. On most days everybody fits and it is
    just the sum.
    """
    c = sorted((x for x in cands if x[1] > 0 and x[2] > 0), key=lambda x: -x[1])
    if not c:
        return 0.0
    if len(best_lineup([(k, f, s) for k, f, _, s in c], slots)[1]) == len(c):
        return sum(f * p for _, f, p, _ in c)
    kinds = sorted({frozenset(s) for *_, s in c}, key=sorted)
    index, room = {k: i for i, k in enumerate(kinds)}, {}

    def fits(count):
        """Can this many players of each kind all start?"""
        if count not in room:
            room[count] = len(best_lineup([((i, j), 1, k) for i, k in enumerate(kinds) for j in range(count[i])], slots)[1]) == sum(count)
        return room[count]

    states, total = {(0,) * len(kinds): 1.0}, 0.0
    for _, f, p, s in c:
        i, after = index[frozenset(s)], {}
        for state, chance in states.items():
            more = state[:i] + (state[i] + 1,) + state[i + 1:]
            if fits(more):
                total += f * p * chance
                after[more] = after.get(more, 0.0) + chance * p
                after[state] = after.get(state, 0.0) + chance * (1 - p)
            else:
                after[state] = after.get(state, 0.0) + chance
        states = after
    return total
