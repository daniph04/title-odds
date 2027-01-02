// The Python engine again, small enough to run in a browser tab.
// tests/test_parity.py checks that both give the same numbers.
(function (root) {
  "use strict";

  const bucket = (streak) => (streak === 0 ? 0 : streak < 3 ? 1 : streak < 8 ? 2 : 3);

  function playProbability(ahead, streak, rate, params) {
    const b = params.availability[bucket(streak)];
    const near = Math.exp(-ahead / b.tau);
    const x = b.far + b.near * near + rate * ((b.far_rate || 0) + (b.near_rate || 0) * near);
    return Math.min(0.97, Math.max(0.02, x));
  }

  // Best legal lineup: take players from best to worst, shuffling the others to make room.
  function bestLineup(cands, slots) {
    const used = new Array(slots.length).fill(null);
    let total = 0, filled = 0;
    const place = (c, seen) => {
      for (let i = 0; i < slots.length; i++) {
        if (seen[i] || !c.slots.has(slots[i])) continue;
        seen[i] = true;
        if (!used[i] || place(used[i], seen)) { used[i] = c; return true; }
      }
      return false;
    };
    cands.sort((a, b) => b.value - a.value);
    for (const c of cands) {
      if (c.value <= 0 || filled === slots.length) break;
      if (place(c, [])) { total += c.value; filled++; }
    }
    return { total, used: used.filter(Boolean) };
  }

  // Expected points of the day when the manager starts the best lineup among the players who turn up.
  // cands: [{value: points if he plays, chance, kind: {unit, base}}], each independent of the others. A lineup
  // is a number, how many players of each kind, and room(lineup) says whether they can all start. Putting
  // expected points straight into bestLineup counts a doubtful star as a sure fraction of himself and leaves the
  // man behind him on the bench for good; this is exact (research/lineups.py). Same as expected_lineup() in
  // title_odds/lineup.py.
  function expectedLineup(cands, room) {
    const c = cands.filter((x) => x.value > 0 && x.chance > 0).sort((a, b) => b.value - a.value);
    // One more of his kind, or -1 when his kind already fills every slot it can.
    const more = (lineup, k) => (Math.floor(lineup / k.unit) % k.base === k.base - 1 ? -1 : lineup + k.unit);
    let all = 0, total = 0;
    for (const x of c) { if (all >= 0) all = more(all, x.kind); total += x.value * x.chance; }
    if (all >= 0 && room(all)) return total;                    // everybody fits: no bench to count
    let states = new Map([[0, 1]]);
    total = 0;
    for (const x of c) {
      const after = new Map(), put = (k, v) => after.set(k, (after.get(k) || 0) + v);
      for (const [lineup, chance] of states) {
        const next = more(lineup, x.kind);
        if (next >= 0 && room(next)) {
          total += x.value * x.chance * chance;
          put(next, chance * x.chance);
          if (x.chance < 1) put(lineup, chance * (1 - x.chance));
        } else put(lineup, chance);
      }
      states = after;
    }
    return total;
  }

  function random(seed) {                       // mulberry32
    let a = seed >>> 0;
    return () => {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // One rotating roster spot. Dates and the add budget are supplied by the user;
  // no transaction is submitted and no player may be reacquired after being dropped.
  function planSlot(gains, maxAdds, current = null, availableFrom = {}) {
    if (!Number.isInteger(maxAdds) || maxAdds < 0 || maxAdds > 14) throw new Error("The add limit must be an integer from 0 to 14.");
    const pids = Object.keys(gains);
    if (!pids.length) {
      if (current !== null) throw new Error("The current player must be included in gains.");
      return { points: 0, adds: 0, segments: [] };
    }
    if (pids.length > 12) throw new Error("Choose at most 12 players, including the current player.");
    const days = gains[pids[0]].length;
    if (days < 1 || days > 14 || pids.some((p) => gains[p].length !== days)) throw new Error("Provide equal-length forecasts for 1 to 14 days.");
    if (pids.some((p) => gains[p].some((v) => !Number.isFinite(v) || v < 0))) throw new Error("Daily points must be finite and nonnegative.");
    if (current !== null && !pids.includes(current)) throw new Error("The current player must be included in gains.");
    if (Object.values(availableFrom).some((d) => !Number.isInteger(d) || d < 0)) throw new Error("Pickup days must be nonnegative integer indices.");
    const initial = current === null ? -1 : pids.indexOf(current), mask = initial < 0 ? 0 : 1 << initial;
    const counts = Array(1 << pids.length).fill(0), memo = new Map();
    for (let i = 1; i < counts.length; i++) counts[i] = counts[i >> 1] + (i & 1);
    const key = (d, held, used) => `${d}:${held}:${used}`;
    const solve = (day, held, used) => {
      if (day === days) return { points: 0, adds: 0 };
      const k = key(day, held, used);
      if (memo.has(k)) return memo.get(k);
      const rest = solve(day + 1, held, used);
      let best = { points: rest.points + (held < 0 ? 0 : gains[pids[held]][day]), adds: rest.adds, choice: held };
      if (counts[used] - Number(initial >= 0) < maxAdds) pids.forEach((pid, i) => {
        if (used & (1 << i) || (availableFrom[pid] || 0) > day) return;
        const next = solve(day + 1, i, used | (1 << i)), points = gains[pid][day] + next.points, adds = next.adds + 1;
        if (points > best.points + 1e-9 || (Math.abs(points - best.points) <= 1e-9 && adds < best.adds)) best = { points, adds, choice: i };
      });
      memo.set(k, best);
      return best;
    };
    const best = solve(0, initial, mask), segments = [];
    let held = initial, used = mask;
    for (let day = 0; day < days; day++) {
      const picked = memo.get(key(day, held, used)).choice;
      if (picked >= 0) {
        const pid = pids[picked], last = segments.at(-1);
        if (last && last.player === pid && last.end === day - 1) { last.end = day; last.points += gains[pid][day]; }
        else segments.push({ start: day, end: day, player: pid, points: gains[pid][day], add: picked !== initial });
        used |= 1 << picked;
      }
      held = picked;
    }
    return { points: best.points, adds: best.adds, segments };
  }

  class Engine {
    constructor(demo) {
      this.d = demo;
      this.first = demo.first ?? demo.weeks[demo.cut][0];       // the morning of the forecast
      this.from = demo.from ?? this.first;                      // first day that still counts
      this.left = demo.weeks.map((_, w) => w).slice(demo.cut);
      this.slots = {};
      for (const p in demo.eligible) this.slots[p] = new Set(demo.eligible[p]);
      this.memo = {};
      this.odds = {};
      this.kinds = new Map();                                   // "0,5,11" -> its place in a count of players
      this.unit = {};
      this.next = 1;
      this.fits = new Map();
      this.playoffDays = new Set(demo.playoffWeeks.flatMap((w) => demo.weeks[w]));
      const { roundWeeks } = demo.rules, pw = demo.playoffWeeks.map((w) => w - demo.cut);
      this.rounds = demo.rounds ? demo.rounds.map((r) => r.map((w) => w - demo.cut)) : [pw.slice(0, roundWeeks), pw.slice(roundWeeks)];
      // A week that has already started: fewer games left, so each one weighs more.
      const now = demo.weeks[demo.cut], left = now.filter((d) => d >= this.from).length;
      this.partial = left ? Math.sqrt(now.length / left) : 0;
    }

    player(pid) { return this.d.players[pid]; }
    slotsOf(pid) { const p = this.player(pid); return p.slots || this.slots[p.pos] || this.slots.F; }
    chance(pid, day) {
      const p = this.player(pid), P = this.d.params;
      if (p.back && day < p.back) return 0;                     // on the injury list with a return date
      // Listed for rest: a night off, not an injury. From the date he plays like anybody healthy, unless he has
      // already missed three or more (research/dates.py).
      const off = !!p.resting && !(p.streak > 2);
      if (p.back && !off) {
        // From that date he is a player who just came back, not one still out: they play almost like healthy
        // players (research/returns.py). The share he played before this absence, not counting it. But the date
        // itself often slips, unless it is today, and less so as the days go by (research/dates.py).
        // Never below the lowest share the study saw: the few under it played more than that, not less.
        const before = Math.max(P.returned_from || 0, p.games && p.rate ? Math.min(1, p.games / Math.max(p.games, p.games / p.rate - p.streak)) : 0.85);
        const ahead = day - p.back, s = P.return_slip, slip = s ? 1 - (p.back <= this.first ? s.today : s.slip) * Math.exp(-ahead / s.tau) : 1;
        return Math.min(0.97, Math.max(0.02, (P.returned || 1) * playProbability(ahead, 0, before, P) * slip));
      }
      const ahead = Math.max(0, day - this.first);
      // A regular who missed his last game or two and is not on ESPN's injury list: rested, not hurt.
      const fine = (off || (p.regular && p.listed === false)) && (p.streak === 1 || p.streak === 2);
      // He gets the chance he would have without those missed games (research/nightoff.py).
      const steps = fine ? p.well : p.chance, streak = fine ? 0 : p.streak;
      const c = steps ? this.rested(steps[Math.min(steps.length - 1, Math.floor(ahead / 14))], p, day, streak)       // learned, by fortnight
        : playProbability(ahead, streak, p.rate, P);
      // Back from a night off, ESPN still calls him day-to-day for a day. Before it, the tag means he may sit.
      if (!p.doubt || !P.day_to_day || (off && p.streak)) return c;
      // Listed day-to-day: his next two games are closer to a coin toss, whoever he is (research/dates.py).
      const game = (this.d.nba[p.team] || []).filter((d) => d >= this.first && d < day).length;
      return game < P.day_to_day.length ? Math.min(c, P.day_to_day[game]) : c;
    }

    // The learned chance, moved for what it gets wrong (research/availability.py and research/rest.py): a little
    // for every game, more on the second night of a back-to-back, and the end of the regular season, when losing
    // teams rest their players and the others play more than it says. That one grows over the last ten weeks and
    // slides with the team's record, so one win or one loss never flips it. A regular who has missed just his
    // last game or two also plays more than it says. Same as rested() in title_odds/model.py.
    rested(c, p, day, streak = p.streak) {
      const r = this.d.params.rest;
      if (!r || this.d.nbaEnd == null || !(c > 0 && c < 1)) return c;       // a league from before this change
      let x = Math.log(c / (1 - c)) + r.every_game;
      if (this.d.secondNights && (this.d.secondNights[p.team] || []).includes(day)) x += r.second_night;
      const w = this.d.nbaRecord && this.d.nbaRecord[p.team];
      if (r.losing_width == null) {                                         // a league saved with the older sizes
        if (w && w[1] >= r.games && w[0] / w[1] < r.losing && day > this.d.nbaEnd - r.late_days) x += r.late_losing;
        return 1 / (1 + Math.exp(-x));
      }
      const late = Math.min(1, Math.max(0, (day - this.d.nbaEnd + r.late_days) / (r.late_days - r.late_full)));
      if (late) {
        const [won, played] = w || [0, 0], share = (won + r.record_prior / 2) / (played + r.record_prior);
        const losing = 1 / (1 + Math.exp((share - r.losing) / r.losing_width));
        x += late * (r.late_losing * losing + r.late_other * (1 - losing));
      }
      if (streak === 1 || streak === 2) x += r.missed * Math.min(1, Math.max(0, (p.rate - r.missed_from) / (r.missed_to - r.missed_from)));
      return 1 / (1 + Math.exp(-x));
    }

    // The day a regular plays again after missing 8 or more team games. He scores less in that one game, whatever
    // his average says (research/ramp.py). Nobody who has not played yet this season has a streak to count, so
    // live.py gives him a long one.
    firstGame(p) {
      if (!p.back || !p.regular) return null;
      const days = this.d.nba[p.team] || [];
      if (p.streak + days.filter((d) => d >= this.first && d < p.back).length < 8) return null;
      return days.find((d) => d >= p.back) ?? null;
    }

    // How much more (or less) than his usual on one day: the defence he faces and home or away, then the
    // regulars missing around him against the ones missing lately. Worked out each morning by
    // title_odds/live.py, in percent; [[day, percent], ...] holds from each day until the next.
    lift(pid, day) {
      const p = this.player(pid), m = this.d.matchup && this.d.matchup[p.team];
      let mates = 0;
      for (const [d, x] of p.mates || []) { if (d > day) break; mates = x; }
      const rusty = this.firstGame(p) === day ? this.d.params.first_game || 1 : 1;
      return rusty * (1 + (((m && m[day]) || 0) + mates) / 100);
    }

    // Expected points for every game left on his team's schedule: {day: points}
    values(pid) {
      if (!this.memo[pid]) {
        const p = this.player(pid), v = {}, c = {};
        for (const day of this.d.nba[p.team] || []) if (day >= this.from) { c[day] = this.chance(pid, day); v[day] = p.mean * this.lift(pid, day) * c[day]; }
        this.memo[pid] = v;
        this.odds[pid] = c;
      }
      return this.memo[pid];
    }

    // Players are told apart only by the slots they can fill. A lineup is then a number: how many of each kind,
    // each kind with as many digits as it has slots to fill. null: he fits nowhere.
    kind(pid) {
      if (this.unit[pid] === undefined) {
        const mine = this.slotsOf(pid), slots = this.d.rules.slots, key = slots.filter((s, i) => slots.indexOf(s) === i && mine.has(s)).join();
        if (key && !this.kinds.has(key)) {
          const base = slots.filter((s) => mine.has(s)).length + 1;
          this.kinds.set(key, { unit: this.next, base, slots: mine });
          this.next *= base;
          if (this.next > Number.MAX_SAFE_INTEGER) this.plain = true;       // too many kinds to count: the short way
        }
        this.unit[pid] = this.kinds.get(key) || null;
      }
      return this.unit[pid];
    }
    room(lineup) {
      let ok = this.fits.get(lineup);
      if (ok === undefined) {
        const c = [];
        for (const k of this.kinds.values()) for (let n = Math.floor(lineup / k.unit) % k.base; n > 0; n--) c.push({ value: 1, slots: k.slots });
        ok = bestLineup(c, this.d.rules.slots).used.length === c.length;
        this.fits.set(lineup, ok);
      }
      return ok;
    }

    // Expected points of these players on one day, with the best lineup among the ones who play.
    dayPoints(roster, day) {
      const c = [];
      for (const pid of roster) {
        const v = this.values(pid)[day], kind = v > 0 ? this.kind(pid) : null;
        if (kind) c.push({ value: v / this.odds[pid][day], chance: this.odds[pid][day], kind });
      }
      if (this.plain) return bestLineup(c.map((x) => ({ value: x.value * x.chance, slots: x.kind.slots })), this.d.rules.slots).total;
      return c.length ? expectedLineup(c, (n) => this.room(n)) : 0;
    }

    // Who could go on `day`, cheapest first: [{day, pid, cost}]. cost: the points the team loses from then on.
    // away(pid): the first day he takes up a place.
    leaving(roster, day, away) {
      const last = this.d.weeks.at(-1).at(-1), out = [];
      for (const pid of roster) {
        if (away(pid) > day) continue;                                      // still on the injured list: no place to free
        const rest = roster.filter((x) => x !== pid);
        let cost = 0;
        for (const d of this.d.nba[this.player(pid).team] || []) if (d >= day && d <= last) cost += this.dayPoints(roster, d) - this.dayPoints(rest, d);
        out.push({ day, pid, cost });
      }
      return out.sort((x, y) => x.cost - y.cost);
    }

    // A player in an injured-reserve place does not count against the roster limit, until he is back. From that
    // day somebody has to go, and the manager lets go whoever costs him fewest points from then on. Without this
    // a team with an injured star would be counted with one player more than it can ever have. A player in that
    // place with no date could be back any day, so he counts from today. force: who goes first, instead.
    // [{day, pid, cost}]
    drops(roster, force = null) {
      const size = this.d.rules.rosterSize;
      if (!size || roster.length <= size) return [];
      const key = roster.join() + "|" + force;
      if (this.cuts && this.cuts.key === key) return this.cuts.out;
      const held = roster.filter((pid) => this.player(pid).ir).slice(0, this.d.rules.reserve || 0);
      const back = (pid) => (held.includes(pid) ? Math.max(this.from, this.player(pid).back || 0) : this.from);
      const moments = [];
      let active = roster.length - held.length;
      for (; active > size; active--) moments.push(this.from);              // over the limit already
      for (const day of held.map(back).sort((a, b) => a - b)) if (++active > size) { moments.push(day); active--; }
      const out = [];
      let now = roster.slice(), first = [];
      moments.forEach((day, k) => {
        const could = this.leaving(now, day, back);
        if (!k) first = could;
        const best = (!k && could.find((c) => c.pid === force)) || could[0];
        if (!best) return;
        out.push(best);
        now = now.filter((x) => x !== best.pid);
      });
      this.cuts = { key, out, first };
      return out;
    }

    weeklyMeans(roster, force = null) {
      const cuts = this.drops(roster, force);
      return this.left.map((w) => this.d.weeks[w].reduce((sum, day) =>
        sum + this.dayPoints(cuts.length ? roster.filter((pid) => !cuts.some((c) => c.pid === pid && day >= c.day)) : roster, day), 0));
    }

    // The place you have to free: the few players who would cost you fewest points, and your title odds with
    // each of them gone. Fewest points is not always best for the title, because the playoffs weigh more.
    // null when no place is needed. {day, hurt, options: [{pid, cost, title}]}, the one the forecast counts on first.
    places(league, rosters, means, me, n = 2000, few = 4) {
      const cuts = this.drops(rosters[me]);
      if (!cuts.length) return null;
      const day = cuts[0].day, first = this.cuts.first;
      const hurt = rosters[me].find((pid) => this.player(pid).ir && Math.max(this.from, this.player(pid).back || 0) === day) ?? null;
      const options = first.slice(0, few).map((c) => {
        const m = means.slice();
        m[me] = this.weeklyMeans(rosters[me], c.pid);
        return { pid: c.pid, cost: c.cost, title: this.titleOdds(league, m, n)[me].title };
      });
      return { day, hurt, options };
    }

    playoff(pid) {
      const p = this.player(pid), days = (this.d.nba[p.team] || []).filter((d) => this.playoffDays.has(d));
      const v = this.values(pid);
      return { games: days.length, points: days.reduce((s, d) => s + v[d], 0),
               chance: days.length ? days.reduce((s, d) => s + this.chance(pid, d), 0) / days.length : 0 };
    }

    pickupGains(roster, drop, candidates) {
      if (!roster.includes(drop)) throw new Error("Choose a player on your roster.");
      const days = this.d.weeks[this.d.cut].filter((d) => d >= this.from), base = roster.filter((p) => p !== drop);
      const score = (r, day) => this.dayPoints(r, day);
      const fixed = days.map((d) => score(base, d)), gains = {};
      for (const pid of [drop, ...candidates]) {
        if (base.includes(pid)) throw new Error("A candidate cannot already occupy another roster spot.");
        gains[pid] = days.map((d, i) => Math.max(0, score([...base, pid], d) - fixed[i]));
      }
      return { days, gains };
    }

    planPickups(roster, drop, candidates, maxAdds, available = {}) {
      const { days, gains } = this.pickupGains(roster, drop, candidates);
      if (!days.length) return { points: 0, adds: 0, segments: [], days, improvement: 0 };
      const first = {};
      for (const pid of candidates) {
        const i = days.findIndex((d) => d >= (available[pid] ?? this.from));
        first[pid] = i < 0 ? days.length : i;
      }
      const result = planSlot(gains, maxAdds, drop, first);
      return { ...result, days, improvement: result.points - gains[drop].reduce((s, v) => s + v, 0) };
    }

    // Play the rest of the season n times. See title_odds/sim.py for why the noise has three parts.
    titleOdds(league, means, n = 4000, seed = 1) {
      const T = means.length, W = this.left.length, { start, drift, week } = this.d.params.noise;
      const uniform = random(seed), reg = league.schedule.map(([w, a, b]) => [w - this.d.cut, a, b]);
      let spare = null;
      const gauss = () => {
        if (spare !== null) { const s = spare; spare = null; return s; }
        const r = Math.sqrt(-2 * Math.log(1 - uniform())), t = 2 * Math.PI * uniform();
        spare = r * Math.sin(t);
        return r * Math.cos(t);
      };
      const out = means.map(() => ({ title: 0, final: 0, playoffs: 0 }));
      const score = new Float64Array(T * W), wins = new Float64Array(T), pts = new Float64Array(T);
      const order = [...Array(T).keys()], played = league.played || [];
      const beaten = league.beaten && Array.from(league.beaten, () => new Float64Array(T));
      for (let k = 0; k < n; k++) {
        for (let t = 0; t < T; t++) {
          let level = 1 + start * gauss();
          for (let w = 0; w < W; w++) {
            level += drift * gauss();
            score[t * W + w] = means[t][w] * (level + week * (w ? 1 : this.partial) * gauss()) + (w ? 0 : played[t] || 0);
          }
        }
        for (let t = 0; t < T; t++) { wins[t] = league.wins[t]; pts[t] = league.points[t]; if (beaten) beaten[t].set(league.beaten[t]); }
        for (const [w, a, b] of reg) {
          const x = score[a * W + w], y = score[b * W + w];
          pts[a] += x; pts[b] += y; wins[x > y ? a : b]++;
          if (beaten) beaten[x > y ? a : b][x > y ? b : a]++;
        }
        const r = this.bracket(order, wins, pts, (t, w) => score[t * W + w], beaten);
        for (const t of r.top) out[t].playoffs++;
        for (const t of r.finalists) out[t].final++;
        out[r.champion].title++;
      }
      for (const o of out) for (const key in o) o[key] /= n;
      return out;
    }

    // Seeds by wins, then head to head if the league breaks ties that way (beaten), then points.
    bracket(order, wins, pts, score, beaten) {
      order.sort((a, b) => wins[b] - wins[a] || pts[b] - pts[a]);
      if (beaten) {
        for (let i = 0, j; i < order.length; i = j) {
          for (j = i + 1; j < order.length && wins[order[j]] === wins[order[i]];) j++;
          if (j - i < 2) continue;
          const tied = order.slice(i, j), edge = {};
          for (const a of tied) edge[a] = tied.reduce((s, b) => s + beaten[a][b] - beaten[b][a], 0);
          tied.sort((a, b) => edge[b] - edge[a] || pts[b] - pts[a]).forEach((t, k) => { order[i + k] = t; });
        }
      }
      const top = order.slice(0, this.d.rules.playoffTeams), seed = (t) => top.indexOf(t);
      let alive = [0];                                          // 1 v 4 and 2 v 3, or 1 v 8, 4 v 5, 2 v 7, 3 v 6
      while (alive.length < top.length) { const n = alive.length * 2; alive = alive.flatMap((s) => [s, n - 1 - s]); }
      alive = alive.map((s) => top[s]);                         // an empty place is a bye
      let finalists = alive;
      this.rounds.forEach((ws, r) => {
        if (r && this.d.rules.reseed) {
          const s = alive.slice().sort((a, b) => seed(a) - seed(b)), n = s.length;
          alive = s.slice(0, n / 2).flatMap((t, i) => [t, s[n - 1 - i]]);
        }
        if (alive.length === 2) finalists = alive;
        const sum = (t) => ws.reduce((s, w) => s + score(t, w), 0), next = [];
        for (let i = 0; i < alive.length; i += 2) {
          let a = alive[i], b = alive[i + 1];
          if (a === undefined || b === undefined) { next.push(a ?? b); continue; }
          if (seed(a) > seed(b)) [a, b] = [b, a];
          next.push(sum(a) >= sum(b) ? a : b);                  // the better seed wins a tie
        }
        alive = next;
      });
      return { champion: alive[0], finalists, top };
    }

    // give and get: one player each, or two lists of the same length.
    swap(rosters, me, them, give, get) {
      const r = rosters.slice(), [a, b] = [give, get].map((x) => [].concat(x));
      r[me] = r[me].map((p) => (a.includes(p) ? b[a.indexOf(p)] : p));
      r[them] = r[them].map((p) => (b.includes(p) ? a[b.indexOf(p)] : p));
      return r;
    }

    // Would the other manager have a reason to say yes? Points he gains over the season and in the playoffs.
    theirs(rosters, means, me, t) {
      const next = this.weeklyMeans(this.swap(rosters, me, t.them, t.give, t.get)[t.them]), old = means[t.them];
      const diff = next.map((x, w) => x - old[w]), sum = (v) => v.reduce((s, x) => s + x, 0);
      return { season: sum(diff), playoffs: sum(this.d.playoffWeeks.map((w) => diff[w - this.d.cut] || 0)) };
    }

    // Even trades that also leave the other team no worse. The ones that help you most come first.
    fairTrades(rosters, means, me, limit = 10, ok = () => true) {
      const out = [];
      for (const t of this.evenTrades(rosters, me)) {
        if (t.edge <= 0 || out.length === limit) break;
        if (!ok(t)) continue;
        const x = this.theirs(rosters, means, me, t);
        if (x.season >= 0 && x.playoffs >= 0) out.push({ ...t, theirs: x });
      }
      return out;
    }

    // Chance to win this week's game, with the same noise as the season.
    thisWeek(league, means, me) {
      const game = league.schedule.find(([w, a, b]) => w === this.d.cut && (a === me || b === me));
      if (!game) return null;
      const them = game[1] === me ? game[2] : game[1], { start, drift, week } = this.d.params.noise, played = league.played || [];
      const sd = Math.hypot(start, drift, week * this.partial), x = means[me][0], y = means[them][0];
      const mine = x + (played[me] || 0), his = y + (played[them] || 0), z = (mine - his) / (Math.hypot(x, y) * sd || 1e-9);
      const k = 1 / (1 + 0.2316419 * Math.abs(z)), tail = Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI)
        * k * (0.31938153 + k * (-0.356563782 + k * (1.781477937 + k * (-1.821255978 + k * 1.330274429))));
      return { them, mine, his, played: [played[me] || 0, played[them] || 0], win: z > 0 ? 1 - tail : tail };
    }

    // 1-for-1 swaps that look even to both: season averages within `gap` points, and shares of team
    // games played within `missed`.
    evenTrades(rosters, me, gap = 1, missed = 0.1) {
      const ok = (pid) => this.player(pid).games >= 5, out = [];
      for (const give of rosters[me]) {
        if (!ok(give)) continue;
        rosters.forEach((r, them) => {
          if (them === me) return;
          for (const get of r) {
            if (ok(get) && Math.abs(this.player(give).average - this.player(get).average) <= gap
                && Math.abs(this.player(give).rate - this.player(get).rate) <= missed)
              out.push({ them, give, get, edge: this.playoff(get).points - this.playoff(give).points });
          }
        });
      }
      return out.sort((x, y) => y.edge - x.edge);
    }

    judge(league, rosters, means, base, me, t, n = 4000) {
      const next = this.swap(rosters, me, t.them, t.give, t.get), m = means.slice();
      m[me] = this.weeklyMeans(next[me]);
      m[t.them] = this.weeklyMeans(next[t.them]);
      const odds = this.titleOdds(league, m, n);
      return { ...t, rosters: next, means: m, odds, gain: odds[me].title - base[me].title, theirGain: odds[t.them].title - base[t.them].title };
    }

    // What really happened with these rosters, from box scores.
    replay(league, rosters) {
      const score = rosters.map((roster) => this.left.map((w, k) => this.d.weeks[w].reduce((sum, day) => {
        const c = [];
        for (const pid of roster) {
          const p = this.player(pid);
          if (p.real[day] !== undefined) c.push({ pid, value: p.monday[k], slots: this.slotsOf(pid) });
        }
        return sum + bestLineup(c, this.d.rules.slots).used.reduce((s, x) => s + this.player(x.pid).real[day], 0);
      }, 0)));
      const wins = league.wins.slice(), pts = league.points.slice();
      for (const [w, a, b] of league.schedule) {
        const x = score[a][w - this.d.cut], y = score[b][w - this.d.cut];
        pts[a] += x; pts[b] += y; wins[x >= y ? a : b]++;
      }
      const order = rosters.map((_, t) => t);
      return { ...this.bracket(order, wins, pts, (t, w) => score[t][w]), score, wins, points: pts };
    }
  }

  const api = { Engine, bestLineup, expectedLineup, playProbability, planSlot };
  if (typeof module !== "undefined") module.exports = api;
  else root.TitleOdds = api;
})(typeof window === "undefined" ? globalThis : window);
