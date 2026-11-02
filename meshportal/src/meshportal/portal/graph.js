/* The lineage graph's rules: pure functions, no DOM (lineage-graph, door 1).
 *
 * `create(data)` reads `data.graph` (a bubble per domain, a node per contract version or external feed, an edge per
 * input) and answers what the graph shows for a search (`shown`), what a hover or a selection lights
 * (`neighbourhood`, `chain`, `domainChain`), where each node starts (`rowPlaces`) and where the forces take it
 * (`layout`). `field` and `outline` give a domain's bubble; the panels and the legend are built here as escaped
 * markup, and `style` is the Cytoscape stylesheet. ui.js only draws what these return. Node runs this file in the
 * page tests (meshportal/tests/test_portal_graph.py), so it must not touch `document` or `window`.
 */
(function (global) {
  "use strict";

  const F = global.PortalFilters;
  const esc = F.esc;

  const COLOURS = ["wheat crust", "raspberry jam", "pistachio", "mint icing", "blueberry"];
  const ROWS = { step: 150, gap: 220, row: 230 };
  const FORCES = {
    charge: 600, sameCharge: 0.5, link: 0.25, sameLength: 100, crossLength: 200, cohesion: 0.5, stretch: 5,
    apart: 0.2, gap: 40, center: 0.006, flow: 0.004, decay: 0.42, cool: 0.02, settled: 0.004, maxSteps: 2000,
    spacing: 75, spread: 0.5,
  }; // prettier-ignore
  const FIELD = { reach: 120, push: 70, against: 1.4, threshold: 0.75, cell: 7 };

  const byText = (a, b) => (a < b ? -1 : a > b ? 1 : 0); // the same order in every browser and in Node
  const mean = (values) => values.reduce((a, v) => a + v, 0) / values.length;

  /* --- the bubble: a field around a domain's dots ---------------------------------------------------------------- */

  const kernel = (d2, R) => (d2 >= R * R ? 0 : (1 - d2 / (R * R)) ** 2);

  // Each dot {x, y, r} of the domain adds (1 - d²/R²)² within R = 120 + r; each other shown dot takes away 1.4 times
  // the same within R = 70 + r. The bubble is where the sum passes 0.75: it bulges at each dot, thins between them
  // and keeps other domains' dots outside.
  function field(members, others, x, y) {
    let f = 0;
    for (const m of members) f += kernel((x - m.x) ** 2 + (y - m.y) ** 2, FIELD.reach + m.r);
    for (const o of others) f -= FIELD.against * kernel((x - o.x) ** 2 + (y - o.y) ** 2, FIELD.push + o.r);
    return f;
  }

  function inside(members, others, x, y) {
    return field(members, others, x, y) > FIELD.threshold;
  }

  // The box a domain's bubble can reach: no point outside it is inside the bubble.
  function reach(members) {
    const R = Math.max(...members.map((m) => FIELD.reach + m.r));
    return {
      x1: Math.min(...members.map((m) => m.x)) - R,
      x2: Math.max(...members.map((m) => m.x)) + R,
      y1: Math.min(...members.map((m) => m.y)) - R,
      y2: Math.max(...members.map((m) => m.y)) + R,
    };
  }

  // Marching squares over that box: each cell's inside part as a polygon (`fill`, [[x, y], ...]) and each crossing
  // as a segment of the rim (`rim`, [x1, y1, x2, y2]).
  function outline(members, others) {
    const H = FIELD.cell;
    const T = FIELD.threshold;
    const { x1, x2, y1, y2 } = reach(members);
    const near = others.filter((o) => o.x > x1 - 200 && o.x < x2 + 200 && o.y > y1 - 200 && o.y < y2 + 200);
    const cols = Math.ceil((x2 - x1) / H) + 1;
    const rows = Math.ceil((y2 - y1) / H) + 1;
    const v = new Float64Array(cols * rows);
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) v[j * cols + i] = field(members, near, x1 + i * H, y1 + j * H);
    const lerp = (a, b, va, vb) => a + ((T - va) / (vb - va)) * (b - a);
    const fill = [];
    const rim = [];
    for (let j = 0; j < rows - 1; j++) {
      for (let i = 0; i < cols - 1; i++) {
        const x = x1 + i * H;
        const y = y1 + j * H;
        const c = [
          [x, y, v[j * cols + i]],
          [x + H, y, v[j * cols + i + 1]],
          [x + H, y + H, v[(j + 1) * cols + i + 1]],
          [x, y + H, v[(j + 1) * cols + i]],
        ];
        const ins = c.map((p) => p[2] > T);
        if (!ins.some(Boolean)) continue;
        const poly = [];
        const cuts = [];
        for (let k = 0; k < 4; k++) {
          const a = c[k];
          const b = c[(k + 1) % 4];
          if (ins[k]) poly.push([a[0], a[1]]);
          if (ins[k] !== ins[(k + 1) % 4]) {
            const q = [lerp(a[0], b[0], a[2], b[2]), lerp(a[1], b[1], a[2], b[2])];
            poly.push(q);
            cuts.push(q);
          }
        }
        fill.push(poly);
        for (let k = 0; k + 1 < cuts.length; k += 2) rim.push([cuts[k][0], cuts[k][1], cuts[k + 1][0], cuts[k + 1][1]]);
      }
    }
    return { fill, rim };
  }

  /* --- the graph ------------------------------------------------------------------------------------------------- */

  function create(data) {
    const g = data.graph;
    const nodes = g.nodes;
    const edges = g.edges;
    const domains = g.domains;
    const byId = new Map(nodes.map((n) => [n.id, n]));
    const cards = new Map(data.cards.map((c) => [c.key, c]));
    const info = data.domains || {};

    // The domains take the five colours in name order; a sixth starts again at the first.
    const slot = (domain) => (domains.indexOf(domain) % COLOURS.length) + 1;

    const degree = new Map(nodes.map((n) => [n.id, 0]));
    const ups = new Map(nodes.map((n) => [n.id, []]));
    for (const e of edges) {
      degree.set(e.source, degree.get(e.source) + 1);
      degree.set(e.target, degree.get(e.target) + 1);
      ups.get(e.target).push(e.source);
    }
    const size = (id) => 16 + 6 * Math.sqrt(degree.get(id));

    // A node's depth: the longest path to it from a node that reads nothing.
    const depths = new Map();
    function depth(id, seen = new Set()) {
      if (depths.has(id)) return depths.get(id);
      if (seen.has(id)) return 0; // lineage has no cycle, but a broken mesh must not hang the page
      seen.add(id);
      const d = Math.max(0, ...ups.get(id).map((u) => depth(u, seen) + 1));
      depths.set(id, d);
      return d;
    }

    // A domain's products move and sit together; an external feed, or a product with no domain, sits on its own.
    const inBubble = (id) => !byId.get(id).external && Boolean(byId.get(id).domain);
    const group = (id) => (inBubble(id) ? `d:${byId.get(id).domain}` : `x:${id}`);
    const groupName = (key) => (key.startsWith("d:") ? key.slice(2) : byId.get(key.slice(2)).name);
    const members = new Map();
    for (const n of nodes) {
      const k = group(n.id);
      if (!members.has(k)) members.set(k, []);
      members.get(k).push(n.id);
    }
    const groupDepth = new Map([...members].map(([k, ids]) => [k, mean(ids.map((id) => depth(id)))]));

    /* --- what the search shows --- */

    // The matches, each node a match reads or that reads a match (the context), the edges with a match at one end,
    // and the bubbles that hold a shown node.
    function shown(matchIds) {
      const matches = new Set(matchIds.filter((id) => byId.has(id)));
      const context = new Set();
      const shownEdges = [];
      edges.forEach((e, i) => {
        const s = matches.has(e.source);
        const t = matches.has(e.target);
        if (!s && !t) return;
        shownEdges.push(i);
        if (!s) context.add(e.source);
        if (!t) context.add(e.target);
      });
      const ids = nodes.map((n) => n.id).filter((id) => matches.has(id) || context.has(id));
      return {
        matches: ids.filter((id) => matches.has(id)),
        context: ids.filter((id) => context.has(id)),
        nodes: ids,
        edges: shownEdges,
        domains: domains.filter((d) => ids.some((id) => inBubble(id) && byId.get(id).domain === d)),
      };
    }

    function all() {
      return shown(nodes.filter((n) => !n.external).map((n) => n.id));
    }

    // A selection that a search or filter hides is cleared: a product or feed id, or `d:<domain>`.
    function keepSelection(selected, view) {
      if (!selected) return null;
      if (selected.startsWith("d:")) return view.domains.includes(selected.slice(2)) ? selected : null;
      return view.nodes.includes(selected) ? selected : null;
    }

    // `lit` restricted to what `view` shows; the whole graph without one.
    function within(lit, view) {
      if (!view) return { nodes: [...lit.nodes].sort(byText), edges: [...lit.edges].sort((a, b) => a - b) };
      const ns = new Set(view.nodes);
      const es = new Set(view.edges);
      return {
        nodes: [...lit.nodes].filter((id) => ns.has(id)).sort(byText),
        edges: [...lit.edges].filter((i) => es.has(i)).sort((a, b) => a - b),
      };
    }

    // Hover: the node, its direct neighbours and the edges that touch it.
    function neighbourhood(id, view) {
      const es = new Set(view ? view.edges : edges.map((_, i) => i));
      const lit = { nodes: new Set([id]), edges: new Set() };
      edges.forEach((e, i) => {
        if (!es.has(i) || (e.source !== id && e.target !== id)) return;
        lit.edges.add(i);
        lit.nodes.add(e.source);
        lit.nodes.add(e.target);
      });
      return within(lit, view);
    }

    // Selection: everything the node reads from and everything that reads from it, directly or not, worked out on
    // the whole lineage, and the edges on paths through it: into a node of its upstream side, or out of a node of its
    // downstream side. An edge between the two sides that skips the node is not on its lineage.
    function chain(id, view) {
      const grow = (from, to) => {
        const seen = new Set([id]);
        for (let grew = true; grew; ) {
          grew = false;
          for (const e of edges) {
            if (seen.has(e[from]) && !seen.has(e[to])) {
              seen.add(e[to]);
              grew = true;
            }
          }
        }
        return seen;
      };
      const up = grow("target", "source");
      const down = grow("source", "target");
      const lit = { nodes: new Set([...up, ...down]), edges: new Set() };
      edges.forEach((e, i) => {
        if (up.has(e.target) || down.has(e.source)) lit.edges.add(i);
      });
      return within(lit, view);
    }

    // A domain: its products, every edge into or out of them, and the nodes at the other ends.
    function domainChain(domain, view) {
      const own = new Set(nodes.filter((n) => inBubble(n.id) && n.domain === domain).map((n) => n.id));
      const lit = { nodes: new Set(own), edges: new Set() };
      edges.forEach((e, i) => {
        if (!own.has(e.source) && !own.has(e.target)) return;
        lit.edges.add(i);
        lit.nodes.add(e.source);
        lit.nodes.add(e.target);
      });
      return within(lit, view);
    }

    /* --- where nodes start, and the forces --- */

    // Rows by depth: a bubble or an external feed sits in the row of the floor of its shown nodes' mean depth; groups
    // in a row side by side in name order; products in a bubble by depth, then label; empty rows close up.
    function rowPlaces(ids) {
      const groups = new Map();
      for (const id of ids) {
        const k = group(id);
        if (!groups.has(k)) groups.set(k, []);
        groups.get(k).push(id);
      }
      const rows = new Map();
      for (const [k, ks] of groups) {
        const r = Math.floor(mean(ks.map((id) => depth(id))));
        ks.sort((a, b) => depth(a) - depth(b) || byText(byId.get(a).label, byId.get(b).label));
        if (!rows.has(r)) rows.set(r, []);
        rows.get(r).push([groupName(k), ks]);
      }
      const places = {};
      [...rows.keys()]
        .sort((a, b) => a - b)
        .forEach((r, row) => {
          const line = rows.get(r).sort((a, b) => byText(a[0], b[0]));
          const width = line.reduce((w, [, ks]) => w + (ks.length - 1) * ROWS.step, 0) + ROWS.gap * (line.length - 1);
          let x = -width / 2;
          for (const [, ks] of line) {
            ks.forEach((id, i) => (places[id] = { x: x + i * ROWS.step, y: row * ROWS.row, row }));
            x += (ks.length - 1) * ROWS.step + ROWS.gap;
          }
        });
      return places;
    }

    // Obsidian's forces: edges pull their ends together, nodes push apart, a domain's products hold together, domains
    // keep clear of each other, a light pull keeps upstream above downstream. No randomness: the same start settles to
    // the same place.
    function layout() {
      const P = FORCES;
      const sim = new Map(); // id -> {x, y, vx, vy, fixed}
      let view = { nodes: [], edges: [] };
      let alpha = 0;
      let target = 0;

      // A node shown before keeps its place; one the last view did not show starts at its row place, even when a
      // filter had shown it earlier.
      function show(next, reset) {
        const before = new Set(view.nodes);
        view = next;
        const places = rowPlaces(view.nodes);
        for (const id of view.nodes) {
          if (!reset && before.has(id)) continue;
          sim.set(id, { x: places[id].x, y: places[id].y, vx: 0, vy: 0, fixed: false });
        }
        alpha = Math.max(alpha, reset ? 1 : 0.8);
      }

      function step() {
        const ns = view.nodes.map((id) => [id, sim.get(id)]);
        for (let i = 0; i < ns.length; i++) {
          for (let j = i + 1; j < ns.length; j++) {
            const a = ns[i][1];
            const b = ns[j][1];
            const same = group(ns[i][0]) === group(ns[j][0]); // a domain's own dots barely push
            let dx = b.x - a.x;
            let dy = b.y - a.y;
            if (dx * dx + dy * dy < 1) {
              dx = 0.5;
              dy = (i + j) % 2 ? 0.5 : -0.5; // two dots on one spot part the same way every time
            }
            const f = (P.charge * (same ? P.sameCharge : 1) * alpha) / Math.max(dx * dx + dy * dy, 400) / 10;
            a.vx -= dx * f;
            a.vy -= dy * f;
            b.vx += dx * f;
            b.vy += dy * f;
          }
        }
        for (const i of view.edges) {
          const e = edges[i];
          const a = sim.get(e.source);
          const b = sim.get(e.target);
          const same = group(e.source) === group(e.target);
          const dx = b.x + b.vx - a.x - a.vx;
          const dy = b.y + b.vy - a.y - a.vy;
          const d = Math.hypot(dx, dy) || 1;
          const l = ((d - (same ? P.sameLength : P.crossLength)) / d) * alpha * P.link;
          b.vx -= dx * l * 0.5;
          b.vy -= dy * l * 0.5;
          a.vx += dx * l * 0.5;
          a.vy += dy * l * 0.5;
        }
        const boxes = new Map();
        for (const [id, s] of ns) {
          const k = group(id);
          const r = size(id) / 2 + 80;
          const b = boxes.get(k) || { x1: Infinity, y1: Infinity, x2: -Infinity, y2: -Infinity, members: [] };
          b.x1 = Math.min(b.x1, s.x - r);
          b.x2 = Math.max(b.x2, s.x + r);
          b.y1 = Math.min(b.y1, s.y - r - 26); // room for the bubble's name
          b.y2 = Math.max(b.y2, s.y + r);
          b.members.push(s);
          boxes.set(k, b);
        }
        // A domain holds together: a spring between every two of its dots, resting at sameLength and five times
        // stiffer when stretched, so its bubble stays one piece and its labels keep apart.
        for (const b of boxes.values()) {
          for (let i = 0; i < b.members.length; i++) {
            for (let j = i + 1; j < b.members.length; j++) {
              const a = b.members[i];
              const c = b.members[j];
              const dx = c.x - a.x;
              const dy = c.y - a.y;
              const d = Math.hypot(dx, dy) || 1;
              const l = ((d - P.sameLength) / d) * alpha * P.cohesion * (d > P.sameLength ? P.stretch : 1);
              c.vx -= dx * l * 0.5;
              c.vy -= dy * l * 0.5;
              a.vx += dx * l * 0.5;
              a.vy += dy * l * 0.5;
            }
          }
        }
        // ... and keeps apart: two of its dots closer than `spacing` push apart, not cooled, since four or more dots
        // cannot all rest sameLength apart and the springs would squeeze some pair below the floor (cookie-identity,
        // tested with 4 and 5 dots; past 5 dots a domain can still drift beyond the 150 ceiling).
        for (const b of boxes.values()) {
          for (let i = 0; i < b.members.length; i++) {
            for (let j = i + 1; j < b.members.length; j++) {
              const a = b.members[i];
              const c = b.members[j];
              const dx = c.x - a.x;
              const dy = c.y - a.y;
              const d = Math.hypot(dx, dy) || 1;
              if (d >= P.spacing) continue;
              const l = ((P.spacing - d) / d) * P.spread;
              c.vx += dx * l * 0.5;
              c.vy += dy * l * 0.5;
              a.vx -= dx * l * 0.5;
              a.vy -= dy * l * 0.5;
            }
          }
        }
        const list = [...boxes.values()];
        for (let i = 0; i < list.length; i++) {
          for (let j = i + 1; j < list.length; j++) {
            const A = list[i];
            const B = list[j];
            const ox = Math.min(A.x2, B.x2) - Math.max(A.x1, B.x1) + P.gap;
            const oy = Math.min(A.y2, B.y2) - Math.max(A.y1, B.y1) + P.gap;
            if (ox <= 0 || oy <= 0) continue;
            const horizontal = ox < oy;
            const push = (horizontal ? ox : oy) * P.apart; // not cooled: two domains never settle overlapping
            const sx = horizontal ? Math.sign(A.x1 + A.x2 - (B.x1 + B.x2)) || 1 : 0;
            const sy = horizontal ? 0 : Math.sign(A.y1 + A.y2 - (B.y1 + B.y2)) || 1;
            // each group takes the push as a whole, shared among its dots: equal and opposite, so the two groups
            // part and the graph as a whole does not drift
            for (const s of A.members) {
              s.vx += (sx * push) / A.members.length;
              s.vy += (sy * push) / A.members.length;
            }
            for (const s of B.members) {
              s.vx -= (sx * push) / B.members.length;
              s.vy -= (sy * push) / B.members.length;
            }
          }
        }
        for (const [id, s] of ns) {
          s.vx += -s.x * P.center * alpha;
          s.vy += (groupDepth.get(group(id)) * 150 - 240 - s.y) * P.flow * alpha; // upstream above downstream
        }
        for (const [, s] of ns) {
          if (s.fixed) {
            s.vx = s.vy = 0;
            continue;
          }
          s.vx *= 1 - P.decay;
          s.vy *= 1 - P.decay;
          s.x += s.vx;
          s.y += s.vy;
        }
        alpha += (target - alpha) * P.cool;
      }

      function settle() {
        for (let i = 0; i < P.maxSteps && running(); i++) step();
      }

      function running() {
        return alpha > P.settled || target > 0;
      }

      // A held node follows the pointer and the forces pull its neighbours after it; released, nothing stays pinned.
      function hold(id, x, y) {
        const s = sim.get(id);
        if (!s) return;
        s.fixed = true;
        if (x !== undefined) {
          s.x = x;
          s.y = y;
        }
        target = 0.3;
        alpha = Math.max(alpha, 0.3);
      }

      function release() {
        for (const s of sim.values()) s.fixed = false;
        target = 0;
      }

      // A dragged bubble carries its shown products as one; the forces push the other domains out of its way.
      function moveDomain(domain, dx, dy) {
        for (const id of view.nodes) {
          if (!inBubble(id) || byId.get(id).domain !== domain) continue;
          const s = sim.get(id);
          s.x += dx;
          s.y += dy;
          s.fixed = true;
        }
        target = 0.3;
        alpha = Math.max(alpha, 0.3);
      }

      function positions() {
        const out = {};
        for (const id of view.nodes) out[id] = { x: sim.get(id).x, y: sim.get(id).y };
        return out;
      }

      return {
        show,
        step,
        settle,
        running,
        hold,
        release,
        moveDomain,
        positions,
        pinned: () => [...sim].filter(([, s]) => s.fixed).map(([id]) => id),
        alpha: () => alpha,
      };
    }

    // The shown dots as the bubbles need them: {id, domain, x, y, r}, a domain of null for a dot in no bubble.
    function dots(view, places) {
      return view.nodes.map((id) => ({
        id,
        domain: inBubble(id) ? byId.get(id).domain : null,
        x: places[id].x,
        y: places[id].y,
        r: size(id) / 2,
      }));
    }

    // Each shown domain's dots and the other shown dots, ready for `field` and `outline`.
    function bubbles(view, places) {
      const ds = dots(view, places);
      return view.domains.map((d) => ({
        domain: d,
        slot: slot(d),
        members: ds.filter((p) => p.domain === d),
        others: ds.filter((p) => p.domain !== d),
      }));
    }

    /* --- Cytoscape --- */

    function elements() {
      const out = nodes.map((n) => ({
        group: "nodes",
        data: { id: n.id, label: n.label, size: size(n.id), slot: inBubble(n.id) ? slot(n.domain) : 0 },
        classes: n.external ? "external" : `product${n.status === "deprecated" ? " deprecated" : ""}`,
      }));
      edges.forEach((e, i) => {
        const from = byId.get(e.source);
        out.push({
          group: "edges",
          data: { id: `e${i}`, source: e.source, target: e.target, label: e.input, slot: inBubble(from.id) ? slot(from.domain) : 0 },
        });
      });
      return out;
    }

    /* --- the panels and the legend: escaped markup, as PortalFilters.renderCard builds a card --- */

    const close = `<button type="button" class="close" data-action="close">Close</button>`;

    // A product or feed in a list: selects it while the graph shows it, else goes to its card; a feed is text.
    function entry(id, text, view, suffix) {
      const n = byId.get(id);
      const tail = suffix ? ` <span class="as">${esc(suffix)}</span>` : "";
      if (!n || n.external) return `<li><span class="feed">${esc(text)} (external feed)</span>${tail}</li>`;
      if (view.nodes.includes(id)) {
        return `<li><button type="button" class="entry" data-select="${esc(id)}">${esc(text)}</button>${tail}</li>`;
      }
      return `<li><a class="entry" href="#${esc(n.card)}">${esc(text)}</a>${tail}</li>`;
    }

    function list(title, items, none) {
      return `<h4>${esc(title)}</h4>` + (items.length ? `<ul class="entries">${items.join("")}</ul>` : `<p class="none">${esc(none)}</p>`);
    }

    function productPanel(id, view) {
      const c = cards.get(byId.get(id).card);
      const owners = c.owners.length ? c.owners.join(", ") : "none";
      const fresh = c.ports.map((p) => `<li><code>${esc(p.port)}</code> ${esc(F.freshnessLabel(p.status))}</li>`);
      const reads = c.reads.map((r) => {
        const from = `${r.upstream_id}@${r.upstream_version}`;
        return entry(from, `${r.upstream_id} v${r.upstream_version}`, view, `as ${r.input_name}`);
      });
      const readBy = c.read_by.map((r) => entry(r.key, `${r.consumer_id} v${r.consumer_version}`, view, `as ${r.input_name}`));
      return (
        `<div class="panel-head slot-${slot(c.domain)}"><div><h3>${esc(c.name)}</h3>` +
        `<p class="id"><code>${esc(c.id)}</code> <span class="badge">v${esc(c.version)}</span> ` +
        `<span class="badge status-${esc(c.status)}">${esc(c.status)}</span></p></div>${close}</div>` +
        `<dl class="facts"><dt>Domain</dt><dd>${esc(c.domain)}</dd><dt>Owners</dt><dd>${esc(owners)}</dd>` +
        `<dt>Freshness</dt><dd><ul class="ports">${fresh.join("")}</ul></dd></dl>` +
        `<p class="purpose">${c.purpose ? esc(c.purpose) : '<span class="none">-</span>'}</p>` +
        list("Reads", reads, "nothing") +
        list("Read by", readBy, "nobody") +
        `<p><a class="open" href="#${esc(c.key)}">Open card</a></p>`
      );
    }

    function externalPanel(id, view) {
      const n = byId.get(id);
      const at = n.id.lastIndexOf("@");
      const readBy = edges
        .filter((e) => e.source === id)
        .map((e) => entry(e.target, byId.get(e.target).name, view, `as ${e.input}`));
      return (
        `<div class="panel-head"><div><h3>${esc(n.id.slice(0, at))}</h3>` +
        `<p class="id"><span class="badge">v${esc(n.id.slice(at + 1))}</span> <span class="badge">external feed</span></p>` +
        `</div>${close}</div>` +
        `<p class="purpose">A source outside the mesh, read through an ACL contract.</p>` +
        list("Read by", readBy, "nobody")
      );
    }

    function domainPanel(domain, view) {
      const own = data.cards.filter((c) => c.domain === domain);
      const owners = [...new Set(own.flatMap((c) => c.owners))].sort(byText);
      const domainOf = (key) => (cards.get(key) || {}).domain;
      const from = new Set();
      const feeds = new Set();
      const by = new Set();
      for (const c of own) {
        for (const r of c.reads) {
          if (!r.key) feeds.add(r.upstream_id);
          else if (domainOf(r.key) !== domain) from.add(domainOf(r.key));
        }
        for (const r of c.read_by) if (domainOf(r.key) !== domain) by.add(domainOf(r.key));
      }
      const ports = own.flatMap((c) => c.ports);
      const fresh = ports.filter((p) => p.status.freshness === "fresh").length;
      const domainEntry = (d) =>
        view.domains.includes(d)
          ? `<li><button type="button" class="entry" data-select="d:${esc(d)}">${esc(d)}</button></li>`
          : `<li><span class="entry">${esc(d)}</span></li>`;
      const d = info[domain] || {};
      return (
        `<div class="panel-head slot-${slot(domain)}"><div><h3>${esc(domain)}</h3>` +
        `<p class="id"><span class="badge">domain</span> <span class="badge">${own.length} ${own.length === 1 ? "product" : "products"}</span></p>` +
        `</div>${close}</div>` +
        (d.description ? `<p class="purpose">${esc(d.description)}</p>` : `<p class="none">No README for this domain.</p>`) +
        (d.readme ? `<p class="readme"><a href="${esc(data.root_href + "/" + d.readme)}">${esc(d.readme)}</a></p>` : "") +
        `<dl class="facts"><dt>Owners</dt><dd>${esc(owners.join(", ") || "none")}</dd>` +
        `<dt>Fresh</dt><dd>${fresh} of ${ports.length} ${ports.length === 1 ? "port" : "ports"} fresh at build</dd></dl>` +
        list("Products", own.map((c) => entry(c.key, byId.get(c.key).label, view)), "none") +
        list("Reads from", [...[...from].sort(byText).map(domainEntry), ...[...feeds].sort(byText).map((f) => `<li><span class="feed">${esc(f)} (external feed)</span></li>`)], "only its own sources") +
        list("Read by", [...by].sort(byText).map(domainEntry), "nobody")
      );
    }

    // `selected` is a product or feed id, or `d:<domain>`.
    function panel(selected, view) {
      if (selected.startsWith("d:")) return domainPanel(selected.slice(2), view);
      return byId.get(selected).external ? externalPanel(selected, view) : productPanel(selected, view);
    }

    function legend() {
      const keys = domains.map((d) => {
        const s = slot(d);
        return `<span class="key slot-${s}"><i class="swatch"></i>${esc(d)} · ${esc(COLOURS[s - 1])}</span>`;
      });
      keys.push(
        `<span class="key"><i class="dot hollow"></i>deprecated</span>`,
        `<span class="key"><i class="diamond"></i>external feed</span>`,
        `<span class="key"><i class="dot context"></i>context</span>`,
        `<span class="key">a bigger dot has more edges</span>`,
      );
      return keys.join("");
    }

    return {
      nodes,
      edges,
      domains,
      slot,
      size,
      depth,
      shown,
      all,
      keepSelection,
      neighbourhood,
      chain,
      domainChain,
      rowPlaces,
      layout,
      bubbles,
      elements,
      panel,
      legend,
    };
  }

  /* --- the Cytoscape stylesheet --------------------------------------------------------------------------------- */

  // `c` holds the page's colours and faces as ui.js reads them from the CSS: surface, text, muted, font, display,
  // mono, and hue and tint, each a list of the five domain colours.
  function style(c) {
    const rules = [
      { selector: "node", style: { label: "data(label)", "font-family": c.font, color: c.text, "font-size": 11, "min-zoomed-font-size": 6 } },
      {
        selector: "node.product, node.external",
        style: {
          shape: "ellipse", width: "data(size)", height: "data(size)", "border-width": 2, "border-color": c.surface,
          "text-valign": "bottom", "text-halign": "center", "text-margin-y": 5,
          "text-outline-color": c.surface, "text-outline-width": 2, "text-outline-opacity": 0.85,
        },
      }, // prettier-ignore
      { selector: "node.deprecated", style: { "background-color": c.surface, "border-style": "dashed", "border-width": 2.5, color: c.muted } },
      { selector: "node.external", style: { shape: "diamond", "background-color": c.muted, color: c.muted } },
      {
        selector: "edge",
        style: {
          width: 1.2, "curve-style": "bezier", "target-arrow-shape": "triangle", "arrow-scale": 0.7, opacity: 0.55,
          "line-color": c.muted, "target-arrow-color": c.muted,
          label: "data(label)", "font-size": 9, "font-family": c.mono, color: c.text, "text-opacity": 0,
          "text-background-color": c.surface, "text-background-opacity": 0, "text-background-padding": 2,
        },
      }, // prettier-ignore
      { selector: ".context", style: { opacity: 0.35 } },
      { selector: ".faded", style: { opacity: 0.1 } },
      { selector: "edge.near", style: { opacity: 1, width: 2 } },
      { selector: "edge.lit", style: { opacity: 1, width: 2.6, "z-index": 10, "text-opacity": 1, "text-background-opacity": 0.9 } },
      { selector: "node.lit", style: { opacity: 1 } },
      { selector: "node.picked", style: { "border-color": c.text, "border-width": 3, "font-weight": 700 } },
      { selector: "node.hovered", style: { "font-weight": 700 } },
      { selector: ".hidden", style: { display: "none" } },
    ];
    for (let s = 1; s <= COLOURS.length; s++) {
      const hue = c.hue[s - 1];
      rules.push(
        { selector: `node.product[slot = ${s}]`, style: { "background-color": hue } },
        { selector: `node.deprecated[slot = ${s}]`, style: { "background-color": c.surface, "border-color": hue } },
        { selector: `edge.lit[slot = ${s}], edge.near[slot = ${s}]`, style: { "line-color": hue, "target-arrow-color": hue } },
      );
    }
    return rules;
  }

  global.PortalGraph = { create, style, field, inside, outline, FIELD, COLOURS };
})(globalThis);
