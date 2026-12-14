(function () {
  "use strict";
  const { el, card, bars, lines, calibration, table } = Charts;
  const DEMO = window.DEMO, B = window.BACKTEST;
  let D = DEMO, E = new TitleOdds.Engine(D);
  const $ = (id) => document.getElementById(id);
  const ACCENT = "var(--accent)", SECOND = "var(--second)", MUTE = "var(--mute)";
  const N = 4000;

  const pct = (x) => (x > 0 && x < 0.01 ? "<1%" : Math.round(x * 100) + "%");
  const pts = (x) => (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x * 100).toFixed(1);
  const one = (x) => x.toFixed(1);
  const ordinal = (n) => n + (["th", "st", "nd", "rd"][(n % 100 >> 3) ^ 1 && n % 10] || "th");
  const date = (day) => {
    const d = new Date(D.monday + "T12:00:00Z");
    d.setUTCDate(d.getUTCDate() + day);
    return d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
  };
  const bold = (text) => text.split("**").map((t, i) => (i % 2 ? el("strong", {}, t) : t));
  const say = (text) => el("p", { class: "say" }, bold(text));
  const plain = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9' -]/g, " ").replace(/\s+/g, " ").trim();

  const S = { league: 0, team: 0 };
  let L, rosters, means, odds, ms, moves;

  function solve() {
    const t = performance.now();
    means = rosters.map((r) => E.weeklyMeans(r));
    odds = E.titleOdds(L, means, N);
    ms = performance.now() - t;
  }
  // data is the demo or a connected league. Both have the same shape.
  function open(data, league, team) {
    if (data !== D) { D = data; E = new TitleOdds.Engine(D); index = names(); }
    S.team = team;
    load(league);
  }
  function load(league) {
    $("main").classList.remove("connecting");
    $("connect").hidden = true;
    S.league = league;
    L = D.leagues[league];
    rosters = L.rosters.map((r) => r.slice());
    moves = [];
    solve();
    clearThread();
    paint();
  }
  const name = (t) => D.names[t];
  const record = (t) => (L.records ? L.records[t] : `${L.wins[t]}–${D.cut - L.wins[t]}`);
  const truth = () => (D.live ? null : btn("What really happened?", () => ask("What really happened?")));
  const who = (pid) => D.players[pid];
  const teamOf = (pid) => rosters.findIndex((r) => r.includes(pid));
  const standing = () => rosters.map((_, t) => t).sort((a, b) => L.wins[b] - L.wins[a] || L.points[b] - L.points[a]);

  // ---------- thread ----------
  function clearThread() { $("thread").replaceChildren(); $("main").classList.add("idle"); $("home").hidden = false; }
  function reply(question, nodes) {
    $("main").classList.remove("idle");
    $("home").hidden = true;
    const turn = el("article", { class: "turn" }, el("div", { class: "you" }, question), nodes);
    $("thread").append(turn);
    requestAnimationFrame(() => { $("scroll").scrollTop = turn.offsetTop - $("scroll").offsetTop - 8; });
  }
  const ran = (text) => {
    const n = el("div", { class: "ran" });
    n.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.500l4.500 4.500L19 7.500"/></svg>';
    n.append(text);
    return n;
  };
  const btn = (text, go, main) => el("button", { class: "btn" + (main ? " main-act" : ""), type: "button", onclick: go }, text);
  const acts = (...b) => el("div", { class: "acts" }, b);

  // ---------- answers ----------
  function oddsCard(now, before) {
    const order = now.map((_, t) => t).sort((a, b) => now[b].title - now[a].title);
    return card("Title odds", `${date(E.first)}, ${D.live ? `week ${D.cut + 1}` : `after ${D.cut} weeks`}. ${rosters.length} teams, top ${D.rules.playoffTeams} make the playoffs.`, null,
      bars(order.map((t) => ({
        name: name(t), note: record(t), value: now[t].title, text: pct(now[t].title),
        color: t === S.team ? ACCENT : MUTE, on: t === S.team,
        tip: [[pct(now[t].title), "win the title"], [pct(now[t].final), "reach the final"], [pct(now[t].playoffs), "make the playoffs"]],
      }))),
      () => table(["Team", "Record", "Playoffs", "Final", "Title"], order.map((t) => [name(t), record(t), pct(now[t].playoffs), pct(now[t].final), pct(now[t].title)]), order.indexOf(S.team)));
  }

  function askOdds(q) {
    const order = odds.map((_, t) => t).sort((a, b) => odds[b].title - odds[a].title);
    const me = S.team, rank = order.indexOf(me) + 1, top = order[0], place = standing().indexOf(me) + 1;
    const lead = me === top
      ? `**You are the favourite, and that still only means ${pct(odds[me].title)}.** ${name(order[1])} are next with ${pct(odds[order[1]].title)}.`
      : `**You win the title ${pct(odds[me].title)} of the time, ${ordinal(rank)} of ${order.length}.** ${name(top)} are the favourites with ${pct(odds[top].title)}.`;
    const why = place === rank ? "" : place < rank
      ? ` You sit ${ordinal(place)} in the table, but your roster looks weaker from here than your record does.`
      : ` You sit only ${ordinal(place)} in the table, but your roster is better than that.`;
    reply(q, [ran(`Played the rest of the season ${N.toLocaleString("en-US")} times in ${Math.round(ms)} ms`), say(lead + why), oddsCard(odds),
      acts(btn("Find me a trade", () => ask("Find me a trade"), true), truth())]);
  }

  function tradeNodes(r) {
    const a = who(r.give), b = who(r.get), pa = E.playoff(r.give), pb = E.playoff(r.get);
    const row = (x, label, y, fmt, more = true) => {
      const best = x === y || x == null || y == null ? 0 : (x > y) === more ? 1 : 2;
      const c = (v, i) => el("span", { class: best === i ? "best" : "" }, v == null ? "n/a" : fmt(v));
      return [c(x, 1), label, c(y, 2)];
    };
    const arrow = el("span", {});
    arrow.innerHTML = '<svg viewBox="0 0 24 24" aria-label="for"><path d="M4 9h14l-4-4M20 15H6l4 4"/></svg>';
    const duel = el("section", { class: "card" },
      el("div", { class: "versus" }, el("div", { class: "p" }, el("b", {}, a.name), el("small", {}, `${a.pos}, ${a.team}. Yours`)), arrow,
        el("div", { class: "p" }, el("b", {}, b.name), el("small", {}, `${b.pos}, ${b.team}. ${name(r.them)}`))),
      el("table", { class: "duel" }, el("tbody", {}, [
        row(a.average, "Season average", b.average, one), row(a.rate, "Team games played", b.rate, pct), row(a.mean, "Projected per game", b.mean, one),
        row(pa.games, "Playoff games", pb.games, String), row(pa.chance, "Chance to play each one", pb.chance, pct),
        row(pa.points, "Expected playoff points", pb.points, (v) => Math.round(v).toString()),
      ].map((cells) => el("tr", {}, cells.map((c) => el("td", {}, c)))))));
    const list = [S.team, r.them, ...odds.map((_, t) => t).filter((t) => t !== S.team && t !== r.them).sort((x, y) => odds[y].title - odds[x].title).slice(0, 2)];
    const top = Math.max(...list.flatMap((t) => [odds[t].title, r.odds[t].title]));
    const move = card("Title odds, before and after", "You, your trade partner and the two strongest rivals.",
      [["Before", MUTE], ["After", ACCENT]],
      bars(list.flatMap((t, i) => [...(i ? [null] : []),
        { name: name(t), value: odds[t].title, text: pct(odds[t].title), color: MUTE, tip: [[pct(odds[t].title), "before", MUTE], [pct(r.odds[t].title), "after", ACCENT]] },
        { name: "", value: r.odds[t].title, text: pct(r.odds[t].title), color: ACCENT, on: true, tip: [[pct(odds[t].title), "before", MUTE], [pct(r.odds[t].title), "after", ACCENT]] }]), top),
      () => table(["Team", "Before", "After", "Change"], odds.map((_, t) => t).sort((x, y) => r.odds[y].title - r.odds[x].title).map((t) => [name(t), pct(odds[t].title), pct(r.odds[t].title), pts(r.odds[t].title - odds[t].title)])));
    const make = btn(D.live ? "Pretend it happened" : "Make this trade", () => {
      rosters = r.rosters; moves.push([r.give, r.get]); solve();
      ask("Who wins now?");
    }, true);
    return [duel, move, acts(make, truth())];
  }
  const tradeName = (r) => `Trade ${who(r.give).name} for ${who(r.get).name}`;

  function verdict(r) {
    const g = r.gain, a = who(r.give), b = who(r.get), gap = a.average != null && b.average != null ? b.average - a.average : 0;
    const now = odds[S.team].title, next = r.odds[S.team].title;
    let t = Math.abs(g) < 0.008 ? `**It barely matters: ${pct(now)} before, ${pct(next)} after.** A change this small is inside the simulator's own noise.`
      : g > 0 ? `**Take it. Your title odds go from ${pct(now)} to ${pct(next)}.**` : `**No. Your title odds drop from ${pct(now)} to ${pct(next)}.**`;
    const pa = E.playoff(r.give), pb = E.playoff(r.get);
    if (Math.abs(g) >= 0.008) {
      const why = [];
      if (b.mean - a.mean > 1.5) why.push(`${b.name} projects ${one(b.mean - a.mean)} points a game better`);
      if (b.mean - a.mean < -1.5) why.push(`${b.name} projects ${one(a.mean - b.mean)} points a game worse`);
      if (pb.chance - pa.chance > 0.04) why.push("is more likely to be on the court in the playoffs");
      if (pb.chance - pa.chance < -0.04) why.push("is less likely to be on the court in the playoffs");
      if (pb.games !== pa.games) why.push(`has ${Math.abs(pb.games - pa.games)} ${pb.games > pa.games ? "more" : "fewer"} playoff game${Math.abs(pb.games - pa.games) > 1 ? "s" : ""}`);
      if (why.length) { if (!why[0].startsWith(b.name)) why[0] = `${b.name} ${why[0]}`; t += ` ${why.length > 1 ? why.slice(0, -1).join(", ") + " and " + why[why.length - 1] : why[0]}.`; }
    }
    for (const p of [b, a]) if (p.out || p.back) t += ` ${p.name} is hurt${p.back ? ` and should be back around ${date(p.back)}` : " and ESPN gives no return date, so check the news first"}.`;
    if (gap > 2) t += ` But his season average is ${one(gap)} higher than your player's, so ${name(r.them)} would be wrong to say yes.`;
    return t;
  }

  function judge(q, t, intro, extra) {
    const t0 = performance.now(), r = E.judge(L, rosters, means, odds, S.team, t, N);
    reply(q, [ran(`Played it out ${N.toLocaleString("en-US")} times with the trade in ${Math.round(performance.now() - t0)} ms`), say((intro || "") + verdict(r)), ...tradeNodes(r), extra || null].filter(Boolean));
  }

  function askBest(q) {
    if (D.noTrades) return reply(q, [say("**Your league's trade deadline has passed.** You can still type a trade to see what it would have done.")]);
    const t0 = performance.now(), all = E.evenTrades(rosters, S.team), short = all.slice(0, 8);
    const done = short.map((t) => E.judge(L, rosters, means, odds, S.team, t, N)).sort((a, b) => b.gain - a.gain);
    const log = ran(`Compared ${all.length} even trades and simulated the best ${short.length} in ${Math.round(performance.now() - t0)} ms`);
    if (!done.length || done[0].gain < 0.008) return reply(q, [log, say("**Stay put.** Among trades that look even to both sides, none of them moves your title odds by more than noise.")]);
    const r = done[0], used = new Set([r.give + r.get]);
    const more = done.slice(1).filter((x) => x.gain > 0.008 && !used.has(x.give + x.get)).slice(0, 3);
    reply(q, [log, say(`**${tradeName(r)}.** ${verdict(r).replace("**Take it. ", "**")} On paper it is even: ${one(who(r.give).average)} against ${one(who(r.get).average)} a game this season, with a similar share of games played.`), ...tradeNodes(r),
      more.length ? card("Also worth a look", "Gain in your title odds, in points.", null, table(["Trade", "With", "Gain"], more.map((x) => [
        el("button", { type: "button", onclick: () => ask(tradeName(x)) }, tradeName(x)), name(x.them), pts(x.gain)]))) : null].filter(Boolean));
  }

  function askTruth(q) {
    if (D.live) return reply(q, [say("**Nobody knows yet.** Your season is still being played. The examples are finished seasons, so there you can check the forecast against the real champion.")]);
    const real = E.replay(L, rosters), me = S.team, base = moves.length ? E.replay(L, L.rosters) : null;
    const champ = real.champion, said = odds[champ].title, rank = odds.map((_, t) => t).sort((a, b) => odds[b].title - odds[a].title).indexOf(champ) + 1;
    let t = champ === me ? "**You won the title.** " : `**${name(champ)} won the title.** `;
    t += champ === me ? `The forecast gave you ${pct(said)}. ` : `The forecast gave them ${pct(said)}, ${ordinal(rank)} of ${odds.length}. `;
    if (champ !== me) t += real.finalists.includes(me) ? "You lost the final." : real.top.includes(me) ? "You made the playoffs and lost the semifinal." : "You missed the playoffs.";
    const po = (r) => D.playoffWeeks.reduce((s, w) => s + r.score[me][w - D.cut], 0);
    if (base) t += ` With your trade${moves.length > 1 ? "s" : ""} you scored ${Math.round(po(real)).toLocaleString("en-US")} points over the playoff weeks, against ${Math.round(po(base)).toLocaleString("en-US")} without.`;
    const nodes = [ran("Replayed with the real box scores, best legal lineup every day"), say(t)];
    if (!base) {
      const x = L.path.map((_, i) => date(D.weeks[D.cut + i][0])), rows = L.path, top = Math.max(...rows.flat());
      const special = [...new Set([me, champ])];
      nodes.push(card("Title odds, week by week", "Every Monday the model saw one more week of games.", null,
        lines({ x, height: 280, min: 0, max: Math.max(.4, Math.ceil(top * 10) / 10), yTicks: [0, .2, .4, .6, .8].filter((v) => v <= Math.max(.4, Math.ceil(top * 10) / 10)), yText: pct, text: pct, right: 118, xLabel: (d) => "Monday " + d,
          alt: "Title odds of every team from December to March",
          series: [...rows[0].map((_, t2) => t2).filter((t2) => !special.includes(t2)).map((t2) => ({ name: name(t2), color: MUTE, thin: true, values: rows.map((r) => r[t2]) })),
            ...special.map((t2) => ({ name: name(t2), label: name(t2), color: t2 === me ? ACCENT : SECOND, on: t2 === me, values: rows.map((r) => r[t2]) }))] }),
        () => table(["Team", ...x], rows[0].map((_, t2) => [name(t2), ...rows.map((r) => pct(r[t2]))]), me)));
    }
    nodes.push(say("One season proves nothing either way. That is what the track record is for."), acts(btn("Can I trust this?", () => ask("Can I trust this?"), true), btn("Find me a trade", () => ask("Find me a trade"))));
    reply(q, nodes);
  }

  function askPlayer(q, pid) {
    const p = who(pid), t = teamOf(pid), f = E.playoff(pid), v = Object.entries(E.values(pid)).map(([d, x]) => [+d, x]);
    const weeks = E.left.map((w) => ({ w, g: v.filter(([d]) => D.weeks[w].includes(d)) }));
    const health = p.back ? `is out until about ${date(p.back)}` : p.out ? "is listed as out by ESPN" : !p.games ? "has not played yet" : p.streak === 0 ? "played in his team's last game" : `has missed his team's last ${p.streak} game${p.streak > 1 ? "s" : ""}`;
    const owner = t === S.team ? "your roster" : t < 0 ? "nobody's roster" : name(t);
    reply(q, [say(`**${p.name} projects at ${one(p.mean)} points a game.** He is on ${owner}, averages ${p.average == null ? "n/a" : one(p.average)} this season and ${health}. In the playoff weeks he has ${f.games} games and about a ${pct(f.chance)} chance to play each one.`),
      card("Expected points by fantasy week", "Games on the schedule times the chance he plays them.", null,
        lines({ x: weeks.map((k) => date(D.weeks[k.w][0])), min: 0, max: Math.ceil(Math.max(...weeks.map((k) => k.g.reduce((s, g) => s + g[1], 0))) / 50) * 50, yTicks: [0, 50, 100, 150, 200].filter((y) => y <= Math.ceil(Math.max(...weeks.map((k) => k.g.reduce((s, g) => s + g[1], 0))) / 50) * 50),
          yText: String, text: (n) => Math.round(n) + " points", xLabel: (d) => "Week of " + d, alt: `Expected points each week for ${p.name}`,
          series: [{ name: p.name, color: ACCENT, values: weeks.map((k) => k.g.reduce((s, g) => s + g[1], 0)) }] }),
        () => table(["Week of", "Games", "Expected points"], weeks.map((k) => [date(D.weeks[k.w][0]), k.g.length, Math.round(k.g.reduce((s, g) => s + g[1], 0))]))),
      t === S.team ? acts(btn("Find me a trade", () => ask("Find me a trade"))) : null].filter(Boolean));
  }

  function askRoster(q) {
    const r = rosters[S.team].slice().sort((a, b) => who(b).mean - who(a).mean);
    reply(q, [say(`**${name(S.team)}: ${r.length} players.** Pick one to see his outlook.`),
      card("Your roster", null, null, table(["Player", "Pos", "Projected", "Playoff games", "Chance to play"], r.map((pid) => {
        const f = E.playoff(pid);
        return [el("button", { type: "button", onclick: () => ask(`Tell me about ${who(pid).name}`) }, who(pid).name), who(pid).pos, one(who(pid).mean), f.games, pct(f.chance)];
      })))]);
  }

  // ---------- track record ----------
  function askTrust(q) {
    reply(q, [...recordLead().map(say), acts(btn("Open the track record", openRecord, true))]);
    if (innerWidth > 1180) openRecord();
  }
  const pct1 = (x) => (x * 100).toFixed(1) + "%";
  const after = (k) => Math.round((B.trades.before + B.trades[k].title.mean) * B.trades.teams) / B.trades.teams;   // whole titles, so rounding does not add up
  function recordLead() {
    const c = B.title.calibration.model.reduce((x, y) => (Math.abs(y.said - 1 / 3) < Math.abs(x.said - 1 / 3) ? y : x));
    return [`**When it says ${pct(c.said)}, it happens ${pct(c.won)} of the time.** It was tuned on ${B.tuned_on.join(" and ")}, then graded once on ${B.tested_on.length} other seasons, from ${B.tested_on[0]} to ${B.tested_on[B.tested_on.length - 1]}.`,
      `Teams that made the trade it suggested won ${pct1(after("model"))} of titles instead of ${pct1(B.trades.before)}. A rule of thumb with no simulation got them to ${pct1(after("simple"))}.`];
  }

  function openRecord() {
    const t = B.title, tr = B.trades, a = B.availability, ml = B.ml, n = B.tested_on.length;
    const body = $("panel-body"), num = (x) => x.toLocaleString("en-US");
    const cal = (k) => t.calibration[k].map((x) => ({ said: x.said, got: x.won, n: x.n }));
    const calMax = Math.ceil(Math.max(...["model", "pace"].flatMap((k) => t.calibration[k]).flatMap((x) => [x.said, x.won])) * 10) / 10;
    const range = (x, f) => `${f(x.low)} to ${f(x.high)}`;
    const trade = (label, k, on) => ({ name: label, value: after(k), text: pct1(after(k)), color: on ? ACCENT : MUTE, on,
      tip: [[pts(tr[k].title.mean) + " points", "change in title odds"], [range(tr[k].title, pts), "95% range"], [`${tr[k].title.seasons_up} of ${n}`, "seasons better off"], [pct(tr[k].helped), "gained playoff points"]] });
    const miss = [["Machine learning blend", ml && ml.overall.rest.blend], ["This model", B.points.rest_of_season.model], ["Average pulled to last season", B.points.rest_of_season.shrunk], ["Season average", B.points.rest_of_season.average], ["Last 10 games", B.points.rest_of_season.last10]].filter((r) => r[1]);
    const hits = [["ml", "Machine learning inputs"], ["model", "This model"], ["average", "Season averages, all healthy"], ["pace", "Scoring pace"], ["standings", "The standings"], ["equal", "Blind pick"]].filter(([k]) => t.overall[k]);
    body.replaceChildren(...[
      ...recordLead().map(say),
      card("Does 30% mean 30%?", `${num(t.forecasts)} title forecasts against what happened. On the dashed line is honest. Under it is overconfident.`,
        [["This model", ACCENT, "dot"], ["Same simulator, fed each team's scoring pace", SECOND, "dot"]],
        calibration({ series: [{ name: "Scoring pace", color: SECOND, points: cal("pace") }, { name: "This model", color: ACCENT, points: cal("model") }], max: calMax, ticks: [0, .2, .4, .6, .8].filter((v) => v <= calMax), text: pct, xTitle: "Forecast said", yTitle: "Really won", alt: "Calibration of title odds" }),
        () => table(["Model said", "Really won", "Forecasts"], t.calibration.model.map((x) => [pct(x.said), pct(x.won), num(x.n)]))),
      card("Do its trades win titles?", `${num(tr.teams)} teams each made one trade in week ${tr.week + 1}, then played out the real season. Every trade looked even on paper. Bars show titles won.`, null,
        bars([{ name: "No trade", value: tr.before, text: pct1(tr.before), color: MUTE }, trade("Random even trade", "random"), trade("Rule of thumb", "simple"), trade("This model", "model", true)], after("model") * 1.05),
        () => table(["Season", "Random", "Rule of thumb", "This model"], Object.entries(tr.by_season).map(([y, r]) => [y, pts(r.random), pts(r.simple), pts(r.model)]))),
      say(`Somebody pays for a good trade: the other manager lost ${Math.abs(tr.model.their_title.mean * 100).toFixed(1)} points of title odds.`),
      card("How often did its favourite win?", "Share of leagues won by the team each method ranked first.", null,
        bars(hits.map(([k, label]) => ({ name: label, value: t.overall[k].favourite_won, text: pct(t.overall[k].favourite_won), color: k === "model" ? ACCENT : MUTE, on: k === "model" }))),
        () => table(["Method", "Favourite won", "Log loss"], hits.map(([k, label]) => [label, pct1(t.overall[k].favourite_won), t.overall[k].log_loss.toFixed(3)]))),
      card("Who still plays months from now?", "Players who are healthy today. It is too gloomy about older seasons, when stars rested less.", [["Forecast", ACCENT, "line"], ["Really played", SECOND, "line"]],
        lines({ x: a.healthy_today.map((h) => h.weeks_ahead), min: .5, max: 1, yTicks: [.5, .6, .7, .8, .9, 1], yText: pct, text: pct, tickWidth: 44, xTitle: "Weeks ahead", yTitle: "Share of games played", height: 280, xLabel: (w) => `${w} week${w > 1 ? "s" : ""} ahead`, alt: "Share of games played by weeks ahead",
          series: [{ name: "Really played", color: SECOND, values: a.healthy_today.map((h) => h.played) }, { name: "Forecast", color: ACCENT, values: a.healthy_today.map((h) => h.said) }] }),
        () => table(["Season", "Forecast", "Really played"], Object.entries(a.by_season).map(([y, r]) => [y, pct(r.said), pct(r.played)]))),
      card("How far off are the points?", "Average miss per game over the rest of the season, in fantasy points. Shorter is better.", null,
        bars(miss.map(([label, v]) => ({ name: label, value: v, text: v.toFixed(2), color: label === "This model" ? ACCENT : MUTE, on: label === "This model" }))),
        () => table(["Season", "This model", "Pulled average", "Season average", "Last 10"], Object.entries(B.points.by_season).map(([y, r]) => [y, r.model.toFixed(2), r.shrunk.toFixed(2), r.average.toFixed(2), r.last10.toFixed(2)]))),
      ml && t.better_than.ml ? say(`**Machine learning helped less than you would think.** Gradient boosting trained on earlier seasons cut the points error by ${Math.round((1 - ml.overall.rest.blend / ml.overall.rest.formula) * 100)}%, and a neural net made it worse. Fed into the title odds, the gain was too small to tell from luck.`) : null,
      card("Every season on its own", "Log loss of the title odds. Lower is better. A blind pick scores 2.30.", null,
        table(["Season", "This model", "Averages", "Pace", "Standings"], Object.entries(t.by_season).map(([y, r]) => [y, ...["model", "average", "pace", "standings"].map((k) => r[k].toFixed(2))]))),
      card("What it does not know", null, null, el("ul", { class: "limits" }, [
        `The real sample is ${n} seasons. The ${num(t.leagues)} leagues share the same players, so every range here counts a season once.`,
        `ESPN has lost every Chicago and New Orleans game from 2012-13 to 2017-18. Those ${B.lost_teams.length} seasons were played with 28 teams.`,
        `On the two tuning seasons, the most recent ones, its trades barely helped: ${pts(B.tuning_trades.model.title.mean)} points of title odds, against ${pts(B.tuning_trades.simple.title.mean)} for the rule of thumb.`,
        "Rosters are frozen after the forecast. No pickups, no injury slots, no rival reacting.",
        "In the exam it saw how many games a player had missed, not the injury report. For a connected league it also uses ESPN's return dates, and nobody kept the old ones to test that.",
        "It assumes the other manager says yes.",
      ].map((x) => el("li", {}, x)))),
    ].filter(Boolean));
    $("panel-title").textContent = "Track record";
    $("panel").hidden = false;
    body.scrollTop = 0;
    closeSide();
    if (innerWidth <= 1180) $("close-panel").focus();
  }
  const closePanel = () => { $("panel").hidden = true; };

  // ---------- understanding the question ----------
  const names = () => Object.entries(D.players).map(([pid, p]) => {
    const full = plain(p.name), parts = full.split(" ").filter((x) => !/^(jr|sr|ii|iii|iv)\.?$/.test(x));
    return { pid, full, last: parts.slice(1).join(" ") || full, first: parts[0] };
  });
  let index = names();
  function players(text) {
    const t = " " + plain(text) + " ", here = new Set(rosters.flat());
    const hits = [];
    const claim = (pid, at, len) => { if (!hits.some((h) => h.pid === pid || (at < h.at + h.len && h.at < at + len))) hits.push({ pid, at, len }); };
    const pool = index.filter((p) => here.has(p.pid));
    for (const p of pool) { const at = t.indexOf(" " + p.full + " "); if (at >= 0) claim(p.pid, at, p.full.length); }
    for (const part of ["last", "first"]) for (const p of pool) {
      const word = p[part];
      if (word.length < 3 || /^(trade|for|will|max|best)$/.test(word) || pool.filter((x) => x[part] === word).length > 1) continue;
      const at = t.indexOf(" " + word + " ");
      if (at >= 0) claim(p.pid, at, word.length);
    }
    // A surname several players share: take yours if only one is, otherwise ask.
    let unclear = null, guessed = null;
    for (const word of new Set(pool.map((p) => p.last))) {
      const same = pool.filter((p) => p.last === word).map((p) => p.pid), at = t.indexOf(" " + word + " ");
      if (same.length < 2 || at < 0 || word.length < 3 || hits.some((h) => at < h.at + h.len + 1 && h.at < at + word.length)) continue;
      const own = same.filter((pid) => teamOf(pid) === S.team);
      if (own.length === 1 && !hits.some((h) => teamOf(h.pid) === S.team)) claim(guessed = own[0], at, word.length);
      else unclear = unclear || { word, same };
    }
    return { found: hits.sort((a, b) => a.at - b.at).map((h) => h.pid), unclear, guessed };
  }

  function ask(q) {
    q = q.trim();
    if (!q) return;
    hideSuggest();
    const { found, unclear, guessed } = players(q), t = plain(q), mine = found.filter((p) => teamOf(p) === S.team), theirs = found.filter((p) => teamOf(p) >= 0 && teamOf(p) !== S.team);
    if (unclear) return reply(q, [say(`**Which ${who(unclear.same[0]).name.split(" ").slice(1).join(" ")}?** More than one plays in this league.`),
      acts(...unclear.same.map((pid) => btn(`${who(pid).name}, ${teamOf(pid) === S.team ? "yours" : name(teamOf(pid))}`, () => ask(plain(q).replace(new RegExp(`(^| )${unclear.word}(?= |$)`), "$1" + who(pid).name)))))]);
    if (mine.length && theirs.length) {
      const extra = found.length > 2 ? say("I only weigh one-for-one trades, so I used the first player from each side.")
        : guessed ? say(`I took that as ${who(guessed).name}, the one on your team.`) : null;
      return judge(q, { them: teamOf(theirs[0]), give: mine[0], get: theirs[0] }, "", extra);
    }
    if (found.length >= 2) return reply(q, [say(mine.length ? `**Those players are all on your team.** Name one of yours and one from another team.` : `**None of those players is yours.** You are ${name(S.team)}. Name one of your players and one from another team.`), acts(btn("Show my roster", () => ask("Show my roster"), true))]);
    if (found.length === 1 && !/trade|swap|deal/.test(t)) return askPlayer(q, found[0]);
    if (found.length === 1) return reply(q, [say(mine.length ? `**${who(found[0]).name} for whom?** Name a player from another team, for example “Trade ${who(found[0]).name} for ${bestFor(found[0])}”.` : `**What would you give for ${who(found[0]).name}?** Name one of your players too.`), acts(btn("Show my roster", () => ask("Show my roster"), true))]);
    if (/roster|my team|my players|squad/.test(t)) return askRoster(q);
    if (/happen|result|reality|really|actual|champion was/.test(t)) return askTruth(q);
    if (/trust|accura|backtest|right|track record|reliab|believe|good is/.test(t)) return askTrust(q);
    if (/trade|swap|deal|improve|better|find/.test(t)) return askBest(q);
    if (/win|odds|chance|title|who|favou?rite|champion|playoff/.test(t)) return askOdds(q);
    reply(q, [say("**I don't know that one.** This is a simulator with a short list of questions, not a chatbot. It can give your title odds, judge a one-for-one trade, find you a better one, describe a player, or tell you what really happened."),
      acts(...chips().map((c) => btn(c, () => ask(c))))]);
  }
  function bestFor(pid) {
    const c = E.evenTrades(rosters, S.team, 3, .3).find((t) => t.give === pid);
    return c ? who(c.get).name : who(rosters[(S.team + 1) % rosters.length][0]).name;
  }

  // ---------- input ----------
  const input = $("ask"), box = $("suggest");
  let options = [], pick = 0;
  function hideSuggest() { box.hidden = true; options = []; input.removeAttribute("aria-activedescendant"); }
  function suggest() {
    const before = input.value.slice(0, input.selectionStart), word = (before.match(/[^\s]+$/) || [""])[0], w = plain(word);
    if (w.length < 3 || /^(trade|for|who|wins|find|what|can|the|and|with|about|tell|show)$/.test(w)) return hideSuggest();
    options = index.filter((p) => teamOf(p.pid) >= 0 && p.full.split(" ").some((x) => x.startsWith(w)) && !plain(before).includes(p.full))
      .sort((a, b) => who(b.pid).mean - who(a.pid).mean).slice(0, 5);
    if (!options.length) return hideSuggest();
    pick = 0;
    drawSuggest(word);
  }
  function drawSuggest(word) {
    box.replaceChildren(...options.map((p, i) => el("button", { type: "button", role: "option", id: "opt" + i, tabindex: -1, "aria-selected": String(i === pick), onpointerdown: (e) => { e.preventDefault(); complete(p, word); } },
      who(p.pid).name, el("small", {}, teamOf(p.pid) === S.team ? "Yours" : name(teamOf(p.pid))))));
    box.hidden = false;
    box.dataset.word = word;
    input.setAttribute("aria-activedescendant", "opt" + pick);
  }
  function complete(p, word) {
    const at = input.selectionStart, head = input.value.slice(0, at - word.length) + who(p.pid).name + " ";
    input.value = head + input.value.slice(at).trimStart();
    input.setSelectionRange(head.length, head.length);
    hideSuggest();
    grow();
  }
  function grow() { input.style.height = "auto"; input.style.height = input.scrollHeight + "px"; $("send").disabled = !input.value.trim(); }
  function submit() { const q = input.value; input.value = ""; grow(); ask(q); }
  input.addEventListener("input", () => { grow(); suggest(); });
  input.addEventListener("blur", hideSuggest);
  input.addEventListener("keydown", (e) => {
    if (!box.hidden) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); pick = (pick + (e.key === "ArrowDown" ? 1 : options.length - 1)) % options.length; return drawSuggest(box.dataset.word); }
      if (e.key === "Tab" || e.key === "Enter") { e.preventDefault(); return complete(options[pick], box.dataset.word); }
      if (e.key === "Escape") return hideSuggest();
    }
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); }
  });
  $("ask-form").addEventListener("submit", (e) => { e.preventDefault(); submit(); });

  // ---------- frame ----------
  const CHIPS = ["Who wins the title?", "Find me a trade", "What really happened?", "Can I trust this?"];
  const chips = () => (D.live ? CHIPS.map((c) => (c === CHIPS[2] ? "Show my roster" : c)) : CHIPS);
  const closeSide = () => $("side").classList.remove("open");
  function paint() {
    $("hello").textContent = "Who wins your league?";
    $("hello-sub").textContent = `It is ${date(E.first)}, ${D.season} season. You run ${name(S.team)}, ${ordinal(standing().indexOf(S.team) + 1)} of ${rosters.length}. Ask for your title odds, or try a trade.`;
    $("crumb").textContent = D.live ? `${D.title}, ${date(D.today)}` : `Example league ${S.league + 1}`;
    $("update").hidden = !D.live;
    if (D.live && D.missing.length) $("hello-sub").textContent += ` Your league also scores ${[...new Set(D.missing)].join(", ")}, which I can't count.`;
    if (D.live && D.divisions > 1) $("hello-sub").textContent += " I rank the playoffs without divisions.";
    $("team").replaceChildren(...D.names.map((n, t) => el("option", { value: t }, n)));
    $("team").value = S.team;
    $("leagues").replaceChildren(...DEMO.leagues.map((l, i) => el("button", { class: "league", type: "button", "aria-current": String(!D.live && i === S.league), onclick: () => { closeSide(); open(DEMO, i, D.live ? 0 : S.team); } }, `League ${i + 1}`, el("small", {}, DEMO.names[l.path[0].indexOf(Math.max(...l.path[0]))]))));
    paintMine();
    $("chips").replaceChildren(...chips().map((c) => el("button", { type: "button", onclick: () => ask(c) }, c)));
  }

  // ---------- your league ----------
  // What ESPN says is turned into team names, rosters and scores. Only that is kept, and only in this browser.
  let mine = null, asked = null;
  const KEY = "league", sets = (k, v) => (v instanceof Set ? [...v] : v);
  function remember() { try { mine ? localStorage.setItem(KEY, JSON.stringify(mine, sets)) : localStorage.removeItem(KEY); } catch (e) { /* private window */ } }
  function recall() {
    try {
      const m = JSON.parse(localStorage.getItem(KEY));
      for (const pid in m.data.players) m.data.players[pid].slots = new Set(m.data.players[pid].slots);
      return m;
    } catch (e) { return null; }
  }
  const season = () => window.NOW ? Promise.resolve(window.NOW) : new Promise((ok, no) => {
    const fail = () => no(new Espn.Problem("This copy has no player data for the current season. Run: python -m title_odds live"));
    document.head.append(el("script", { src: `data/now.js?${new Date().toISOString().slice(0, 13)}`, onload: () => (window.NOW ? ok(window.NOW) : fail()), onerror: fail }));
  });
  const note = (text, bad) => { $("link-note").textContent = text; $("link-note").classList.toggle("bad", !!bad); };

  function paintMine() {
    $("mine").replaceChildren(mine
      ? el("button", { class: "league", type: "button", "aria-current": String(!!D.live), onclick: () => { closeSide(); open(mine.data, 0, mine.team); } }, mine.data.title, el("small", {}, mine.team < 0 ? "" : mine.data.names[mine.team]))
      : el("button", { class: "league add", type: "button", onclick: () => { closeSide(); showConnect(); } }, "Connect your league"));
  }
  function showConnect() {
    asked = null;
    $("main").classList.add("idle", "connecting");
    $("connect").hidden = false;
    $("home").hidden = true;
    $("thread").replaceChildren();
    $("private").hidden = true;
    $("update").hidden = true;
    $("crumb").textContent = "";
    note("No password, no account. Your league stays in this browser.");
    $("connect-acts").replaceChildren(btn("Look at an example first", () => open(DEMO, 0, 0)), ...(mine ? [btn("Forget this league", () => { mine = null; remember(); showConnect(); })] : []));
    $("link").value = mine ? mine.link : "";
    for (const b of $("leagues").children) b.setAttribute("aria-current", "false");
    paintMine();
  }
  function finish(raw) {
    const data = Espn.convert(raw, window.NOW), same = mine && mine.id === asked.id ? mine.data.teamIds[mine.team] : null;
    mine = { id: asked.id, link: asked.link, data, team: data.teamIds.indexOf(asked.team || same) };
    remember();
    open(data, 0, Math.max(0, mine.team));
    if (mine.team >= 0) return ask("Who wins the title?");
    reply(`Connected: ${data.title}`, [say("**Which team is yours?**"), acts(...data.names.map((n, t) => btn(n, () => { pickTeam(t); ask("Who wins the title?"); })))]);
  }
  function pickTeam(t) {
    S.team = t;
    if (D.live) { mine.team = t; remember(); }
    load(S.league);
  }
  async function connect(link) {
    $("link-go").disabled = true;
    $("private").hidden = true;
    note("Reading your league…");
    try {
      asked = { link, ...Espn.parseLink(link) };
      const now = await season(), raw = await Espn.read(asked.id, now.year);
      if (raw) return finish(raw);
      note("");
      $("raw").href = Espn.url(asked.id, now.year);
      $("private").hidden = false;
      $("raw").focus();
    } catch (e) {
      if (!(e instanceof Espn.Problem)) console.error(e);
      note(e instanceof Espn.Problem ? e.message : "I could not read that league. Something in it is different from the ones I know.", true);
    } finally { $("link-go").disabled = false; }
  }
  function pasted(text) {
    $("paste").value = "";
    try { finish(Espn.parsePaste(text)); } catch (e) {
      if (!(e instanceof Espn.Problem)) console.error(e);
      note(e instanceof Espn.Problem ? e.message : "I could not read that league. Something in it is different from the ones I know.", true);
    }
  }
  const cmd = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl+";
  $("k1").textContent = cmd + "A";
  $("k2").textContent = cmd + "C";
  if (matchMedia("(pointer: coarse)").matches) $("copy").textContent = "Select all the text and copy it. It is a lot of text, so a computer is easier.";
  $("link-form").addEventListener("submit", (e) => { e.preventDefault(); connect($("link").value); });
  $("paste").addEventListener("paste", (e) => { e.preventDefault(); pasted(e.clipboardData.getData("text")); });
  $("paste").addEventListener("input", () => { if ($("paste").value.length > 1000) pasted($("paste").value); });
  $("update").addEventListener("click", () => { const link = mine.link; showConnect(); connect(link); });

  $("team").addEventListener("change", (e) => pickTeam(+e.target.value));
  $("new").addEventListener("click", () => { closeSide(); if (!$("connect").hidden) return $("link").focus(); load(S.league); input.focus(); });
  $("nav-record").addEventListener("click", openRecord);
  $("nav-roster").addEventListener("click", () => { closeSide(); if ($("connect").hidden) ask("Show my roster"); else $("link").focus(); });
  $("close-panel").addEventListener("click", () => { closePanel(); $("nav-record").focus(); });
  $("open-side").addEventListener("click", () => { $("side").classList.add("open"); $("close-side").focus(); });
  $("close-side").addEventListener("click", closeSide);
  $("scrim").addEventListener("click", closeSide);
  addEventListener("keydown", (e) => { if (e.key === "Escape") { closeSide(); if (!$("panel").hidden) closePanel(); } });

  const dark = () => (document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
  const paintTheme = () => { $("theme").querySelector("span").textContent = dark() ? "Light mode" : "Dark mode"; };
  $("theme").addEventListener("click", () => {
    const next = dark() ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) { /* private window */ }
    paintTheme();
  });

  paintTheme();
  load(0);
  mine = recall();
  if (mine) open(mine.data, 0, Math.max(0, mine.team));
  else if (!location.hash) showConnect();
  // A link can open with a question already asked: index.html#q=Find me a trade&record
  const [first, ...flags] = decodeURIComponent(location.hash.slice(1)).split("&");
  if (flags.includes("record")) openRecord();
  if (first.startsWith("q=")) ask(first.slice(2));
  if (matchMedia("(hover: hover)").matches) ($("connect").hidden ? input : $("link")).focus();
})();
