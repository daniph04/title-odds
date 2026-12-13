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
