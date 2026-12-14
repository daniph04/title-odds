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

  class Engine {
    constructor(demo) {
      this.d = demo;
      this.first = demo.weeks[demo.cut][0];
      this.left = demo.weeks.map((_, w) => w).slice(demo.cut);
      this.slots = {};
      for (const p in demo.eligible) this.slots[p] = new Set(demo.eligible[p]);
      this.memo = {};
      this.playoffDays = new Set(demo.playoffWeeks.flatMap((w) => demo.weeks[w]));
    }

    player(pid) { return this.d.players[pid]; }
    slotsOf(pid) { return this.slots[this.player(pid).pos] || this.slots.F; }
    chance(pid, day) {
      const p = this.player(pid);
      return playProbability(day - this.first, p.streak, p.rate, this.d.params);
    }

    // Expected points for every game left on his team's schedule: {day: points}
    values(pid) {
      if (!this.memo[pid]) {
        const p = this.player(pid), v = {};
        for (const day of this.d.nba[p.team]) v[day] = p.mean * this.chance(pid, day);
        this.memo[pid] = v;
      }
      return this.memo[pid];
    }

    playoff(pid) {
      const p = this.player(pid), days = this.d.nba[p.team].filter((d) => this.playoffDays.has(d));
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
      const order = [...Array(T).keys()];
      for (let k = 0; k < n; k++) {
        for (let t = 0; t < T; t++) {
          let level = 1 + start * gauss();
          for (let w = 0; w < W; w++) {
            level += drift * gauss();
            score[t * W + w] = means[t][w] * (level + week * gauss());
          }
        }
        for (let t = 0; t < T; t++) { wins[t] = league.wins[t]; pts[t] = league.points[t]; }
        for (const [w, a, b] of reg) {
          const x = score[a * W + w], y = score[b * W + w];
          pts[a] += x; pts[b] += y; wins[x > y ? a : b]++;
        }
        const r = this.bracket(order, wins, pts, (t, w) => score[t * W + w]);
        for (const t of r.top) out[t].playoffs++;
        for (const t of r.finalists) out[t].final++;
        out[r.champion].title++;
      }
      for (const o of out) for (const key in o) o[key] /= n;
      return out;
    }

    bracket(order, wins, pts, score) {
      order.sort((a, b) => wins[b] - wins[a] || pts[b] - pts[a]);
      const { playoffTeams, roundWeeks } = this.d.rules, top = order.slice(0, playoffTeams);
      const pw = this.d.playoffWeeks.map((w) => w - this.d.cut);
      const rounds = [pw.slice(0, roundWeeks), pw.slice(roundWeeks)];
      const sum = (t, ws) => ws.reduce((s, w) => s + score(t, w), 0);
      const beat = (a, b, ws) => (sum(a, ws) >= sum(b, ws) ? a : b);
      let a = beat(top[0], top[3], rounds[0]), b = beat(top[1], top[2], rounds[0]);
      const finalists = [a, b];
      if (top.indexOf(a) > top.indexOf(b)) [a, b] = [b, a];
      return { champion: beat(a, b, rounds[1]), finalists, top };
    }

    swap(rosters, me, them, give, get) {
      const r = rosters.slice();
      r[me] = r[me].map((p) => (p === give ? get : p));
      r[them] = r[them].map((p) => (p === get ? give : p));
      return r;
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
      return { ...t, rosters: next, means: m, odds, gain: odds[me].title - base[me].title };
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

  const api = { Engine, bestLineup, playProbability };
  if (typeof module !== "undefined") module.exports = api;
  else root.TitleOdds = api;
})(typeof window === "undefined" ? globalThis : window);
