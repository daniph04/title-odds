(function () {
  "use strict";
  const { el, card, bars, lines, calibration, table } = Charts;
  const B = window.BACKTEST;
  let D = null, E = null, NOW = null;
  const $ = (id) => document.getElementById(id);
  const ACCENT = "var(--series)", SECOND = "var(--second)", MUTE = "var(--mute)";
  const N = 4000;

  const pct = (x) => (x > 0 && x < 0.01 ? "<1%" : Math.round(x * 100) + "%");
  const pts = (x) => (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x * 100).toFixed(1);
  const one = (x) => x.toFixed(1);
  const ordinal = (n) => n + (["th", "st", "nd", "rd"][(n % 100 >> 3) ^ 1 && n % 10] || "th");
  const date = (day) => dateOf(D.monday, day);
  const dateOf = (monday, day) => {
    const d = new Date(monday + "T12:00:00Z");
    d.setUTCDate(d.getUTCDate() + day);
    return d.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
  };
  const bold = (text) => text.split("**").map((t, i) => (i % 2 ? el("strong", {}, t) : t));
  const say = (text) => el("p", { class: "say" }, bold(text));
  const signed = (x) => (Math.round(x) > 0 ? "+" : Math.round(x) < 0 ? "−" : "") + Math.abs(Math.round(x));
  const plain = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9' -]/g, " ").replace(/\s+/g, " ").trim();

  const S = { team: 0, page: "home", with: null, give: [], get: [], pickupDrop: null, pickupAdds: 2, pickupSelected: [], pickupDates: {} };
  let L, rosters, means, odds, ms, moves = [], mine = null, demo = null, hurt = null, stories = null;

  // ---------- state ----------
  function solve() {
    const t = performance.now();
    means = rosters.map((r) => E.weeklyMeans(r));
    odds = E.titleOdds(L, means, N);
    ms = performance.now() - t;
  }
  function open(data, team) {
    if (data !== D) index = names(data);
    D = data;
    applyInjuries();
    E = new TitleOdds.Engine(D);
    L = D.leagues[0];
    S.team = team;
    reset();
    $("thread").replaceChildren();
  }
  function reset() {
    rosters = L.rosters.map((r) => r.slice());
    moves = [];
    Object.assign(S, { with: null, give: [], get: [], pickupDrop: null, pickupSelected: [], pickupDates: {} });
    solve();
  }
  // The file is from this morning. ESPN's injury list is from now.
  function applyInjuries() {
    if (!hurt || !D) return false;
    let changed = false;
    for (const pid in D.players) {
      const p = D.players[pid], h = hurt[pid], back = h && h.back ? h.back : undefined, doubt = !!h && h.status === "Day-To-Day", resting = !!h && h.resting;
      p.hurt = h || null;
      if (p.back !== back) { changed = true; if (back) p.back = back; else delete p.back; }
      if (!!p.doubt !== doubt || p.listed !== !!h || !!p.resting !== resting) { changed = true; Object.assign(p, { doubt, listed: !!h, resting }); }
    }
    return changed;
  }
  const name = (t) => D.names[t];
  const record = (t) => L.records[t];
  const who = (pid) => D.players[pid];
  const teamOf = (pid) => rosters.findIndex((r) => r.includes(pid));
  const standing = () => rosters.map((_, t) => t).sort((a, b) => L.wins[b] - L.wins[a] || L.points[b] - L.points[a]);
  const byOdds = () => odds.map((_, t) => t).sort((a, b) => odds[b].title - odds[a].title);

  // ---------- small pieces ----------
  // Photos and logos are shown straight from ESPN. If one is missing, initials.
  function face(pid, big) {
    const p = who(pid), n = el("span", { class: "face" + (big ? " big" : ""), "aria-hidden": "true" });
    const img = el("img", { alt: "", loading: "lazy", referrerpolicy: "no-referrer", src: `https://a.espncdn.com/combiner/i?img=/i/headshots/nba/players/full/${pid}.png&w=${big ? 184 : 104}&h=${big ? 134 : 76}&cb=1` });
    img.addEventListener("error", () => n.replaceChildren(p.name.split(" ").map((x) => x[0]).slice(0, 2).join("")));
    n.append(img);
    return n;
  }
  const logo = (team) => (team === "FA" ? null : el("img", { class: "logo", alt: "", loading: "lazy", referrerpolicy: "no-referrer", onerror: (e) => e.target.remove(), src: `https://a.espncdn.com/combiner/i?img=/i/teamlogos/nba/500/${team.toLowerCase()}.png&w=48&h=48` }));
  const hurtText = (p) => {
    const h = p.hurt || {}, what = h.what ? ` (${h.what})` : "";
    if (p.back) return `out${what} until about ${date(p.back)}`;
    if (/^out/i.test(h.status || "") || p.out) return `out${what}, no return date`;
    return /day/i.test(h.status || "") ? `day to day${what}` : "";
  };
  function playerRow(pid, right, sub, props) {
    const p = who(pid), bad = hurtText(p);
    return el(props && props.onclick ? "button" : "div", { class: "row", type: "button", ...props }, face(pid),
      el("span", {}, el("b", {}, p.name), el("small", {}, logo(p.team), `${p.pos}, ${p.team}`), bad ? el("small", { class: "hurt" }, bad[0].toUpperCase() + bad.slice(1)) : null),
      el("span", { class: "num" }, el("b", {}, right), el("small", {}, sub)));
  }
  const sorted = (t) => rosters[t].slice().sort((a, b) => who(b).mean - who(a).mean);
  const btn = (text, go, main) => el("button", { class: "btn" + (main ? " main-act" : ""), type: "button", onclick: go }, text);
  const acts = (...b) => el("div", { class: "acts" }, b);
  const toPlayer = (pid) => ask(`Tell me about ${who(pid).name}`);
  // What "projected" is worth: how far off it was, 8 times out of 10, in past seasons.
  function range(p) {
    if (!NOW || !NOW.within || !p.games || !p.chance) return null;
    const w = NOW.within[Math.min(3, Math.floor(p.games / 10))];
    return say(`That is a guess, not a promise. In past seasons, 8 out of 10 players with this many games ended within ${one(w)} points of it, so think of **${Math.round(Math.max(0, p.mean - w))} to ${Math.round(p.mean + w)}**.`);
  }

  // ---------- pages ----------
  const PAGES = ["home", "teams", "trade", "pickups", "news", "how"];
  function go(page) {
    if (page !== "connect" && page !== "how" && !D) page = "connect";
    S.page = page;
    for (const p of PAGES) $(p).hidden = p !== page;
    $("connect").hidden = page !== "connect";
    $("thread").hidden = page !== "ask";
    $("dock").hidden = !["home", "ask"].includes(page);
    for (const b of document.querySelectorAll("[data-go]")) page === b.dataset.go ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
    $("crumb").textContent = D && page !== "connect" ? `${D.title}, ${date(D.today)}` : "";
    $("update").hidden = !D || page === "connect" || D === demo;
    if (D) {
      $("team").replaceChildren(...D.names.map((n, t) => el("option", { value: t }, n)));
      $("team").value = S.team;
    }
    paintLeagues();
    closeSide();
    ({ home: paintHome, teams: paintTeams, trade: paintTrade, pickups: paintPickups, news: paintNews, how: paintHow, ask: paintAsk }[page] || (() => {}))();
    if (page !== "ask") $("scroll").scrollTop = 0;
  }

  function paintHome() {
    const me = S.team, order = byOdds(), rank = order.indexOf(me) + 1, w = E.thisWeek(L, means, me), place = standing().indexOf(me) + 1;
    const tile = (label, big, small) => el("div", { class: "tile" }, el("span", {}, label), el("b", {}, big), el("small", {}, small));
    const notes = [];
    if (moves.length) notes.push(el("p", { class: "note-line" }, `Pretending: ${moves.map((m) => m.map((x) => x.map((p) => who(p).name).join(" and ")).join(" for ")).join("; ")}. `, btn("Undo", () => { reset(); go("home"); })));
    if (D.missing.length) notes.push(el("p", { class: "note-line" }, `Your league also scores ${[...new Set(D.missing)].join(", ")}, which I can't count.`));
    if (D.divisions > 1) notes.push(el("p", { class: "note-line" }, "I rank the playoffs without divisions."));
    if (D === demo) notes.push(el("p", { class: "note-line" }, "This is a made-up league: invented teams, real players, real scores from this season. ", btn("Connect your own", showConnect)));
    const idea = el("div", {}), feed = el("div", {}), room = el("div", {});
    const left = D.weeks[D.cut].filter((d) => d >= D.from);
    const games = (pid) => left.filter((d) => (D.nba[who(pid).team] || []).includes(d)).length;
    $("home").replaceChildren(
      el("div", { class: "hero" }, el("div", {}, el("h1", {}, name(me)), el("p", { class: "lead" }, `${record(me)}, ${ordinal(place)} of ${rosters.length}. Week ${D.cut + 1}.`)), acts(btn("See all teams", () => go("teams")), btn("Build a trade", () => go("trade")))),
      ...notes,
      el("div", { class: "tiles" },
        tile("Win the title", pct(odds[me].title), rank === 1 ? "The favourite" : `${ordinal(rank)} best of ${rosters.length}`),
        tile("Make the playoffs", pct(odds[me].playoffs), `Top ${D.rules.playoffTeams} get in`),
        w ? tile("Win this week", pct(w.win), `Against ${name(w.them)}`) : tile("This week", "No game", "Your team rests")),
      el("div", { class: "cols" },
        el("div", { class: "stack" },
          card("Your players", "Projected points per game, and games left this week.", null, el("div", { class: "rows" }, sorted(me).map((pid) => playerRow(pid, one(who(pid).mean), `${games(pid)} game${games(pid) === 1 ? "" : "s"}`, { onclick: () => toPlayer(pid) })))),
          feed),
        el("div", { class: "stack" },
          w ? card("This week", "Points so far plus what is still expected.", null, bars([[me, w.mine, w.played[0], ACCENT], [w.them, w.his, w.played[1], MUTE]].map(([t, x, got, color]) => ({ name: name(t), value: x, text: Math.round(x).toString(), color, on: t === me, tip: [[Math.round(got).toString(), "so far"], [Math.round(x - got).toString(), "still expected"]] }))),
            () => table(["Team", "So far", "Expected", "Total"], [[name(me), Math.round(w.played[0]), Math.round(w.mine - w.played[0]), Math.round(w.mine)], [name(w.them), Math.round(w.played[1]), Math.round(w.his - w.played[1]), Math.round(w.his)]], 0)) : null,
          room, idea, oddsCard(odds))));
    setTimeout(() => {
      if (S.page !== "home") return;
      // A player in the injured place who is due back: somebody has to go, and it changes the forecast.
      const need = E.places(L, rosters, means, me, 2000, 6);
      if (need) room.replaceChildren(card("A place to free", `${need.hurt ? `${who(need.hurt).name} can be back ${date(need.day)}, and then your roster is one too many` : "Your roster is one too many"}. Your title odds with each of these gone.`, null,
        el("div", { class: "stack", style: "gap:12px" },
          el("div", { class: "rows" }, need.options.map((o, i) => playerRow(o.pid, pct(o.title), i ? "" : "The forecast lets this one go", { onclick: () => toPlayer(o.pid) }))),
          el("p", { class: "note-line" }, "A point of difference is noise."))));
      const { best, fair } = search();
      idea.replaceChildren(best ? card(fair ? "A trade that is good for both" : "A trade to look at", `With ${name(best.them)}. Your title odds go from ${pct(odds[me].title)} to ${pct(best.odds[me].title)}.`, null,
        el("div", { class: "stack", style: "gap:12px" }, el("div", { class: "rows" }, playerRow(best.give[0], one(who(best.give[0]).average), "You give"), playerRow(best.get[0], one(who(best.get[0]).average), "You get")), acts(btn("See both sides", () => ask(tradeName(best)), true))))
        : card("No trade worth making today", "Among even trades, none moves your title odds by more than noise.", null, el("div", {})));
    }, 30);
    paintFeed(feed);
  }

  async function loadStories() {
    if (!stories) stories = Espn.news().catch(() => { stories = null; return []; });
    return stories;
  }
  function storyRow(a) {
    const ago = Math.max(1, Math.round((Date.now() - Date.parse(a.when)) / 36e5)), about = a.players.filter((p) => who(p) && teamOf(p) >= 0).slice(0, 2);
    const img = a.image ? el("img", { src: a.image, alt: "", loading: "lazy", referrerpolicy: "no-referrer", onerror: (e) => e.target.remove() }) : null;
    return el("a", { class: "story", href: a.href, target: "_blank", rel: "noreferrer" }, el("span", {}, el("b", {}, a.title),
      el("small", {}, [`${ago < 24 ? ago + "h" : Math.round(ago / 24) + "d"} ago, ESPN`, ...about.map((p) => `${who(p).name}${teamOf(p) === S.team ? " (yours)" : ""}`)].join(" · "))), img);
  }
  async function paintFeed(slot) {
    const all = await loadStories(), own = all.filter((a) => a.players.some((p) => rosters[S.team].includes(p)));
    if (!all.length) return;
    slot.replaceChildren(card(own.length ? "News about your players" : "NBA news", null, null, el("div", {}, (own.length ? own : all).slice(0, 4).map(storyRow), el("div", { class: "acts", style: "margin-top:14px" }, btn("All news", () => go("news"))))));
  }
  async function paintNews() {
    const out = sorted(S.team).filter((p) => hurtText(who(p)));
    const rest = rosters.flatMap((_, t) => (t === S.team ? [] : sorted(t).filter((p) => who(p).back || /^out/i.test((who(p).hurt || {}).status || "")))).sort((a, b) => who(b).mean - who(a).mean).slice(0, 12);
    const feed = el("div", { class: "stack" }, el("p", { class: "note-line" }, "Loading the news…"));
    const list = (title, sub, r) => card(title, sub, null, r.length ? el("div", { class: "rows" }, r.map((p) => playerRow(p, one(who(p).mean), teamOf(p) === S.team ? "projected" : name(teamOf(p)), { onclick: () => toPlayer(p) }))) : el("p", { class: "note-line" }, "Nobody."));
    $("news").replaceChildren(el("div", {}, el("h1", {}, "News"), el("p", { class: "lead" }, hurt ? "Injuries and headlines, read from ESPN just now. Return dates go straight into your odds." : "Injuries as of this morning. I could not reach ESPN for anything newer.")),
      el("div", { class: "cols" }, feed, el("div", { class: "stack" }, list("Your injured players", null, out), list("Injured in your league", "The best players other teams are missing.", rest))));
    const all = await loadStories(), mineFirst = (a) => (a.players.some((p) => rosters[S.team].includes(p)) ? 0 : a.players.some((p) => who(p) && teamOf(p) >= 0) ? 1 : 2);
    const groups = [["Your players", 0], ["Your league", 1], ["Around the NBA", 2]].map(([t, k]) => [t, all.filter((a) => mineFirst(a) === k).slice(0, 12)]).filter(([, r]) => r.length);
    feed.replaceChildren(...(groups.length ? groups.map(([t, r]) => card(t, null, null, el("div", {}, r.map(storyRow)))) : [el("p", { class: "note-line" }, "I could not reach ESPN's news.")]));
  }

  function paintTeams() {
    $("teams").replaceChildren(el("div", {}, el("h1", {}, "Every team"), el("p", { class: "lead" }, "Best title odds first. The number by each player is his projected points per game.")),
      el("div", { class: "cards" }, byOdds().map((t) => card(name(t) + (t === S.team ? " (you)" : ""), `${record(t)}. ${pct(odds[t].title)} to win the title, ${pct(odds[t].playoffs)} to make the playoffs.`, null,
        el("div", {}, el("div", { class: "rows" }, sorted(t).map((p) => playerRow(p, one(who(p).mean), `avg ${who(p).average == null ? "n/a" : one(who(p).average)}`, { onclick: () => toPlayer(p) }))),
          t === S.team ? null : el("div", { class: "acts", style: "margin-top:12px" }, btn(`Trade with ${name(t)}`, () => { Object.assign(S, { with: t, give: [], get: [] }); go("trade"); })))))));
  }

  function paintTrade() {
    const me = S.team;
    if (S.with === null || S.with === me) S.with = byOdds().find((t) => t !== me);
    const toggle = (key, pid) => { const a = S[key], i = a.indexOf(pid); if (i >= 0) a.splice(i, 1); else { if (a.length === 2) a.shift(); a.push(pid); } const at = $("scroll").scrollTop; paintTrade(); $("scroll").scrollTop = at; };
    const list = (t, key) => el("div", { class: "rows" }, sorted(t).map((p) => playerRow(p, one(who(p).average ?? 0), `proj ${one(who(p).mean)}`, { "aria-pressed": String(S[key].includes(p)), onclick: () => toggle(key, p) })));
    const ready = S.give.length && S.give.length === S.get.length, say2 = (a) => a.map((p) => who(p).name).join(" and ") || "…";
    const pick = el("select", { class: "who", "aria-label": "Trade with", onchange: (e) => { S.with = +e.target.value; S.get = []; paintTrade(); } }, D.names.map((n, t) => (t === me ? null : el("option", { value: t, selected: t === S.with }, n))));
    const go2 = btn("Play it out", () => judge(`Trade ${say2(S.give)} for ${say2(S.get)}`, { them: S.with, give: S.give.slice(), get: S.get.slice() }), true);
    go2.disabled = !ready;
    if (!ready) go2.style.opacity = ".45";
    $("trade").replaceChildren(el("div", { class: "hero" }, el("div", {}, el("h1", {}, "Build a trade"), el("p", { class: "lead" }, "Pick one or two players from each side. You will see what it does to both teams.")), acts(btn("Find one good for both", () => ask("Find me a trade")))),
      el("div", { class: "cols" }, card(name(me), "You give. Season average on the right.", null, list(me, "give")), card("They give", null, null, el("div", { class: "stack", style: "gap:10px" }, pick, list(S.with, "get")))),
      el("div", { class: "bar-foot" }, el("span", {}, S.give.length || S.get.length ? `${say2(S.give)} for ${say2(S.get)}` : "Nothing picked yet"), go2));
  }

  function paintPickups() {
    const roster = rosters[S.team], days = D.weeks[D.cut].filter((d) => d >= E.from);
    const target = $("pickups");
    const heading = el("div", {}, el("h1", {}, "Plan your pickups"), el("p", { class: "lead" }, "Use one roster spot to squeeze more points out of this week. See who to add, and on which day."));
    if (!days.length) return target.replaceChildren(heading, say("There are no days left in this matchup."));
    const pool = (D.freeAgents || []).filter((pid) => teamOf(pid) < 0 && who(pid).mean > 0);
    if (!pool.length) return target.replaceChildren(heading, say("No free agents loaded. Update your league and try again."));
    if (!roster.includes(S.pickupDrop)) S.pickupDrop = roster.slice().sort((a, b) => E.weeklyMeans([a])[0] - E.weeklyMeans([b])[0])[0];
    S.pickupSelected = S.pickupSelected.filter((p) => pool.includes(p)).slice(0, 8);
    const drop = S.pickupDrop, all = E.pickupGains(roster, drop, pool), total = (p) => all.gains[p].reduce((s, v) => s + v, 0);
    pool.sort((a, b) => total(b) - total(a));
    const result = el("div", { "aria-live": "polite" }), options = el("div", { class: "rows" });
    const addLimit = el("select", { class: "who", "aria-label": "Adds you have left", onchange: (e) => { S.pickupAdds = +e.target.value; paintPlan(); } },
      Array.from({ length: 15 }, (_, n) => el("option", { value: n, selected: n === S.pickupAdds }, `${n} add${n === 1 ? "" : "s"}`)));
    const rotate = el("select", { class: "who", "aria-label": "Player you would drop", onchange: (e) => { S.pickupDrop = e.target.value; paintPickups(); } },
      sorted(S.team).map((pid) => el("option", { value: pid, selected: pid === drop }, who(pid).name)));
    const query = el("input", { type: "search", class: "pickup-search", "aria-label": "Search free agents", placeholder: "Search free agents", oninput: () => paintOptions() });

    function paintPlan() {
      const plan = E.planPickups(roster, drop, S.pickupSelected, S.pickupAdds, S.pickupDates);
      const span = (a, b) => a === b ? date(days[a]) : `${date(days[a])} – ${date(days[b])}`;
      result.replaceChildren(card("Your plan", S.pickupSelected.length ? "The best order for the players you picked." : "Pick a few players to see a plan.", null,
        el("div", { class: "stack" }, say(`**${signed(plan.improvement)} expected points** compared with keeping ${who(drop).name}. **${plan.adds} add${plan.adds === 1 ? "" : "s"}** used.`),
          table(["When", "Player", "Action"], plan.segments.map((s) => [span(s.start, s.end), who(s.player).name, s.add ? "Add and hold" : "Keep"])),
          el("p", { class: "note-line" }, "It only counts this week, and each player is added once. You make the moves on ESPN."))));
    }

    function paintOptions() {
      const term = plain(query.value), selected = new Set(S.pickupSelected);
      const visible = pool.filter((pid) => selected.has(pid) || !term || plain(who(pid).name).includes(term)).sort((a, b) => Number(selected.has(b)) - Number(selected.has(a)) || total(b) - total(a)).slice(0, 20);
      options.replaceChildren(...visible.map((pid) => {
        const check = el("input", { type: "checkbox", checked: selected.has(pid), disabled: !selected.has(pid) && selected.size >= 8, onchange: () => {
          if (check.checked) S.pickupSelected.push(pid); else S.pickupSelected = S.pickupSelected.filter((p) => p !== pid);
          paintOptions(); paintPlan();
        } });
        const available = selected.has(pid) ? el("label", { class: "pickup-date" }, "Earliest pickup", el("select", { "aria-label": `Earliest pickup for ${who(pid).name}`, onchange: (e) => { S.pickupDates[pid] = +e.target.value; paintPlan(); } },
          [...days, days.at(-1) + 1].map((d, i) => el("option", { value: d, selected: d === (S.pickupDates[pid] ?? days[0]) }, i === days.length ? "After this week" : date(d))))) : null;
        return el("div", { class: "pickup-option" }, el("label", { class: "pickup-player" }, check,
          el("span", {}, el("b", {}, who(pid).name), el("small", {}, `${who(pid).pos}, ${who(pid).team} · ${one(who(pid).mean)} projected per game`))), available);
      }));
      if (!visible.length) options.append(el("p", { class: "note-line" }, "No free agent with that name."));
    }

    target.replaceChildren(heading,
      card("Your week", `${date(days[0])} – ${date(days.at(-1))}`, null,
        el("div", { class: "pickup-controls" }, el("label", {}, "Player you would drop", rotate), el("label", {}, "Adds you have left", addLimit))),
      el("p", { class: "note-line" }, "These players were free when your league loaded. Check on ESPN that you can still add them and how many adds you have left. Waiver order and bids are not counted."),
      el("div", { class: "cols" }, card("Free agents", "Pick up to eight you like.", null, el("div", { class: "stack" }, query, options)), result));
    paintOptions(); paintPlan();
  }

  const QUESTIONS = [
    ["Your season", ["Who wins the title?", "Can I win this week?", "Show my roster"]],
    ["Trades", ["Find me a trade", "Find me a trade with {team}", "Trade {mine} for {theirs}"]],
    ["Pickups", ["Plan my pickups"]],
    ["Players", ["Tell me about {star}", "Who is hurt?"]],
    ["The model", ["Can I trust this?", "What is it based on?"]],
  ];
  function filled() {
    const them = byOdds().find((t) => t !== S.team), swap = E.evenTrades(rosters, S.team, 2, .3)[0];
    return QUESTIONS.map(([h, qs]) => [h, qs.map((x) => x.replace("{team}", name(them)).replace("{star}", who(sorted(them)[0]).name)
      .replace("{mine}", who(swap ? swap.give : sorted(S.team)[1]).name).replace("{theirs}", who(swap ? swap.get : sorted(them)[1]).name))]);
  }
  const menu = (title) => [el("div", {}, el("h1", { style: "font:600 28px/1.25 var(--sans);letter-spacing:-.02em" }, title), el("p", { class: "note-line", style: "margin-top:8px" }, "It is a simulator that knows these questions, not a chatbot. Names and teams can be any in your league.")),
    ...filled().map(([h, qs]) => el("div", {}, el("p", { class: "note-line", style: "margin-bottom:8px" }, h), acts(...qs.map((x) => btn(x, () => ask(x))))))];
  function paintAsk() { if (!$("thread").children.length) $("thread").append(el("div", { class: "stack", id: "menu" }, menu("What do you want to know?"))); }
  function reply(question, nodes) {
    if (S.page !== "ask") go("ask");
    if ($("menu")) $("menu").remove();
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

  // ---------- answers ----------
  function oddsCard(now) {
    const order = now.map((_, t) => t).sort((a, b) => now[b].title - now[a].title);
    return card("Title odds", `${date(E.first)}, week ${D.cut + 1}. ${rosters.length} teams, top ${D.rules.playoffTeams} make the playoffs.`, null,
      bars(order.map((t) => ({
        name: name(t), note: record(t), value: now[t].title, text: pct(now[t].title),
        color: t === S.team ? ACCENT : MUTE, on: t === S.team,
        tip: [[pct(now[t].title), "win the title"], [pct(now[t].final), "reach the final"], [pct(now[t].playoffs), "make the playoffs"]],
      }))),
      () => table(["Team", "Record", "Playoffs", "Final", "Title"], order.map((t) => [name(t), record(t), pct(now[t].playoffs), pct(now[t].final), pct(now[t].title)]), order.indexOf(S.team)));
  }

  function askOdds(q) {
    const order = byOdds(), me = S.team, rank = order.indexOf(me) + 1, top = order[0], place = standing().indexOf(me) + 1;
    const lead = me === top
      ? `**You are the favourite, and that still only means ${pct(odds[me].title)}.** ${name(order[1])} are next with ${pct(odds[order[1]].title)}.`
      : `**You win the title ${pct(odds[me].title)} of the time, ${ordinal(rank)} of ${order.length}.** ${name(top)} are the favourites with ${pct(odds[top].title)}.`;
    const why = place === rank ? "" : place < rank
      ? ` You sit ${ordinal(place)} in the table, but your roster looks weaker from here than your record does.`
      : ` You sit only ${ordinal(place)} in the table, but your roster is better than that.`;
    reply(q, [ran(`Played the rest of the season ${N.toLocaleString("en-US")} times in ${Math.round(ms)} ms`), say(lead + why), oddsCard(odds),
      acts(btn("Find me a trade", () => ask("Find me a trade"), true), btn("Can I trust this?", () => ask("Can I trust this?")))]);
  }

  function askWeek(q) {
    const w = E.thisWeek(L, means, S.team);
    if (!w) return reply(q, [say("**You have no game this week.**")]);
    const ahead = w.mine - w.his;
    reply(q, [say(`**${pct(w.win)} to beat ${name(w.them)} this week.** You have ${Math.round(w.played[0])} points and they have ${Math.round(w.played[1])}. With the games left, I expect you to finish about ${Math.abs(Math.round(ahead))} points ${ahead >= 0 ? "ahead" : "behind"}.`),
      acts(btn("Show my roster", () => ask("Show my roster")))]);
  }

  // Both sides of a trade, one player each or two each.
  function sideOf(list) {
    const p = list.map(who), f = list.map((x) => E.playoff(x)), sum = (v) => v.reduce((s, x) => s + x, 0);
    return { average: p.some((x) => x.average == null) ? null : sum(p.map((x) => x.average)), rate: sum(p.map((x) => x.rate)) / p.length, mean: sum(p.map((x) => x.mean)),
      games: sum(f.map((x) => x.games)), chance: sum(f.map((x) => x.chance)) / f.length, points: sum(f.map((x) => x.points)) };
  }
  const lists = (t) => ({ ...t, give: [].concat(t.give), get: [].concat(t.get) });
  const tradeName = (r) => `Trade ${[].concat(r.give).map((p) => who(p).name).join(" and ")} for ${[].concat(r.get).map((p) => who(p).name).join(" and ")}`;
  function effect(r, t) {                                    // extra points for one team, before and during the playoffs
    const diff = r.means[t].map((x, w) => x - means[t][w]), late = new Set(D.playoffWeeks.map((w) => w - D.cut));
    return [0, 1].map((k) => diff.reduce((s, x, w) => s + (late.has(w) === !!k ? x : 0), 0));
  }

  function tradeNodes(r) {
    const a = sideOf(r.give), b = sideOf(r.get), many = r.give.length > 1;
    const row = (x, label, y, fmt) => {
      const best = x === y || x == null || y == null ? 0 : x > y ? 1 : 2;
      const c = (v, i) => el("span", { class: best === i ? "best" : "" }, v == null ? "n/a" : fmt(v));
      return [c(x, 1), label, c(y, 2)];
    };
    const arrow = el("span", {});
    arrow.innerHTML = '<svg viewBox="0 0 24 24" aria-label="for"><path d="M4 9h14l-4-4M20 15H6l4 4"/></svg>';
    const half = (list, whose) => el("div", { class: "p" }, el("span", { class: "faces" }, list.map((p) => face(p, true))), ...list.map((p) => el("b", {}, who(p).name)), el("small", {}, whose));
    const duel = el("section", { class: "card" },
      el("div", { class: "versus" }, half(r.give, "Yours"), arrow, half(r.get, name(r.them))),
      el("table", { class: "duel" }, el("tbody", {}, [
        row(a.average, "Season average", b.average, one), row(a.rate, "Team games played", b.rate, pct), row(a.mean, "Projected per game", b.mean, one),
        row(a.games, "Playoff games", b.games, String), row(a.chance, "Chance to play each one", b.chance, pct),
        row(a.points, "Expected playoff points", b.points, (v) => Math.round(v).toString()),
      ].map((cells) => el("tr", {}, cells.map((c) => el("td", {}, c)))))));
    const [m1, m2] = effect(r, S.team), [t1, t2] = effect(r, r.them), me = S.team;
    const both = card("What each team gets", "Extra points with the trade, using each team's whole roster.", null, table(["", "You", name(r.them)], [
      ["Points until the playoffs", signed(m1), signed(t1)], ["Points in the playoffs", signed(m2), signed(t2)],
      ["Title odds", `${pct(odds[me].title)} → ${pct(r.odds[me].title)}`, `${pct(odds[r.them].title)} → ${pct(r.odds[r.them].title)}`]]));
    const make = btn("Pretend it happened", () => { rosters = r.rosters; moves.push([r.give, r.get]); solve(); Object.assign(S, { give: [], get: [] }); ask("Who wins now?"); }, true);
    return [duel, both, acts(make, btn("Change it", () => { Object.assign(S, { with: r.them, give: r.give.slice(), get: r.get.slice() }); go("trade"); }))];
  }

  // Sitting in the other manager's chair.
  function theirView(r) {
    const a = sideOf(r.give), b = sideOf(r.get), gap = a.average != null && b.average != null ? b.average - a.average : 0, [t1, t2] = effect(r, r.them), n = name(r.them);
    if (gap > 2 * r.give.length) return `**${n} should say no.** They give up ${one(gap)} more points a game on season average.`;
    if (t1 + t2 >= 0 && t2 >= 0 && r.theirGain > -0.004) return `**${n} have a reason to say yes.** It looks even on paper, and they come out ${Math.round(t1 + t2) > 0 ? `${Math.round(t1 + t2)} points better over the season` : "no worse"}.`;
    if (t1 > 0) return `**${n} gain now and pay later.** They get ${Math.round(t1)} more points before the playoffs and ${Math.abs(Math.round(t2))} ${t2 < 0 ? "fewer" : "more"} in them. Their title odds go from ${pct(odds[r.them].title)} to ${pct(r.odds[r.them].title)}.`;
    return `**${n} lose out.** It may look even on paper, but their title odds go from ${pct(odds[r.them].title)} to ${pct(r.odds[r.them].title)}. Don't count on a yes.`;
  }

  function verdict(r) {
    const g = r.gain, a = sideOf(r.give), b = sideOf(r.get), now = odds[S.team].title, next = r.odds[S.team].title;
    const them = r.get.length > 1 ? "The two you get" : who(r.get[0]).name, s = r.get.length > 1 ? "" : "s", is = s ? "is" : "are", has = s ? "has" : "have";
    let t = Math.abs(g) < 0.008 ? `**For you it barely matters: ${pct(now)} before, ${pct(next)} after.** A change this small is inside the simulator's own noise.`
      : g > 0 ? `**Good for you. Your title odds go from ${pct(now)} to ${pct(next)}.**` : `**Bad for you. Your title odds drop from ${pct(now)} to ${pct(next)}.**`;
    if (Math.abs(g) >= 0.008) {
      const why = [];
      if (Math.abs(b.mean - a.mean) > 1.5) why.push(`project${s} ${one(Math.abs(b.mean - a.mean))} points a game ${b.mean > a.mean ? "better" : "worse"}`);
      if (Math.abs(b.chance - a.chance) > 0.04) why.push(`${is} ${b.chance > a.chance ? "more" : "less"} likely to be on the court in the playoffs`);
      if (b.games !== a.games) why.push(`${has} ${Math.abs(b.games - a.games)} ${b.games > a.games ? "more" : "fewer"} playoff game${Math.abs(b.games - a.games) > 1 ? "s" : ""}`);
      if (why.length) t += ` ${them} ${why.length > 1 ? why.slice(0, -1).join(", ") + " and " + why[why.length - 1] : why[0]}.`;
    }
    for (const pid of [...r.get, ...r.give]) { const h = hurtText(who(pid)); if (h) t += ` ${who(pid).name} is ${h}.`; }
    return t;
  }

  function judge(q, t, extra) {
    const t0 = performance.now(), r = lists(E.judge(L, rosters, means, odds, S.team, t, N));
    reply(q, [ran(`Played it out ${N.toLocaleString("en-US")} times with the trade in ${Math.round(performance.now() - t0)} ms`), say(verdict(r)), say(theirView(r)), ...tradeNodes(r), extra || null].filter(Boolean));
  }

  // Even trades first go through the other manager's eyes. Only then, what is best for you.
  function search(only) {
    const play = (t) => lists(E.judge(L, rosters, means, odds, S.team, t, N)), gone = (pid) => /^out/i.test(hurtText(who(pid)));
    // Nobody wants to be offered your injured player, and a player with no return date is a coin toss.
    const ok = (t) => (only == null || t.them === only) && !hurtText(who(t.give)) && !(gone(t.get) && !who(t.get).back);
    const pool = E.evenTrades(rosters, S.team), done = E.fairTrades(rosters, means, S.team, 10, ok).map(play).filter((r) => r.gain > 0.008).sort((a, b) => b.gain - a.gain);
    const fair = done.filter((r) => r.theirGain > -0.004), seen = new Set(fair.map((r) => r.give[0] + r.get[0]));
    const hard = pool.filter((t) => ok(t) && !seen.has(t.give + t.get)).slice(0, 5).map(play).filter((r) => r.gain > 0.008).sort((a, b) => b.gain - a.gain);
    return { best: fair[0] || hard[0] || null, fair: fair.length > 0, more: fair.slice(1, 4), hard: (fair.length ? hard : hard.slice(1)).slice(0, 3), looked: pool.filter(ok).length };
  }
  function askBest(q, only) {
    if (D.noTrades) return reply(q, [say("**Your league's trade deadline has passed.** You can still type a trade to see what it would have done.")]);
    const t0 = performance.now(), { best, fair, more, hard, looked } = search(only);
    const log = ran(`Looked at ${looked} even trades${only == null ? "" : " with " + name(only)}, from both sides, in ${Math.round(performance.now() - t0)} ms`);
    if (!best) return reply(q, [log, say("**Stay put.** Among trades that look even to both sides, none of them moves your title odds by more than noise."), acts(btn("Build one yourself", () => go("trade")))]);
    const link = (r) => [el("button", { type: "button", onclick: () => ask(tradeName(r)) }, tradeName(r).slice(6)), name(r.them), pts(r.gain), pts(r.theirGain)];
    reply(q, [log, say(`**${tradeName(best).replace(/\.$/, "")}.** ${fair ? "It helps you and does not hurt them." : "I found nothing that helps both teams, so this one is better for you than for them."}`), say(verdict(best)), say(theirView(best)), ...tradeNodes(best),
      more.length ? card("Also good for both", "Change in title odds, in points.", null, table(["Trade", "With", "You", "Them"], more.map(link))) : null,
      hard.length ? card("Better for you, harder to sell", "Even on paper, but the other team ends up worse.", null, table(["Trade", "With", "You", "Them"], hard.map(link))) : null].filter(Boolean));
  }

  // What usually follows five games far from a regular's season average, over 11 past seasons (results/streaks.json,
  // exam seasons): cold ones scored 95% of their average and 45% more than in the cold games, hot ones 5% over
  // their average and 24% under the hot games. The projection already lands close to both (within 2%).
  const STREAKS = { cold: 0.75, hot: 1.3, coldNext: 0.95, coldBounce: 45, hotNext: 1.05, hotFade: 24, size: 25 };
  function streakNote(p) {
    if (p.recent == null || p.average == null || !p.regular || p.average < STREAKS.size) return null;
    const r = p.recent / p.average, last = `${one(p.recent)} points a game in his last five, ${one(p.average)} on the season`;
    if (r <= STREAKS.cold) return `**A bad week, not a bad player.** ${last}. Regulars this far under their average scored ${pct(STREAKS.coldNext)} of it in their next ten games, ${STREAKS.coldBounce}% more than in the bad week. Dropping him for a bad week is usually a mistake. The ${one(p.mean)} above already counts it.`;
    if (r >= STREAKS.hot) return `**A good week, not a new player.** ${last}. Regulars this far over their average scored ${STREAKS.hotFade}% less than that in their next ten games, still ${Math.round((STREAKS.hotNext - 1) * 100)}% over their average. Go by the ${one(p.mean)} above, not by the last week.`;
    return null;
  }

  function askPlayer(q, pid) {
    const p = who(pid), t = teamOf(pid), f = E.playoff(pid), v = Object.entries(E.values(pid)).map(([d, x]) => [+d, x]);
    const weeks = E.left.map((w) => ({ w, g: v.filter(([d]) => D.weeks[w].includes(d)) }));
    const health = p.hurt ? `is ${hurtText(p)}` : p.back ? `is out until about ${date(p.back)}` : p.out ? "is listed as out by ESPN" : !p.games ? "has not played yet" : p.streak === 0 ? "played in his team's last game" : `has missed his team's last ${p.streak} game${p.streak > 1 ? "s" : ""}`;
    const owner = t === S.team ? "your roster" : t < 0 ? "nobody's roster" : name(t);
    reply(q, [el("div", { class: "pair" }, face(pid, true)), say(`**${p.name} projects at ${one(p.mean)} points a game.** He is on ${owner}, averages ${p.average == null ? "n/a" : one(p.average)} this season and ${health}. In the playoff weeks he has ${f.games} games and about a ${pct(f.chance)} chance to play each one.`),
      streakNote(p) ? say(streakNote(p)) : null,
      range(p),
      card("Expected points by fantasy week", "Games on the schedule times the chance he plays them.", null,
        lines({ x: weeks.map((k) => date(D.weeks[k.w][0])), min: 0, max: Math.ceil(Math.max(...weeks.map((k) => k.g.reduce((s, g) => s + g[1], 0))) / 50) * 50, yTicks: [0, 50, 100, 150, 200].filter((y) => y <= Math.ceil(Math.max(...weeks.map((k) => k.g.reduce((s, g) => s + g[1], 0))) / 50) * 50),
          yText: String, text: (n) => Math.round(n) + " points", xLabel: (d) => "Week of " + d, alt: `Expected points each week for ${p.name}`,
          series: [{ name: p.name, color: ACCENT, values: weeks.map((k) => k.g.reduce((s, g) => s + g[1], 0)) }] }),
        () => table(["Week of", "Games", "Expected points"], weeks.map((k) => [date(D.weeks[k.w][0]), k.g.length, Math.round(k.g.reduce((s, g) => s + g[1], 0))]))),
      t === S.team ? acts(btn("Find me a trade", () => ask("Find me a trade"))) : null].filter(Boolean));
  }

  function askRoster(q) {
    reply(q, [say(`**${name(S.team)}: ${rosters[S.team].length} players.** Pick one to see his outlook.`),
      card("Your roster", "Projected points per game, and the chance he plays each playoff game.", null, el("div", { class: "rows" }, sorted(S.team).map((p) => playerRow(p, one(who(p).mean), pct(E.playoff(p).chance), { onclick: () => toPlayer(p) }))))]);
  }
  function askTrust(q) { reply(q, [...recordLead().map(say), thisSeason() ? say(thisSeason()) : null, acts(btn("See all the evidence", () => go("how"), true))].filter(Boolean)); }

  // ---------- how it works ----------
  const pct1 = (x) => (x * 100).toFixed(1) + "%", num = (x) => x.toLocaleString("en-US");
  const won = (k) => Math.round((B.trades.before + B.trades[k].title.mean) * B.trades.teams) / B.trades.teams;   // whole titles, so rounding does not add up
  function recordLead() {
    const c = B.title.calibration.full.reduce((x, y) => (Math.abs(y.said - 1 / 3) < Math.abs(x.said - 1 / 3) ? y : x));
    return [`**When it says ${pct(c.said)}, it happens ${pct(c.won)} of the time.** That comes from ${num(B.title.leagues)} made-up leagues played on ${B.tested_on.length} real seasons, from ${B.tested_on[0]} to ${B.tested_on[B.tested_on.length - 1]}. For each one it only learned from the seasons before.`,
      `In those seasons, teams that made the best trade it found won ${pct1(won("full"))} of titles instead of ${pct1(B.trades.before)}. When the trade also had to be good for the other team, ${pct1(won("full_both"))}.`];
  }
  function thisSeason() {
    const c = NOW && NOW.check;
    if (!c) return "";
    const better = c.mondays.filter((m) => m.model < m.average).length;
    return `**This season so far:** it said players would be there for ${pct1(c.said)} of ${num(c.games)} games, and they were there for ${pct1(c.played)}. Its points were closer than the season average on ${better} of ${c.mondays.length} Mondays.`;
  }
  function paintHow() {
    const t = B.title, tr = B.trades, a = B.availability, n = B.tested_on.length, from = NOW ? NOW.learned_from : null;
    const cal = (k) => t.calibration[k].map((x) => ({ said: x.said, got: x.won, n: x.n }));
    const calMax = Math.ceil(Math.max(...["full", "pace"].flatMap((k) => t.calibration[k]).flatMap((x) => [x.said, x.won])) * 10) / 10;
    const trade = (label, k, on) => ({ name: label, value: won(k), text: pct1(won(k)), color: on ? ACCENT : MUTE, on,
      tip: [[pts(tr[k].title.mean) + " points", "change in title odds"], [`${pts(tr[k].title.low)} to ${pts(tr[k].title.high)}`, "95% range"], [`${tr[k].title.seasons_up} of ${n}`, "seasons better off"], [pts(tr[k].their_title.mean) + " points", "for the other team"]] });
    const hits = [["full", "This model"], ["learned", "Without opponents, teammates and rest"], ["model", "The formula alone"], ["average", "Season averages, all healthy"], ["pace", "Scoring pace"], ["standings", "The standings"], ["equal", "Blind pick"]];
    const list = (items, ordered) => el(ordered ? "ol" : "ul", { class: ordered ? "steps" : "limits" }, items.map((x) => el("li", {}, bold(x))));
    const miss = NOW && NOW.check ? NOW.check.mondays : [];
    $("how").replaceChildren(...[
      el("div", {}, el("h1", {}, "How it works"), el("p", { class: "lead" }, `It plays the rest of your season ${num(N)} times and counts who wins. Here is what goes in, and how often it has been right.`)),
      el("h2", {}, "What it is based on"),
      card("Five things, and no opinions", null, null, list([
        NOW ? `**This season:** ${num(NOW.games)} box scores, up to ${new Date(NOW.date + "T12:00:00Z").toLocaleDateString("en-US", { month: "long", day: "numeric", timeZone: "UTC" })}. They are added every morning.` : "**This season's box scores**, added every morning.",
        from ? `**Its own past mistakes:** ${num(from.rows)} forecasts of players in ${from.seasons} seasons since ${from.first}, compared with what happened next.` : "**Its own past mistakes** since 1997.",
        "**The NBA calendar:** who plays on which day, and how many games each player has in your playoffs.",
        "**ESPN's injury list,** read again every time you open this page.",
        "**Your league:** rosters, results, scoring, lineup spots and playoff format.",
      ])),
      el("h2", {}, "What it does with that"),
      card("Every time you open it", null, null, list([
        "**Guesses each player's points** from this season, his latest minutes and last season.",
        "**Corrects itself.** It knows when that guess tends to be too high or too low, because it has seen it go wrong in past seasons. It does not chase last week's surprises. That was tested, and it made things worse.",
        "**Gives everybody a chance to miss games.** A healthy player today is far from certain in March.",
        "**Looks at each game:** the opponent, home or away, and which teammates are out.",
        "**Sets the best lineup** for every team, every day.",
        "**Plays the season again and again** with the luck real leagues have. That is why even a favourite rarely goes above 30%.",
      ], true)),
      el("h2", {}, "Can you trust it?"),
      ...recordLead().map(say), thisSeason() ? say(thisSeason()) : null,
      miss.length > 1 ? card("This season, graded every morning", "Average miss per game since each Monday's forecast, in fantasy points. Lower is better.", [["This model", ACCENT, "line"], ["Season average", SECOND, "line"]],
        lines({ x: miss.map((m) => dateOf(NOW.monday, m.day)), min: 0, max: 8, yTicks: [0, 2, 4, 6, 8], yText: String, text: (v) => v.toFixed(2), height: 220, xLabel: (d) => "Forecast of " + d, alt: "Average miss of each Monday's forecast this season",
          series: [{ name: "Season average", color: SECOND, values: miss.map((m) => m.average) }, { name: "This model", color: ACCENT, values: miss.map((m) => m.model) }] }),
        () => table(["Forecast of", "This model", "Season average"], miss.map((m) => [dateOf(NOW.monday, m.day), m.model.toFixed(2), m.average.toFixed(2)]))) : null,
      card("Does 30% mean 30%?", `${num(t.forecasts)} title forecasts against what happened. On the dashed line is honest. Under it is overconfident.`,
        [["This model", ACCENT, "dot"], ["Same simulator, fed each team's scoring pace", SECOND, "dot"]],
        calibration({ series: [{ name: "Scoring pace", color: SECOND, points: cal("pace") }, { name: "This model", color: ACCENT, points: cal("full") }], max: calMax, ticks: [0, .2, .4, .6, .8].filter((v) => v <= calMax), text: pct, xTitle: "Forecast said", yTitle: "Really won", alt: "Calibration of title odds" }),
        () => table(["Model said", "Really won", "Forecasts"], t.calibration.full.map((x) => [pct(x.said), pct(x.won), num(x.n)]))),
      card("Do its trades win titles?", `${num(tr.teams)} teams each made one trade in week ${tr.week + 1}, then played out the real season. Every trade looked even on paper. Bars show titles won.`, null,
        bars([{ name: "No trade", value: tr.before, text: pct1(tr.before), color: MUTE }, trade("Random even trade", "random"), trade("Rule of thumb", "simple"), trade("Good for both teams", "full_both", true), trade("Best for you", "full", true)], Math.max(...["random", "simple", "full_both", "full"].map(won)) * 1.05),
        () => table(["", "You", "The other team", "Found one"], [["Random even trade", "random"], ["Rule of thumb", "simple"], ["Good for both teams", "full_both"], ["Best for you", "full"]].map(([l, k]) => [l, pts(tr[k].title.mean), pts(tr[k].their_title.mean), pct(tr[k].made)]))),
      card("How often did its favourite win?", "Share of leagues won by the team each method ranked first.", null,
        bars(hits.map(([k, label]) => ({ name: label, value: t.overall[k].favourite_won, text: pct(t.overall[k].favourite_won), color: k === "full" ? ACCENT : MUTE, on: k === "full" }))),
        () => table(["Method", "Favourite won", "Log loss"], hits.map(([k, label]) => [label, pct1(t.overall[k].favourite_won), t.overall[k].log_loss.toFixed(3)]))),
      card("Who still plays months from now?", "Players who are healthy on the day of the forecast, before the learning step.", [["Forecast", ACCENT, "line"], ["Really played", SECOND, "line"]],
        lines({ x: a.healthy_today.map((h) => h.weeks_ahead), min: .5, max: 1, yTicks: [.5, .6, .7, .8, .9, 1], yText: pct, text: pct, tickWidth: 44, xTitle: "Weeks ahead", yTitle: "Share of games played", height: 280, xLabel: (w) => `${w} week${w > 1 ? "s" : ""} ahead`, alt: "Share of games played by weeks ahead",
          series: [{ name: "Really played", color: SECOND, values: a.healthy_today.map((h) => h.played) }, { name: "Forecast", color: ACCENT, values: a.healthy_today.map((h) => h.said) }] }),
        () => table(["Season", "Forecast", "Really played"], Object.entries(a.by_season).map(([y, r]) => [y, pct(r.said), pct(r.played)]))),
      el("h2", {}, "What it does not know"),
      card("Read this before you blame it", null, null, list([
        `**The real sample is ${n} seasons.** The ${num(t.leagues)} leagues share the same players, so every range here counts a season once.`,
        "**Only the first version had a clean exam.** The learning step, the opponents, the teammates, the rest rule and the substitutes came later and were graded on the same seasons. This season is the clean test, and it is graded here every morning.",
        `**Trades do not always help.** Its best ones helped in ${tr.full.title.seasons_up} of ${n} seasons. The ones that suit both teams added ${pts(tr.full_both.title.mean)} points, which luck alone could do.`,
        `**The last two seasons prove little.** On 2024-25 and 2025-26 its best trades added ${pts(B.tuning_trades.full.title.mean)} points of title odds and a simple rule of thumb ${pts(B.tuning_trades.simple.title.mean)}, but it was tuned on those seasons.`,
        `**Old data has holes.** ESPN lost every Chicago and New Orleans game from 2012-13 to 2017-18.`,
        "**Return dates are ESPN's guess, and they slip.** In the first lists I saved, players made the first game after their date about 4 times in 10. The page counts on less than the date says, sized on a few days of lists, and it will be sized again. A night off is not an injury: a player listed for rest counts as healthy from his date.",
        "**Favourites may win a little less often than it says.** Over fourteen seasons, teams it gave 25% or more won about 3 points less often than that. Read a 30% as a little under 30%.",
        "**It is only part coach.** It knows the defence a player faces, home or away, and which regulars around him are out. Not rotations, minutes limits or who guards whom.",
        "**Rosters stay frozen in the odds.** They do not count the pickups you or your rivals will make.",
        "**It can't read people.** \"Good for both\" means the numbers are good for both. The other manager may still say no.",
      ])),
      NOW ? el("h2", {}, "What you can ask") : null,
      D ? card("Try one", "Names and teams can be any in your league.", null, el("div", { class: "stack", style: "gap:14px" }, filled().map(([h, qs]) => el("div", {}, el("p", { class: "note-line", style: "margin-bottom:8px" }, h), acts(...qs.map((x) => btn(x, () => ask(x)))))))) : null,
    ].filter(Boolean));
  }

  // ---------- understanding the question ----------
  const names = (data) => Object.entries(data.players).map(([pid, p]) => {
    const full = plain(p.name), parts = full.split(" ").filter((x) => !/^(jr|sr|ii|iii|iv)\.?$/.test(x));
    return { pid, full, last: parts.slice(1).join(" ") || full, first: parts[0] };
  });
  let index = [];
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
    if (!q || !D) return;
    hideSuggest();
    const { found, unclear, guessed } = players(q), t = plain(q), mineP = found.filter((p) => teamOf(p) === S.team), theirs = found.filter((p) => teamOf(p) >= 0 && teamOf(p) !== S.team);
    if (unclear) return reply(q, [say(`**Which ${who(unclear.same[0]).name.split(" ").slice(1).join(" ")}?** More than one plays in this league.`),
      acts(...unclear.same.map((pid) => btn(`${who(pid).name}, ${teamOf(pid) === S.team ? "yours" : name(teamOf(pid))}`, () => ask(plain(q).replace(new RegExp(`(^| )${unclear.word}(?= |$)`), "$1" + who(pid).name)))))]);
    if (mineP.length && theirs.length) {
      const them = teamOf(theirs[0]), get = theirs.filter((p) => teamOf(p) === them).slice(0, 2), n = Math.min(2, mineP.length, get.length);
      const extra = found.length > 2 * n ? say(`I weigh one for one or two for two, both from the same team, so I used ${[...mineP.slice(0, n), ...get.slice(0, n)].map((p) => who(p).name).join(", ")}.`)
        : guessed ? say(`I took that as ${who(guessed).name}, the one on your team.`) : null;
      return judge(q, { them, give: mineP.slice(0, n), get: get.slice(0, n) }, extra);
    }
    if (found.length >= 2) return reply(q, [say(mineP.length ? `**Those players are all on your team.** Name one of yours and one from another team.` : `**None of those players is yours.** You are ${name(S.team)}. Name one of your players and one from another team.`), acts(btn("Build a trade", () => go("trade"), true))]);
    if (found.length === 1 && !/trade|swap|deal/.test(t)) return askPlayer(q, found[0]);
    if (found.length === 1) { const o = teamOf(found[0]); Object.assign(S, o === S.team ? { give: [found[0]], get: [] } : { with: o, give: [], get: [found[0]] }); return go("trade"); }
    const rival = D.names.findIndex((n, i) => i !== S.team && plain(n) && (" " + t + " ").includes(" " + plain(n) + " "));
    if (/pickup|pick up|waiver|stream|free agent/.test(t)) return go("pickups");
    if (/based|data|how does|how do you|source|work/.test(t)) return go("how");
    if (/hurt|injur|news/.test(t)) return go("news");
    if (/week|matchup/.test(t)) return askWeek(q);
    if (/trust|accura|backtest|right|track record|reliab|believe|good is/.test(t)) return askTrust(q);
    if (/trade|swap|deal|improve|better|find/.test(t)) return askBest(q, rival < 0 ? null : rival);
    if (/roster|my team|my players|squad/.test(t)) return askRoster(q);
    if (/teams|rosters/.test(t)) return go("teams");
    if (/win|odds|chance|title|who|favou?rite|champion|playoff/.test(t)) return askOdds(q);
    reply(q, menu("I don't know that one. These I do:"));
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

  // ---------- leagues ----------
  // What ESPN says is turned into team names, rosters and scores. Only that is kept, and only in this browser.
  let asked = null;
  const KEY = "league", sets = (k, v) => (v instanceof Set ? [...v] : v);
  const closeSide = () => $("side").classList.remove("open");
  function remember() { try { mine ? localStorage.setItem(KEY, JSON.stringify(mine, sets)) : localStorage.removeItem(KEY); } catch (e) { /* private window */ } }
  function recall() {
    try {
      const m = JSON.parse(localStorage.getItem(KEY));
      if (!m.data.players[m.data.leagues[0].rosters[0][0]].id) return null;      // saved by an older version
      for (const pid in m.data.players) m.data.players[pid].slots = new Set(m.data.players[pid].slots);
      return m;
    } catch (e) { return null; }
  }
  const season = () => (NOW ? Promise.resolve(NOW) : new Promise((ok, no) => {
    const fail = () => no(new Espn.Problem("This copy has no player data for the current season. Run: python -m title_odds live"));
    document.head.append(el("script", { src: `data/now.js?${new Date().toISOString().slice(0, 13)}`, onload: () => (window.NOW ? ok(NOW = window.NOW) : fail()), onerror: fail }));
  }));
  const note = (text, bad) => { $("link-note").textContent = text; $("link-note").classList.toggle("bad", !!bad); };
  const failed = (e) => { if (!(e instanceof Espn.Problem)) console.error(e); note(e instanceof Espn.Problem ? e.message : "I could not read that league. Something in it is different from the ones I know.", true); };

  function paintLeagues() {
    const item = (title, sub, on, go2, add) => el("button", { class: "league" + (add ? " add" : ""), type: "button", "aria-current": String(on), onclick: go2 }, title, sub ? el("small", {}, sub) : null);
    $("leagues").replaceChildren(...[
      mine ? item(mine.data.title, mine.team < 0 ? "" : mine.data.names[mine.team], D === mine.data, () => { open(mine.data, Math.max(0, mine.team)); go("home"); }) : null,
      demo ? item("Demo league", "made up", D === demo, showDemo) : null,
      item(mine ? "Change league" : "Connect your league", "", false, showConnect, true)].filter(Boolean));
  }
  // The demo starts as its second favourite: something to play for, and something to fix.
  function showDemo() { open(demo, 0); S.team = byOdds()[1]; go("home"); }
  function showConnect() {
    asked = null;
    $("private").hidden = true;
    note("No password, no account. Your league stays in this browser.");
    $("connect-acts").replaceChildren(...[demo ? btn("Look around a demo league", showDemo) : null,
      mine ? btn("Forget this league", () => { const was = D === mine.data; mine = null; remember(); if (was && demo) open(demo, 0); showConnect(); }) : null].filter(Boolean));
    $("link").value = mine ? mine.link : "";
    go("connect");
  }
  function finish(raw, open2) {
    const data = Espn.convert(Espn.check(raw), NOW), same = mine && mine.id === asked.id ? mine.data.teamIds[mine.team] : null;
    mine = { id: asked.id, link: asked.link, open: !!open2, data, team: data.teamIds.indexOf(asked.team || same) };
    remember();
    open(data, Math.max(0, mine.team));
    if (mine.team >= 0) return go("home");
    reply(`Connected: ${data.title}`, [say("**Which team is yours?**"), acts(...data.names.map((n, t) => btn(n, () => { pickTeam(t); go("home"); })))]);
  }
  function pickTeam(t) {
    S.team = t;
    if (mine && D === mine.data) { mine.team = t; remember(); }
    reset();
    $("thread").replaceChildren();
  }
  function showPrivate() {
    $("espn").href = `https://fantasy.espn.com/basketball/${asked.team ? "team" : "league"}?leagueId=${asked.id}${asked.team ? `&teamId=${asked.team}` : ""}&seasonId=${NOW.year}`;
    $("mark").href = Espn.bookmark(location.href.split("#")[0].split("?")[0]);
    $("private").hidden = false;
  }
  async function connect(link) {
    $("link-go").disabled = true;
    $("private").hidden = true;
    note("Reading your league…");
    try {
      asked = { link, ...Espn.parseLink(link) };
      await season();
      const raw = await Espn.read(asked.id, NOW.year);
      if (raw) return finish(raw, true);
      note("");
      showPrivate();
    } catch (e) { failed(e); } finally { $("link-go").disabled = false; }
  }
  function handed(link, league) { try { asked = { link, ...Espn.parseLink(link) }; finish(league); } catch (e) { failed(e); } }
  const apple = /Mac|iPhone|iPad/.test(navigator.platform);
  for (const [id, mac, other] of [["k0", "⌘⇧B", "Ctrl+Shift+B"], ["k-all", "⌘A", "Ctrl+A"], ["k-copy", "⌘C", "Ctrl+C"], ["k-paste", "⌘V", "Ctrl+V"]]) $(id).textContent = apple ? mac : other;
  let peek = null;                                           // the small window with the league's data
  function pasted(text) {
    try {
      const raw = Espn.parsePaste(text);
      if (!asked || asked.id !== String(raw.id)) asked = { link: `https://fantasy.espn.com/basketball/league?leagueId=${raw.id}`, id: String(raw.id), team: null };
      if (peek) peek.close();
      peek = null;
      finish(raw);
    } catch (e) { failed(e); }
  }
  const looksRight = (text) => text.length > 1000 && text.includes('"schedule"');
  const keys = $("k-all").textContent + " and then " + $("k-copy").textContent;
  async function take() {
    let text;
    try { text = await navigator.clipboard.readText(); } catch (e) { return note(`This browser did not let me look. Press ${$("k-paste").textContent} instead.`, true); }
    if (looksRight(text) || /not authorized/i.test(text)) pasted(text);
    else note(`Your league is not copied yet. In the small window press ${keys}, then come back.`, true);
  }
  function openPeek() {
    const w = 520, h = 560;
    peek = window.open(Espn.url(asked.id, NOW.year), "league", `width=${w},height=${h},left=${screenX + outerWidth - w - 30},top=${screenY + 110}`);
    note(`In the small window press ${keys}. Then come back here.`);
  }
  $("raw").addEventListener("click", openPeek);
  $("take").addEventListener("click", take);
  // Once the browser has said yes, coming back with the league copied is enough.
  addEventListener("focus", async () => {
    if (!peek || S.page !== "connect") return;
    try {
      if ((await navigator.permissions.query({ name: "clipboard-read" })).state !== "granted") return;
      const text = await navigator.clipboard.readText();
      if (peek && looksRight(text)) pasted(text);
    } catch (e) { /* not every browser has this: the button and the keys still work */ }
  });
  addEventListener("paste", (e) => {
    const text = e.clipboardData.getData("text");
    if (S.page !== "connect" || text.length < 1000 && !/not authorized/i.test(text)) return;
    e.preventDefault();
    season().then(() => pasted(text)).catch(failed);
  });
  if (matchMedia("(pointer: coarse)").matches) { $("quick").hidden = $("again").hidden = true; $("slow").open = true; }
  $("mark").addEventListener("click", (e) => { e.preventDefault(); note("Drag it, don't click it. It works from your bookmarks bar."); });
  // Opened from here, so the bookmark knows which page to hand the league to.
  $("espn").addEventListener("click", (e) => {
    const tab = window.open($("espn").href, "_blank");
    if (!tab) return;
    e.preventDefault();
    Espn.receive(tab, handed);
    note("Now click the Title Odds bookmark in the ESPN tab.");
  });
  $("link-form").addEventListener("submit", (e) => { e.preventDefault(); connect($("link").value); });
  // A private league can only be read again by the person, so Update goes straight to the small window.
  $("update").addEventListener("click", () => {
    const link = mine.link, closed = !mine.open;
    showConnect();
    if (!closed) return connect(link);
    asked = { link, ...Espn.parseLink(link) };
    showPrivate();
    openPeek();
  });

  $("team").addEventListener("change", (e) => { pickTeam(+e.target.value); go(S.page); });
  for (const b of document.querySelectorAll("[data-go]")) b.addEventListener("click", () => go(b.dataset.go));
  $("open-side").addEventListener("click", () => { $("side").classList.add("open"); $("close-side").focus(); });
  $("close-side").addEventListener("click", closeSide);
  $("scrim").addEventListener("click", closeSide);
  addEventListener("keydown", (e) => { if (e.key === "Escape") closeSide(); });

  const dark = () => document.documentElement.dataset.theme !== "light";
  const paintTheme = () => { $("theme").querySelector("span").textContent = dark() ? "Light mode" : "Dark mode"; };
  $("theme").addEventListener("click", () => {
    const next = dark() ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) { /* private window */ }
    paintTheme();
  });


  // ---------- start ----------
  $("film").addEventListener("loadedmetadata", () => { $("film").hidden = false; });
  $("film").addEventListener("canplay", () => { if (!matchMedia("(prefers-reduced-motion: reduce)").matches) $("film").play().catch(() => {}); }, { once: true });
  async function start() {
    paintTheme();
    const [first, ...flags] = decodeURIComponent(location.hash.slice(1)).split("&");
    try {
      await season();
      if (NOW.demo) demo = Espn.convert(NOW.demo, NOW);
    } catch (e) { showConnect(); return failed(e); }
    mine = recall();
    const incoming = first === "connect" && window.opener;
    if (first === "demo" && demo) { showDemo(); if (flags[0]) go(flags[0]); }
    else if (mine && !incoming) { open(mine.data, Math.max(0, mine.team)); go("home"); }
    else showConnect();
    if ($("film").hidden) $("film").load();
    if (incoming) {
      note("Waiting for your league…");
      Espn.receive(window.opener, handed);
    } else if (mine && mine.open && mine.data.today !== demoDay()) connectQuietly();
    Espn.injuries(NOW).then((h) => {
      hurt = h;
      if (demo && D !== demo) { const keep = D; D = demo; applyInjuries(); D = keep; }
      if (!D) return;
      if (applyInjuries() && !moves.length) { E = new TitleOdds.Engine(D); solve(); }
      if (["home", "news", "teams"].includes(S.page)) go(S.page);
    }).catch(() => {});
    if (matchMedia("(hover: hover)").matches && S.page === "connect") $("link").focus();
  }
  const demoDay = () => NOW.day;
  async function connectQuietly() {                          // a public league, opened again on another day
    try { asked = { link: mine.link, ...Espn.parseLink(mine.link) }; const raw = await Espn.read(asked.id, NOW.year); if (raw && D === mine.data) finish(raw, true); } catch (e) { /* keep what we had */ }
  }
  start();
})();
