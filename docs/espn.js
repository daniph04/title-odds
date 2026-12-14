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
  // knows who they are, so the same read works. It opens this page and hands the league over, tab to tab.
  // It never touches the cookie or the password, and drops the members' names before sending.
  function bookmark(home) {
    const origin = home.startsWith("file:") ? "*" : new URL(home).origin;
    const code = function (home, origin, api, views) {
      const q = new URLSearchParams(location.search), id = q.get("leagueId");
      if (!/(^|\.)espn\.com$/.test(location.hostname) || !id) return alert("Open your fantasy basketball league on ESPN first, then click this again.");
      const now = new Date(), year = q.get("seasonId") || now.getFullYear() + (now.getMonth() > 6 ? 1 : 0);
      const tab = open(home + "#connect"), link = location.href;
      const league = fetch(api + year + "/segments/0/leagues/" + id + views, { credentials: "include", cache: "no-store" }).then((r) => r.json());
      addEventListener("message", async (e) => {
        if (e.source !== tab || e.data !== "title-odds:ready") return;
        const l = await league;
        delete l.members;
        tab.postMessage({ titleOdds: 1, link, league: l }, origin);
      });
    };
    return "javascript:" + encodeURIComponent(`(${code.toString().replace(/\s*\n\s*/g, " ")})(${[home, origin, API, VIEWS].map((x) => JSON.stringify(x)).join(",")})`);
  }

  // The other end: say hello to the tab that opened this one until the league arrives.
  function receive(got) {
    if (!root.opener) return;
    let timer = 0;
    root.addEventListener("message", (e) => {
      if (e.source !== root.opener || !/^https:\/\/([a-z]+\.)*espn\.com$/.test(e.origin) || !e.data || !e.data.titleOdds || !timer) return;
      clearInterval(timer);
      timer = 0;
      got(e.data.link, e.data.league);
    });
    let tries = 0;
    timer = setInterval(() => { root.opener && ++tries < 100 ? root.opener.postMessage("title-odds:ready", "*") : clearInterval(timer); }, 300);
  }

  // ESPN's injury list right now, so a return date that changed this morning is already in.
  async function injuries(now) {
    const r = await fetch("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries", { credentials: "omit" });
    const out = {}, monday = Date.parse(now.monday);
    for (const team of (await r.json()).injuries || []) for (const i of team.injuries || []) {
      const id = ((i.athlete.links || []).map((x) => (x.href || "").match(/\/id\/(\d+)/)).find(Boolean) || [])[1], d = i.details || {};
      if (!id) continue;
      const back = i.status === "Out" && d.returnDate ? Math.round((Date.parse(d.returnDate.slice(0, 10)) - monday) / 864e5) : 0;
      out[id] = { status: i.status, what: [d.side, d.type].filter((x) => x && x !== "Not Specified").join(" ").toLowerCase(), back: back > now.day ? back : 0, updated: i.date };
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
    try { league = JSON.parse(text.slice(a, b + 1)); } catch (e) { throw new Problem("That is not the whole page. Open it again, select everything, copy it and paste it here."); }
    return check(league);
  }

  function check(league) {
    if (Array.isArray(league.messages)) throw new Problem("ESPN did not show you that league. Sign in to ESPN in this browser, open the page again and copy it.");
    if (!league.settings || !league.teams || !league.schedule) throw new Problem("Part of the league is missing. Open the page from the link here, then copy all of it.");
    return league;
  }

  function convert(l, now) {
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
    // Once anybody has points today, today counts as played.
    const started = week.some((m) => [m.home, m.away].some((x) => scoreOf(x)[l.scoringPeriodId] > 0));
    const from = started ? today + 1 : today;
    const played = Array(T).fill(0), beaten = l.teams.map(() => Array(T).fill(0));
    for (const m of week) for (const x of [m.home, m.away])
      for (const [d, v] of Object.entries(scoreOf(x))) if (+d + now.shift < from) played[index.get(x.teamId)] += v;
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
      if (n && n.back) players[pid].back = n.back;
      players[pid].out = p.injuryStatus === "OUT";
      return pid;
    }));
    const slots = Object.entries(s.rosterSettings.lineupSlotCounts).flatMap(([slot, n]) => (+slot < 12 ? Array(n).fill(slot) : []));
    const nba = {};
    for (const id in now.nba) nba[now.abbrev[id]] = now.nba[id].filter((d) => d >= from && d <= weeks[weeks.length - 1].at(-1));

    const record = l.teams.map((t) => t.record.overall), deadline = s.tradeSettings && s.tradeSettings.deadlineDate;
    return {
      live: true, title: s.name, season: now.season, monday: now.monday, cut, first: now.day, from, today,
      names: l.teams.map((t) => (t.name || t.abbrev || `Team ${t.id}`).trim()), teamIds: l.teams.map((t) => t.id),
      weeks, rounds, playoffWeeks: rounds.flat(), params: now.params, eligible: {},
      rules: { slots, playoffTeams: P, roundWeeks: rounds[0].length, reseed: !!cal.playoffReseed },
      nba, players, missing, noTrades: !!deadline && deadline < Date.parse(now.date), divisions: cal.divisions.length,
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
