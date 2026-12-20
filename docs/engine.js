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
      const p = this.player(pid);
      if (p.back) {
        if (day < p.back) return 0;                             // on the injury list with a return date
        // From that date he is a player who just came back, not one still out: they play almost like healthy
        // players (research/returns.py). The share he played before this absence, not counting it.
        const before = p.games && p.rate ? Math.min(1, p.games / Math.max(p.games, p.games / p.rate - p.streak)) : 0.85;
        return Math.min(0.97, Math.max(0.02, (this.d.params.returned || 1) * playProbability(day - p.back, 0, before, this.d.params)));
      }
      const ahead = Math.max(0, day - this.first);
      if (p.chance) return this.rested(p.chance[Math.min(p.chance.length - 1, Math.floor(ahead / 14))], p.team, day);      // learned, by fortnight
      return playProbability(ahead, p.streak, p.rate, this.d.params);
    }

    // The learned chance, moved for rest (research/availability.py, checked on 2023-24 by research/holdout.py):
    // a little for every game, more on the second night of a back-to-back, and much more in the last five weeks
    // of the season for a team that is losing. Same as rested() in title_odds/model.py.
    rested(c, team, day) {
      const r = this.d.params.rest;
      if (!r || this.d.nbaEnd == null || !(c > 0 && c < 1)) return c;       // a league from before this change
      let x = Math.log(c / (1 - c)) + r.every_game;
      if (this.d.secondNights && (this.d.secondNights[team] || []).includes(day)) x += r.second_night;
      const w = this.d.nbaRecord && this.d.nbaRecord[team];
      if (w && w[1] >= r.games && w[0] / w[1] < r.losing && this.d.nbaEnd != null && day > this.d.nbaEnd - r.late_days) x += r.late_losing;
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
        const p = this.player(pid), v = {};
        for (const day of this.d.nba[p.team] || []) if (day >= this.from) v[day] = p.mean * this.lift(pid, day) * this.chance(pid, day);
        this.memo[pid] = v;
      }
      return this.memo[pid];
    }

    playoff(pid) {
      const p = this.player(pid), days = (this.d.nba[p.team] || []).filter((d) => this.playoffDays.has(d));
      const v = this.values(pid);
      return { games: days.length, points: days.reduce((s, d) => s + v[d], 0),
               chance: days.length ? days.reduce((s, d) => s + this.chance(pid, d), 0) / days.length : 0 };
    }

    weeklyMeans(roster) {
      return this.left.map((w) => this.d.weeks[w].reduce((sum, day) => {
        const c = [];
        for (const pid of roster) {
          const v = this.values(pid)[day];
          if (v !== undefined) c.push({ pid, value: v, slots: this.slotsOf(pid) });
        }
        return sum + bestLineup(c, this.d.rules.slots).total;
      }, 0));
    }

    pickupGains(roster, drop, candidates) {
      if (!roster.includes(drop)) throw new Error("Choose a player on your roster.");
      const days = this.d.weeks[this.d.cut].filter((d) => d >= this.from), base = roster.filter((p) => p !== drop);
      const score = (r, day) => bestLineup(r.map((pid) => ({ pid, value: this.values(pid)[day] || 0, slots: this.slotsOf(pid) })), this.d.rules.slots).total;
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

  const api = { Engine, bestLineup, playProbability, planSlot };
  if (typeof module !== "undefined") module.exports = api;
  else root.TitleOdds = api;
})(typeof window === "undefined" ? globalThis : window);
