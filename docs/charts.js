// Small hand-made charts. Every one has a hover readout and a table behind the "Table" button.
(function (root) {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const tip = document.getElementById("tip");

  function el(tag, props, ...kids) {
    const n = document.createElement(tag);
    for (const k in props || {}) {
      if (k === "class") n.className = props[k];
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), props[k]);
      else if (k === "style") n.style.cssText = props[k];
      else if (props[k] !== undefined && props[k] !== false) n.setAttribute(k, props[k] === true ? "" : props[k]);
    }
    n.append(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false));
    return n;
  }
  function svg(tag, props, text) {
    const n = document.createElementNS(NS, tag);
    for (const k in props) n.setAttribute(k, props[k]);
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function showTip(e, title, rows) {
    tip.replaceChildren(title ? el("div", { class: "t" }, title) : "", ...rows.map(([value, name, color]) =>
      el("div", { class: "r" }, color ? el("i", { style: `background:${color}` }) : null, el("b", {}, value), el("span", {}, name || ""))));
    tip.hidden = false;
    const b = tip.getBoundingClientRect(), x = e.clientX ?? e.x, y = e.clientY ?? e.y;
    tip.style.left = Math.max(8, Math.min(innerWidth - b.width - 8, x + 14)) + "px";
    tip.style.top = (y + b.height + 22 > innerHeight ? y - b.height - 12 : y + 16) + "px";
  }
  const hideTip = () => { tip.hidden = true; };
  addEventListener("scroll", hideTip, true);

  // Hover and keyboard focus give the same readout.
  function readout(node, title, rows) {
    node.addEventListener("pointermove", (e) => showTip(e, title, rows));
    node.addEventListener("pointerleave", hideTip);
    node.addEventListener("focus", () => { const r = node.getBoundingClientRect(); showTip({ x: r.left + r.width / 2, y: r.top }, title, rows); });
    node.addEventListener("blur", hideTip);
    return node;
  }

  function table(head, rows, me) {
    return el("div", { class: "table-wrap", tabindex: 0, role: "region", "aria-label": "Data table" }, el("table", {}, el("thead", {}, el("tr", {}, head.map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, rows.map((r, i) => el("tr", { class: i === me ? "me" : "" }, r.map((c) => el("td", {}, c)))))));
  }

  function card(title, sub, legend, chart, data) {
    const box = el("div", {}, chart);
    const btn = data && el("button", { class: "toggle", type: "button", "aria-pressed": "false", onclick: () => {
      const on = btn.getAttribute("aria-pressed") !== "true";
      btn.setAttribute("aria-pressed", on);
      btn.textContent = on ? "Chart" : "Table";
      box.replaceChildren(on ? data() : chart);
      if (!on && chart.redraw) chart.redraw();
    } }, "Table");
    return el("section", { class: "card" },
      el("div", { class: "card-head" }, el("div", {}, el("h3", {}, title), sub ? el("p", { class: "sub" }, sub) : null), btn),
      legend && legend.length ? el("div", { class: "legend" }, legend.map(([name, color, kind]) =>
        el("span", {}, el("i", { class: kind || "", style: `background:${color}` }), name))) : null, box);
  }

  // Horizontal bars. rows: [{name, note, value, text, color, on, tip}] or null for a gap.
  function bars(rows, max) {
    const top = max || Math.max(...rows.filter(Boolean).map((r) => r.value));
    return el("div", { class: "bars" }, rows.flatMap((r) => r === null ? [el("div", { class: "gap" })] : [
      el("div", { class: "name" + (r.on ? " on" : "") }, r.name, r.note ? el("br", {}) : null, r.note ? el("small", {}, r.note) : null),
      readout(el("div", { class: "track", tabindex: 0, "aria-label": `${r.name}: ${r.text}` },
        el("div", { class: "fill", style: `width:calc((100% - 64px) * ${Math.max(0, r.value) / top});background:${r.color || "var(--mute)"}` }),
        el("div", { class: "val" }, r.on ? el("b", {}, r.text) : r.text)), r.name, r.tip || [[r.text, "", r.color || "var(--mute)"]]),
    ]));
  }

  function responsive(draw, height) {
    const box = el("div", { class: "plot" });
    let last = 0;
    box.redraw = () => { const w = box.clientWidth; if (w && w !== last) { last = w; box.replaceChildren(draw(w, height)); } };
    new ResizeObserver(box.redraw).observe(box);
    return box;
  }

  function axes(s, o) {
    const { x0, x1, y0, y1, X, Y } = o;
    for (const t of o.yTicks) {
      s.append(svg("line", { x1: x0, x2: x1, y1: Y(t), y2: Y(t), stroke: "var(--grid)" }));
      s.append(svg("text", { x: x0 - 8, y: Y(t) + 4, "text-anchor": "end" }, o.yText(t)));
    }
    for (const t of o.xTicks) s.append(svg("text", { x: X(t), y: y0 + 20, "text-anchor": "middle" }, o.xText(t)));
    if (o.xTitle) s.append(svg("text", { x: (x0 + x1) / 2, y: y0 + 40, "text-anchor": "middle", class: "name" }, o.xTitle));
    if (o.yTitle) s.append(svg("text", { x: x0 - o.left + 2, y: y1 - 14, class: "name" }, o.yTitle));
  }

  // Lines over time. series: [{name, color, values, on, label}]
  function lines(o) {
    return responsive((w, h) => {
      const left = o.left || 44, right = o.right ?? 16, x0 = left, x1 = w - right, y1 = 30, y0 = h - (o.xTitle ? 48 : 30);
      const n = o.x.length, X = (i) => x0 + (x1 - x0) * i / (n - 1), Y = (v) => y0 - (y0 - y1) * (v - o.min) / (o.max - o.min);
      const s = svg("svg", { height: h, viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": o.alt });
      const step = Math.ceil(n / Math.max(2, Math.floor((x1 - x0) / (o.tickWidth || 62))));
      axes(s, { ...o, left, x0, x1, y0, y1, X, Y, xTicks: o.x.map((_, i) => i).filter((i) => i % step === 0), xText: (i) => o.x[i] });
      for (const r of o.series) {
        const d = r.values.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join("");
        s.append(svg("path", { d, fill: "none", stroke: r.color, "stroke-width": r.thin ? 1.25 : 2, "stroke-linejoin": "round", "stroke-linecap": "round", opacity: r.thin ? .75 : 1 }));
      }
      for (const r of o.series) if (!r.thin) {
        const i = n - 1;
        s.append(svg("circle", { cx: X(i), cy: Y(r.values[i]), r: 4, fill: r.color, stroke: "var(--card)", "stroke-width": 2 }));
        if (r.label) s.append(svg("text", { x: X(i) + 10, y: Y(r.values[i]) + 4, class: r.on ? "strong" : "name" }, r.label));
      }
      const hair = svg("line", { y1, y2: y0, stroke: "var(--mute)", visibility: "hidden" }), dots = svg("g", {});
      const hit = svg("rect", { x: x0 - 10, y: 0, width: x1 - x0 + 20, height: h, fill: "transparent", tabindex: 0, "aria-label": "Use left and right arrows to read values" });
      let at = n - 1;
      const show = (i, e) => {
        at = i;
        hair.setAttribute("x1", X(i)); hair.setAttribute("x2", X(i)); hair.setAttribute("visibility", "visible");
        const list = o.series.slice().sort((a, b) => b.values[i] - a.values[i]);
        dots.replaceChildren(...list.filter((r) => !r.thin).map((r) => svg("circle", { cx: X(i), cy: Y(r.values[i]), r: 4, fill: r.color, stroke: "var(--card)", "stroke-width": 2 })));
        showTip(e, (o.xLabel || ((t) => t))(o.x[i]), list.map((r) => [o.text(r.values[i]), r.name, r.color]));
      };
      const off = () => { hair.setAttribute("visibility", "hidden"); dots.replaceChildren(); hideTip(); };
      hit.addEventListener("pointermove", (e) => show(Math.max(0, Math.min(n - 1, Math.round((e.clientX - s.getBoundingClientRect().left - x0) / (x1 - x0) * (n - 1)))), e));
      hit.addEventListener("pointerleave", off); hit.addEventListener("blur", off);
      hit.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        const r = s.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, at + (e.key === "ArrowLeft" ? -1 : 1)));
        show(i, { x: r.left + X(i), y: r.top + y1 });
      });
      s.append(hair, dots, hit);
      return s;
    }, o.height || 260);
  }

  // Said against happened. Dots on the diagonal mean an honest forecast.
  function calibration(o) {
    return responsive((w, h) => {
      const left = 48, x0 = left, x1 = w - 16, y1 = 30, y0 = h - 48, m = o.max;
      const X = (v) => x0 + (x1 - x0) * v / m, Y = (v) => y0 - (y0 - y1) * v / m;
      const s = svg("svg", { height: h, viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": o.alt });
      axes(s, { ...o, left, x0, x1, y0, y1, X, Y, yTicks: o.ticks, xTicks: o.ticks, yText: o.text, xText: o.text });
      s.append(svg("line", { x1: X(0), y1: Y(0), x2: X(m), y2: Y(m), stroke: "var(--ink-2)", "stroke-width": 1.5, "stroke-dasharray": "6 4" }));
      s.append(svg("text", { x: X(m * .92) - 8, y: Y(m * .92) - 4, "text-anchor": "end", class: "name" }, "Perfect"));
      for (const r of o.series) {
        s.append(svg("path", { d: r.points.map((p, i) => `${i ? "L" : "M"}${X(p.said)} ${Y(p.got)}`).join(""), fill: "none", stroke: r.color, "stroke-width": 2, "stroke-linejoin": "round" }));
        for (const p of r.points) {
          s.append(svg("circle", { cx: X(p.said), cy: Y(p.got), r: 4.5, fill: r.color, stroke: "var(--card)", "stroke-width": 2 }));
          const hit = svg("circle", { cx: X(p.said), cy: Y(p.got), r: 13, fill: "transparent", tabindex: 0, "aria-label": `${r.name}: said ${o.text(p.said)}, happened ${o.text(p.got)}` });
          s.append(readout(hit, r.name, [[o.text(p.said), "said"], [o.text(p.got), "happened"], [p.n.toLocaleString("en-US"), "forecasts"]]));
        }
      }
      return s;
    }, o.height || 320);
  }

  root.Charts = { el, svg, card, bars, lines, calibration, table };
})(window);
