// Turns an ESPN fantasy basketball league into the same shape as the demo data.
// Nothing here sends anything anywhere: one read from ESPN, and the rest happens in this tab.
(function (root) {
  "use strict";

  const API = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/";
  const POS = { 1: "PG", 2: "SG", 3: "SF", 4: "PF", 5: "C" };
  const OTHER = { 4: "offensive rebounds", 5: "defensive rebounds", 9: "fouls", 10: "technical fouls", 18: "three-point attempts", 25: "missed threes", 39: "quadruple doubles", 41: "starts", 42: "games played", 43: "team wins" };
  class Problem extends Error {}

  // "https://fantasy.espn.com/basketball/team?leagueId=123&teamId=4", or just "123"
  function parseLink(text) {
    text = text.trim();
    const id = (text.match(/leagueId=(\d+)/i) || text.match(/^(\d{3,})$/) || [])[1];
    if (/\/(football|baseball|hockey|womens-basketball)\//i.test(text)) throw new Problem("That league is from another sport. This only knows NBA fantasy basketball.");
    if (!id) throw new Problem(/sleeper|yahoo|fantrax|cbssports/i.test(text) ? "Only ESPN leagues for now." : "I can't find a league number in that. Open your league on ESPN and copy the address from the browser.");
    return { id, team: +(text.match(/teamId=(\d+)/i) || [])[1] || null };
  }

  const VIEWS = "?view=mSettings&view=mTeam&view=mRoster&view=mMatchupScore&view=mStatus";
  const url = (id, year) => `${API}${year}/segments/0/leagues/${id}${VIEWS}`;

  // Public leagues only: ESPN answers 401 to everybody else.
  async function read(id, year) {
    let r;
    try { r = await fetch(url(id, year), { credentials: "omit", cache: "no-store" }); } catch (e) { throw new Problem("ESPN did not answer. Check the league number and your connection."); }
    if (r.status === 401 || r.status === 403) return null;
    if (r.status === 404) throw new Problem("ESPN has no league with that number this season.");
    if (!r.ok) throw new Problem(`ESPN answered with an error (${r.status}). Try again in a minute.`);
    return r.json();
  }

  // For private leagues: a bookmark the person clicks while looking at their league on ESPN. There, ESPN
  // knows who they are, so the same read works. It hands the league to this page, tab to tab: the one that
  // opened ESPN, or a new one if nobody did. It never touches the cookie or the password, and drops the
  // members' names before sending.
  function bookmark(home) {
    const file = home.startsWith("file:");
    const code = function (home, origin, to, api, views) {
      const q = new URLSearchParams(location.search), id = q.get("leagueId");
      if (!/(^|\.)espn\.com$/.test(location.hostname) || !id) return alert("Open your fantasy basketball league on ESPN first, then click this again.");
      const now = new Date(), year = q.get("seasonId") || now.getFullYear() + (now.getMonth() > 6 ? 1 : 0), link = location.href;
      const league = fetch(api + year + "/segments/0/leagues/" + id + views, { credentials: "include", cache: "no-store" }).then((r) => r.json());
      let tab = opener, asked = 0;
      addEventListener("message", async (e) => {
        if (!tab || e.source !== tab || !origin.includes(e.origin)) return;
        if (e.data === "title-odds:got" && tab === opener) return close();
        if (e.data !== "title-odds:ready" || asked++) return;
        const l = await league;
        delete l.members;
        tab.postMessage({ titleOdds: 1, link, league: l }, to);
      });
      const other = () => {
        if (asked) return;
        if (to === "*") return alert("Go back to Title Odds and open ESPN with the button there. Then click this again.");
        tab = open(home + "#connect");
      };
      tab ? setTimeout(other, 1500) : other();
    };
    const args = [home, file ? ["null", "file://"] : [new URL(home).origin], file ? "*" : new URL(home).origin, API, VIEWS];
    return "javascript:" + encodeURIComponent(`(${code.toString().replace(/\s*\n\s*/g, " ")})(${args.map((x) => JSON.stringify(x)).join(",")})`);
  }

  // The other end: keep saying hello to the ESPN tab until it hands the league over.
  let waiting = 0;
  function receive(espn, got) {
    const id = ++waiting;
    const heard = (e) => {
      if (id !== waiting || e.source !== espn || !/^https:\/\/([a-z]+\.)*espn\.com$/.test(e.origin) || !e.data || !e.data.titleOdds) return;
      stop();
      espn.postMessage("title-odds:got", "https://fantasy.espn.com");
      got(e.data.link, e.data.league);
    };
    const stop = () => { clearInterval(timer); root.removeEventListener("message", heard); };
    const timer = setInterval(() => {
      if (id !== waiting || espn.closed) return stop();
      espn.postMessage("title-odds:ready", "https://fantasy.espn.com");
    }, 400);
    root.addEventListener("message", heard);
  }

  // ESPN's injury list right now, so a return date that changed this morning is already in.
  async function injuries(now) {
    const r = await fetch("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries", { credentials: "omit" });
    const out = {}, monday = Date.parse(now.monday);
    for (const team of (await r.json()).injuries || []) for (const i of team.injuries || []) {
      const id = ((i.athlete.links || []).map((x) => (x.href || "").match(/\/id\/(\d+)/)).find(Boolean) || [])[1], d = i.details || {};
      if (!id) continue;
      const back = i.status === "Out" && d.returnDate ? Math.round((Date.parse(d.returnDate.slice(0, 10)) - monday) / 864e5) : 0;
      out[id] = { status: i.status, what: [d.side, d.type].filter((x) => x && x !== "Not Specified").join(" ").toLowerCase(), back: back >= now.day ? back : 0, resting: d.type === "Rest", updated: i.date };
    }
    return out;
  }

  async function news() {
    const r = await fetch("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/news?limit=100", { credentials: "omit" });
    return ((await r.json()).articles || []).filter((a) => a.headline && a.links && a.links.web).map((a) => ({
      title: a.headline, when: a.published, kind: a.type, href: a.links.web.href.replace(/^http:/, "https:"),
      players: (a.categories || []).filter((c) => c.type === "athlete" && c.athleteId).map((c) => String(c.athleteId)),
      image: ((a.images || []).find((i) => /espncdn/.test(i.url || "") && !/stitcher/.test(i.url)) || {}).url || null }));
  }

  function parsePaste(text) {
    const a = text.indexOf("{"), b = text.lastIndexOf("}");
    let league;
    try { league = JSON.parse(text.slice(a, b + 1)); } catch (e) { throw new Problem("That is not all of it. In the small window, select everything, copy it and come back."); }
    return check(league);
  }

  function check(league) {
    if (Array.isArray(league.messages)) throw new Problem("ESPN did not show you that league. Sign in at espn.com in this browser and open the small window again.");
    if (!league.settings || !league.teams || !league.schedule) throw new Problem("Part of the league is missing. Open the small window from here and copy all of it.");
    return league;
  }

  function convert(l, now, at = Date.now()) {
    const s = l.settings, cal = s.scheduleSettings, st = l.status;
    if (l.seasonId !== now.year) throw new Problem(`That league is from another season. I only have ${now.season}.`);
    if (s.scoringSettings.scoringType !== "H2H_POINTS") throw new Problem("Your league counts categories or total points. This only works for head-to-head points leagues.");
    if (!l.teams.every((t) => t.roster && t.roster.entries.length)) throw new Problem("The rosters are empty. Come back after the draft.");
    const current = st.currentMatchupPeriod, lastRegular = cal.matchupPeriodCount;
    if (current > lastRegular) throw new Problem("Your playoffs have started. I can only forecast a league during its regular season.");

    // One entry per regular matchup, then every playoff week on its own.
    const weeks = [], rounds = [];
    for (const p of Object.keys(cal.matchupPeriods).map(Number).sort((a, b) => a - b)) {
      const days = cal.matchupPeriods[p].map((w) => now.weeks[w - 1]);
      if (days.some((d) => !d)) throw new Problem("Your league's calendar runs past the NBA season I know.");
      if (p <= lastRegular) weeks.push(days.flat());
      else rounds.push(days.map((d) => weeks.push(d) - 1));
    }
    const P = cal.playoffTeamCount;
    if (!rounds.length || rounds.length !== Math.ceil(Math.log2(P))) throw new Problem("I don't know your league's playoff format yet.");

    const cut = current - 1, today = l.scoringPeriodId + now.shift;
    // On Monday morning ESPN can take a while to close the week before.
    if (today < weeks[cut][0] || today > weeks[cut].at(-1) + 2) throw new Problem("Your league's weeks don't match ESPN's usual calendar, so I can't read it yet.");
    const index = new Map(l.teams.map((t, i) => [t.id, i])), T = l.teams.length;
    const scoreOf = (side) => side.pointsByScoringPeriod || {};
    const games = l.schedule.filter((m) => m.home && m.away && m.matchupPeriodId <= lastRegular);
    const week = games.filter((m) => m.matchupPeriodId === current);
    // Today still counts for the teams whose game has not started. now.tips has the starting times; a file
    // without them falls back on the old rule: once anybody has points today, today is over for everybody.
    const started = week.some((m) => [m.home, m.away].some((x) => scoreOf(x)[l.scoringPeriodId] > 0));
    const tip = (id) => now.tips && now.tips[id] && now.tips[id][today];
    const playing = Object.keys(now.nba).filter((id) => now.nba[id].includes(today));
    const known = playing.length > 0 && playing.every((id) => tip(id) != null);
    const over = (id) => (known ? tip(id) * 1000 <= at : started);
    const from = playing.some((id) => !over(id)) ? today : today + 1;
    const played = Array(T).fill(0), beaten = l.teams.map(() => Array(T).fill(0));
    for (const m of week) for (const x of [m.home, m.away])
      for (const [d, v] of Object.entries(scoreOf(x))) if (+d + now.shift <= today) played[index.get(x.teamId)] += v;
    for (const m of games) {
      const h = index.get(m.home.teamId), a = index.get(m.away.teamId);
      if (m.winner === "HOME") beaten[h][a]++;
      if (m.winner === "AWAY") beaten[a][h]++;
    }

    const weight = {}, missing = [];
    for (const i of s.scoringSettings.scoringItems) {
      if (!i.points) continue;
      if (now.stats.includes(i.statId)) weight[i.statId] = i.points;
      else missing.push(OTHER[i.statId] || "a stat I don't know");
    }
    const value = (box) => box && now.stats.reduce((sum, id, k) => sum + (weight[id] || 0) * box[k], 0);

    const players = {}, rosters = l.teams.map((t) => t.roster.entries.map((e) => {
      const pid = String(e.playerId), p = e.playerPoolEntry.player, n = now.players[pid];
      players[pid] = { id: pid, name: p.fullName, pos: POS[p.defaultPositionId] || "F", team: now.abbrev[p.proTeamId] || "FA",
        slots: new Set(p.eligibleSlots.map(String)), mean: n ? value(n.mean) : 0, average: n ? value(n.average) : null,
        games: n ? n.games : 0, rate: n ? n.rate : 0, streak: n ? n.streak : 99 };
      if (n && n.chance) players[pid].chance = n.chance;
      if (n && n.well) players[pid].well = n.well;
      if (n && n.back) players[pid].back = n.back;
      if (n && n.resting) players[pid].resting = true;
      if (n && n.mates) players[pid].mates = n.mates;
      if (n && n.regular) players[pid].regular = true;
      if (n && n.recent) players[pid].recent = value(n.recent);
      players[pid].out = p.injuryStatus === "OUT";
      // ESPN's word on him right now, which is newer than this morning's file.
      players[pid].listed = !!p.injuryStatus && p.injuryStatus !== "ACTIVE";
      players[pid].doubt = p.injuryStatus === "DAY_TO_DAY";
      if (e.lineupSlotId === 13) players[pid].ir = true;       // in an injured-reserve place
      return pid;
    }));
    const counts = Object.entries(s.rosterSettings.lineupSlotCounts);
    const slots = counts.flatMap(([slot, n]) => (+slot < 12 ? Array(n).fill(slot) : []));
    const reserve = counts.reduce((sum, [slot, n]) => sum + (+slot === 13 ? n : 0), 0), rosterSize = counts.reduce((sum, [, n]) => sum + n, 0) - reserve;
    // Public NBA projections for players not on a roster. Their league waiver status
    // is not in this response, so the pickup planner asks the user to confirm dates.
    const freeAgents = [];
    for (const [pid, n] of Object.entries(now.players)) {
      if (players[pid] || !n.team || !n.slots || n.games < 3 || !Object.values(now.abbrev).includes(n.team)) continue;
      players[pid] = { id: pid, name: n.name, pos: n.pos || "F", team: n.team,
        slots: new Set(n.slots.map(String)), mean: value(n.mean), average: value(n.average),
        games: n.games, rate: n.rate, streak: n.streak };
      for (const key of ["chance", "well", "back", "mates", "regular", "doubt", "listed", "resting"]) if (n[key] !== undefined) players[pid][key] = n[key];
      if (n.recent) players[pid].recent = value(n.recent);
      freeAgents.push(pid);
    }
    const nba = {}, matchup = {};
    for (const id in now.nba) {
      nba[now.abbrev[id]] = now.nba[id].filter((d) => d >= from && !(d === today && over(id)) && d <= weeks[weeks.length - 1].at(-1));
      if (now.matchup) matchup[now.abbrev[id]] = Object.fromEntries(now.nba[id].map((d, i) => [d, now.matchup[id][i]]));
    }

    const record = l.teams.map((t) => t.record.overall), deadline = s.tradeSettings && s.tradeSettings.deadlineDate;
    return {
      live: true, title: s.name, season: now.season, monday: now.monday, cut, first: now.day, from, today,
      names: l.teams.map((t) => (t.name || t.abbrev || `Team ${t.id}`).trim()), teamIds: l.teams.map((t) => t.id),
      weeks, rounds, playoffWeeks: rounds.flat(), params: now.params, eligible: {},
      rules: { slots, rosterSize, reserve, playoffTeams: P, roundWeeks: rounds[0].length, reseed: !!cal.playoffReseed },
      nba, matchup, players, freeAgents, missing, secondNights: now.secondNights, nbaRecord: now.nbaRecord, nbaEnd: now.nbaEnd, noTrades: !!deadline && deadline < Date.parse(now.date), divisions: cal.divisions.length,
      leagues: [{
        rosters, played, wins: record.map((r) => r.wins + r.ties / 2), points: record.map((r) => r.pointsFor),
        records: record.map((r) => `${r.wins}–${r.losses}${r.ties ? "–" + r.ties : ""}`),
        beaten: cal.playoffSeedingRule === "H2H_RECORD" ? beaten : null,
        schedule: games.filter((m) => m.matchupPeriodId >= current).map((m) => [m.matchupPeriodId - 1, index.get(m.home.teamId), index.get(m.away.teamId)]),
      }],
    };
  }

  const api = { parseLink, parsePaste, check, read, convert, url, bookmark, receive, injuries, news, Problem };
  if (typeof module !== "undefined") module.exports = api;
  else root.Espn = api;
})(typeof window === "undefined" ? globalThis : window);
