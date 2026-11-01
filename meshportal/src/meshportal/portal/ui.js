/* The portal's page: reads the embedded data, searches and filters as you type, draws the cards and the lineage graph.
 *
 * All the DOM code is here. The markup of a card comes from PortalFilters.renderCard, and that of the graph's panel
 * and legend from PortalGraph, which escape every value, so the only strings put in the page with innerHTML are that
 * escaped markup. The graph is drawn by Cytoscape.js, inlined in the page, at the positions PortalGraph's forces give;
 * the domain bubbles are painted on a canvas under it. Opened from disk: no fetch, no server.
 */
(function () {
  "use strict";

  const GRAPH_FAILED = "The lineage graph could not be drawn; each card's Reads and Read by list the same links.";
  const NO_MATCH = "No product matches.";
  const COPIED_MS = 1500;
  const FIT_PADDING = 90; // room for the bubbles around the dots and their names above
  const ZOOM_STEP = 1.25;
  const TAP_SLOP = { mouse: 4, touch: 8 }; // px a press may wander and stay a tap, as Cytoscape allows on a node
  const TEXT_INPUTS = new Set(["text", "search", "email", "url", "tel", "password", "number", ""]);

  const $ = (id) => document.getElementById(id);
  const data = JSON.parse($("portal-data").textContent);
  const search = PortalSearch.create(data);
  const F = PortalFilters;

  const box = $("q");
  const app = $("app");
  const graph = $("graph");
  const panel = $("panel");
  let G = null;
  try {
    G = PortalGraph.create(data);
  } catch (e) {
    G = null; // the graph says it could not be drawn; the cards do not need it
  }
  let anchored = false; // the page has scrolled itself to a card and the reader has not scrolled since

  /* --- state ----------------------------------------------------------------------------------------------------- */

  function filters() {
    return {
      domain: $("domain").value,
      status: $("status").value,
      pii: $("pii").checked,
      incomplete: $("incomplete").checked,
    };
  }

  function clearAll() {
    box.value = "";
    $("domain").value = "";
    $("status").value = "";
    $("pii").checked = false;
    $("incomplete").checked = false;
  }

  function writeAddress(q) {
    try {
      history.replaceState(null, "", F.formatHash(q) || location.pathname + location.search);
    } catch (e) {
      /* some browsers refuse replaceState on a file: URL; the search still works */
    }
  }

  /* --- rendering ------------------------------------------------------------------------------------------------- */

  function cardsHtml(results, searching) {
    return results.map((r) => F.renderCard(r.card, data, searching ? r.matched : [])).join("");
  }

  // Each card and domain section carries its domain's colour slot: the card is topped with the domain's hue.
  function paintSlots() {
    if (!G) return;
    for (const el of app.querySelectorAll("[data-domain]")) {
      if (G.domains.includes(el.dataset.domain)) el.classList.add(`slot-${G.slot(el.dataset.domain)}`);
    }
  }

  function update() {
    const q = box.value;
    const searching = q.trim() !== "";
    const results = F.apply(search.rank(q), filters());
    const noun = results.length === 1 ? "product" : "products";
    $("count").textContent = `${results.length} of ${data.cards.length} ${noun}`;

    if (results.length === 0) {
      app.innerHTML =
        `<div class="empty"><p>No product matches.</p>` +
        `<button type="button" id="clear">Clear search and filters</button></div>`;
    } else if (searching) {
      app.innerHTML = `<div class="cards ranked">${cardsHtml(results, true)}</div>`;
    } else {
      app.innerHTML = F.groupByDomain(results)
        .map(
          (g) =>
            `<section class="domain" data-domain="${F.esc(g.domain)}"><h2>${F.esc(g.domain || "no domain")}</h2>` +
            `<div class="cards">${cardsHtml(g.results, false)}</div></section>`,
        )
        .join("");
    }
    paintSlots();
    graphUpdate(results.map((r) => r.card.key));
  }

  /* --- the address ----------------------------------------------------------------------------------------------- */

  function scrollToCard(key) {
    const el = $(key);
    if (!el) return false;
    el.scrollIntoView();
    anchored = true;
    return true;
  }

  // A card address shows that card; if a search or filter hides it, they are cleared first.
  function openCard(key) {
    if (!$(key)) {
      clearAll();
      update();
    }
    scrollToCard(key);
  }

  function readAddress() {
    const parsed = F.parseHash(location.hash);
    if (parsed.q !== undefined) {
      box.value = parsed.q;
      update();
    } else if (parsed.card) {
      openCard(parsed.card);
    }
  }

  /* --- copy controls --------------------------------------------------------------------------------------------- */

  function selectText(node) {
    const range = document.createRange();
    range.selectNodeContents(node);
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
  }

  function flash(button, text) {
    button.textContent = text;
    setTimeout(() => {
      button.textContent = "Copy";
    }, COPIED_MS);
  }

  async function copy(button) {
    const pre = button.closest(".snippet").querySelector("pre");
    const text = pre.textContent;
    selectText(pre); // if the clipboard is out of reach, the snippet stays selected for ctrl/cmd+C
    try {
      await navigator.clipboard.writeText(text);
      flash(button, "Copied");
    } catch (e) {
      let done = false;
      try {
        done = document.execCommand("copy");
      } catch (e2) {
        done = false;
      }
      flash(button, done ? "Copied" : "Selected: press ctrl+C");
    }
  }

  /* --- keyboard -------------------------------------------------------------------------------------------------- */

  function inTextField(el) {
    if (!el) return false;
    if (el.isContentEditable || el.tagName === "TEXTAREA" || el.tagName === "SELECT") return true;
    return el.tagName === "INPUT" && TEXT_INPUTS.has((el.getAttribute("type") || "").toLowerCase());
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && selected) {
      select(null);
      return;
    }
    if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || inTextField(e.target)) return;
    e.preventDefault();
    box.focus();
  });

  /* --- events ---------------------------------------------------------------------------------------------------- */

  box.addEventListener("input", () => {
    anchored = false;
    writeAddress(box.value);
    update();
  });
  for (const id of ["domain", "status", "pii", "incomplete"]) $(id).addEventListener("change", update);
  window.addEventListener("hashchange", readAddress);
  for (const type of ["wheel", "touchstart", "keydown", "mousedown"]) {
    window.addEventListener(type, () => (anchored = false), { passive: true });
  }

  app.addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    if (button.id === "clear") {
      clearAll();
      writeAddress("");
      update();
      box.focus();
    } else if (button.classList.contains("copy")) {
      copy(button);
    }
  });

  /* --- the lineage graph ----------------------------------------------------------------------------------------- */

  const reduced = Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  let cy = null;
  let sim = null;
  let view = null; // what the search and filters leave in the graph: PortalGraph's `shown`
  let selected = null; // a product or feed id, or `d:<domain>`
  let frame = 0;
  let fitPending = false; // fit once the forces have mostly placed the nodes, and again when they rest
  let fitAtRest = false;
  let grabbed = null; // the node the pointer holds
  let carried = null; // the domain bubble the pointer carries: {domain, last, moved}
  let overNode = false;
  let shapes = []; // the bubbles as last painted, for the pointer to find

  function graphMessage(text) {
    const p = $("graph-message");
    p.textContent = text;
    p.hidden = !text;
  }

  // The page's colours and faces, read from the CSS so the graph follows the dark and light schemes.
  function css(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function colours() {
    const slots = G.domains.length ? [1, 2, 3, 4, 5] : [];
    return {
      surface: css("--surface"),
      text: css("--text"),
      muted: css("--muted"),
      font: css("--font"),
      display: css("--display"),
      mono: css("--mono"),
      hue: slots.map((s) => css(`--d${s}-hue`)),
      tint: slots.map((s) => css(`--d${s}-tint`)),
    };
  }

  const edgeIndex = (edge) => Number(edge.id().slice(1));

  function place() {
    const at = sim.positions();
    cy.batch(() => {
      for (const id of view.nodes) if (id !== grabbed) cy.getElementById(id).position(at[id]);
    });
  }

  function fit(animate) {
    const eles = cy.elements().not(".hidden");
    if (!eles.length) return;
    if (animate && !reduced) cy.animate({ fit: { eles, padding: FIT_PADDING } }, { duration: 500, easing: "ease-in-out-cubic" });
    else cy.fit(eles, FIT_PADDING);
  }

  function tick() {
    frame = 0;
    sim.step();
    place();
    if (fitPending && sim.alpha() < 0.25) {
      fitPending = false;
      fitAtRest = true;
      fit(true);
    }
    if (sim.running()) frame = requestAnimationFrame(tick);
    else if (fitAtRest) {
      fitAtRest = false;
      fit(true);
    }
  }

  // Let the forces run: frame by frame, or at once when the system asks for reduced motion.
  function heat() {
    if (reduced && !grabbed && !carried) {
      sim.settle();
      place();
      if (fitPending) {
        fitPending = false;
        fit(false);
      }
      return;
    }
    if (!frame) frame = requestAnimationFrame(tick);
  }

  function zoomBy(factor, at) {
    const level = Math.min(cy.maxZoom(), Math.max(cy.minZoom(), cy.zoom() * factor));
    cy.zoom({ level, renderedPosition: at || { x: cy.width() / 2, y: cy.height() / 2 } });
  }

  function applyView() {
    const nodes = new Set(view.nodes);
    const context = new Set(view.context);
    const edges = new Set(view.edges);
    cy.batch(() => {
      cy.elements().removeClass("hidden context");
      cy.nodes().forEach((n) => {
        if (!nodes.has(n.id())) n.addClass("hidden");
        else if (context.has(n.id())) n.addClass("context");
      });
      cy.edges().forEach((e) => {
        if (!edges.has(edgeIndex(e))) e.addClass("hidden");
      });
    });
  }

  // The selection's whole chain lit, everything else faded; nothing selected, everything shown at full strength.
  function light() {
    if (!cy) return;
    cy.batch(() => {
      cy.elements().removeClass("faded lit picked near hovered");
      if (!selected) return;
      const lit = selected.startsWith("d:") ? G.domainChain(selected.slice(2), view) : G.chain(selected, view);
      const nodes = new Set(lit.nodes);
      const edges = new Set(lit.edges);
      cy.nodes().forEach((n) => n.addClass(nodes.has(n.id()) ? "lit" : "faded"));
      cy.edges().forEach((e) => e.addClass(edges.has(edgeIndex(e)) ? "lit" : "faded"));
      if (!selected.startsWith("d:")) cy.getElementById(selected).addClass("picked");
    });
    paintBubbles();
  }

  function renderPanel() {
    const open = Boolean(selected);
    if (open) panel.innerHTML = G.panel(selected, view);
    else panel.replaceChildren();
    if (panel.hidden === !open) return;
    panel.hidden = !open;
    $("graph-layout").classList.toggle("open", open);
    if (cy) cy.resize();
  }

  function select(key) {
    selected = key;
    light();
    renderPanel();
  }

  // The search and filters changed: the graph keeps the matches and their direct neighbours.
  function graphUpdate(keys) {
    if (!G) return;
    const first = view === null;
    view = G.shown(keys);
    if (!cy) return;
    graphMessage(keys.length ? "" : NO_MATCH);
    applyView();
    selected = G.keepSelection(selected, view);
    light();
    renderPanel();
    if (!keys.length) return paintBubbles();
    sim.show(view, first);
    place();
    if (first) fit(false);
    fitPending = true;
    heat();
  }

  function resetLayout() {
    sim.show(view, true);
    place();
    fitPending = true;
    heat();
  }

  /* --- the bubbles: each domain's field outline, painted on a canvas under the graph --- */

  function paintBubbles() {
    const canvas = $("bubbles");
    const ctx = canvas.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    const w = Math.round(canvas.clientWidth * dpr);
    const h = Math.round(canvas.clientHeight * dpr);
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, w, h);
    shapes = [];
    if (!cy || !view || !view.nodes.length) return;
    const at = {};
    for (const id of view.nodes) at[id] = cy.getElementById(id).position();
    shapes = G.bubbles(view, at);
    const z = cy.zoom();
    const pan = cy.pan();
    ctx.setTransform(dpr * z, 0, 0, dpr * z, dpr * pan.x, dpr * pan.y);
    const surface = css("--surface");
    const display = css("--display");
    const anyFaded = cy.nodes(".faded").length > 0;
    for (const b of shapes) {
      const o = PortalGraph.outline(b.members, b.others);
      const fill = new Path2D();
      for (const poly of o.fill) {
        fill.moveTo(poly[0][0], poly[0][1]);
        for (const q of poly.slice(1)) fill.lineTo(q[0], q[1]);
        fill.closePath();
      }
      const rim = new Path2D();
      for (const [x1, y1, x2, y2] of o.rim) {
        rim.moveTo(x1, y1);
        rim.lineTo(x2, y2);
      }
      const hue = css(`--d${b.slot}-hue`);
      const tint = css(`--d${b.slot}-tint`);
      const picked = selected === `d:${b.domain}`;
      const lit = !anyFaded || picked || b.members.some((m) => !cy.getElementById(m.id).hasClass("faded"));
      const contextOnly = b.members.every((m) => cy.getElementById(m.id).hasClass("context"));
      const strength = (lit ? 1 : 0.3) * (contextOnly ? 0.55 : 1);
      ctx.globalAlpha = 0.85 * strength;
      ctx.fillStyle = tint;
      ctx.fill(fill);
      ctx.strokeStyle = tint;
      ctx.lineWidth = 0.8 / z; // closes the hairlines between the cells
      ctx.stroke(fill);
      ctx.globalAlpha = strength;
      ctx.strokeStyle = hue;
      ctx.lineWidth = (picked ? 3.5 : 1.6) / z;
      ctx.stroke(rim);
      const top = Math.min(...b.members.map((m) => m.y - m.r)) - 44;
      const cx = b.members.reduce((a, m) => a + m.x, 0) / b.members.length;
      ctx.font = `700 16px ${display}`;
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.lineWidth = 3 / z;
      ctx.strokeStyle = surface;
      ctx.strokeText(b.domain, cx, top);
      ctx.fillStyle = hue;
      ctx.fillText(b.domain, cx, top);
    }
    ctx.globalAlpha = 1;
  }

  function domainAt(p) {
    const b = shapes.find((s) => PortalGraph.inside(s.members, s.others, p.x, p.y));
    return b ? b.domain : null;
  }

  function modelPoint(ev) {
    const r = graph.getBoundingClientRect();
    const z = cy.zoom();
    const pan = cy.pan();
    return { x: (ev.clientX - r.left - pan.x) / z, y: (ev.clientY - r.top - pan.y) / z };
  }

  /* --- drawing and the gestures --- */

  function drawGraph() {
    try {
      cy = cytoscape({
        container: graph,
        elements: G.elements(),
        style: PortalGraph.style(colours()),
        layout: { name: "preset" },
        userZoomingEnabled: false, // a plain wheel scrolls the page; Ctrl or Cmd with it zooms (below)
        boxSelectionEnabled: false,
        autounselectify: true,
        minZoom: 0.2,
        maxZoom: 3,
      });
      sim = G.layout();
    } catch (e) {
      cy = null;
      graph.replaceChildren();
      graphMessage(GRAPH_FAILED);
      return;
    }
    graphMessage("");
    $("legend").innerHTML = G.legend();

    cy.on("render", paintBubbles);
    cy.on("tap", "node", (e) => select(e.target.id()));
    // an edge counts as the background: a press on one inside a bubble is a press on the bubble
    const onBackground = (e) => e.target === cy || e.target.isEdge();
    cy.on("tap", (e) => {
      if (onBackground(e) && !domainAt(e.position)) select(null);
    });

    // Obsidian's hover: the node, its direct neighbours and the edges between them stand out.
    cy.on("mouseover", "node", (e) => {
      overNode = true;
      graph.style.cursor = "pointer";
      if (selected || grabbed || carried) return;
      const near = G.neighbourhood(e.target.id(), view);
      const nodes = new Set(near.nodes);
      const edges = new Set(near.edges);
      cy.batch(() => {
        cy.nodes().forEach((n) => n.addClass(nodes.has(n.id()) ? "lit" : "faded"));
        cy.edges().forEach((x) => x.addClass(edges.has(edgeIndex(x)) ? "near" : "faded"));
        e.target.addClass("hovered");
      });
      paintBubbles();
    });
    cy.on("mouseout", "node", () => {
      overNode = false;
      graph.style.cursor = "";
      if (selected) return;
      cy.batch(() => cy.elements().removeClass("faded lit near hovered"));
      paintBubbles();
    });

    // A dragged product follows the pointer and its edges pull the rest after it; on release nothing stays pinned.
    // A press that does not move is a selection only: it leaves the forces at rest.
    cy.on("drag", "node", (e) => {
      const p = e.target.position();
      grabbed = e.target.id();
      sim.hold(grabbed, p.x, p.y);
      heat();
    });
    cy.on("free", "node", () => {
      if (!grabbed) return;
      grabbed = null;
      sim.release();
      heat();
    });

    // The bubbles are the page's own: a press inside one selects its domain, a drag inside one carries the domain,
    // and outside every bubble the background pans.
    graph.addEventListener("pointermove", (ev) => {
      if (carried) return;
      const over = domainAt(modelPoint(ev));
      cy.userPanningEnabled(!over);
      if (!overNode) graph.style.cursor = over ? "grab" : "";
    });
    cy.on("tapstart", (e) => {
      if (!onBackground(e)) return;
      const domain = domainAt(e.position);
      if (!domain) return;
      cy.userPanningEnabled(false);
      const touch = Boolean(e.originalEvent && e.originalEvent.type.startsWith("touch"));
      carried = { domain, last: { ...e.position }, from: { ...e.renderedPosition }, slop: TAP_SLOP[touch ? "touch" : "mouse"], moved: false };
    });
    cy.on("tapdrag", (e) => {
      if (!carried) return;
      if (!carried.moved) {
        const r = e.renderedPosition;
        if (Math.hypot(r.x - carried.from.x, r.y - carried.from.y) <= carried.slop) return; // still a tap
        carried.moved = true;
      }
      const dx = e.position.x - carried.last.x;
      const dy = e.position.y - carried.last.y;
      carried.last = { ...e.position };
      sim.moveDomain(carried.domain, dx, dy);
      place();
      heat();
    });
    cy.on("tapend", () => {
      if (!carried) return;
      const { domain, moved } = carried;
      carried = null;
      sim.release();
      cy.userPanningEnabled(true);
      if (!moved) select(`d:${domain}`);
      heat();
    });

    // A plain wheel scrolls the page; Ctrl or Cmd with the wheel, or a trackpad pinch, zooms around the pointer.
    graph.addEventListener(
      "wheel",
      (e) => {
        if (!e.ctrlKey && !e.metaKey) return;
        e.preventDefault();
        const r = graph.getBoundingClientRect();
        zoomBy(Math.exp(-e.deltaY * 0.01), { x: e.clientX - r.left, y: e.clientY - r.top });
      },
      { passive: false },
    );
    let pinchFrom = 1; // Safari reports a trackpad pinch as gesture events, not as a wheel with Ctrl
    graph.addEventListener("gesturestart", (e) => {
      e.preventDefault();
      pinchFrom = cy.zoom();
    });
    graph.addEventListener("gesturechange", (e) => {
      e.preventDefault();
      const r = graph.getBoundingClientRect();
      zoomBy((pinchFrom * e.scale) / cy.zoom(), { x: e.clientX - r.left, y: e.clientY - r.top });
    });

    $("zoom-out").addEventListener("click", () => zoomBy(1 / ZOOM_STEP));
    $("zoom-in").addEventListener("click", () => zoomBy(ZOOM_STEP));
    $("fit").addEventListener("click", () => fit(true));
    $("reset-layout").addEventListener("click", resetLayout);

    if (window.ResizeObserver) {
      new ResizeObserver(() => {
        cy.resize();
        paintBubbles();
      }).observe(graph);
    }
  }

  panel.addEventListener("click", (e) => {
    const target = e.target.closest("[data-select], [data-action], a[href^='#']");
    if (!target) return;
    if (target.dataset.select) {
      select(target.dataset.select);
    } else if (target.dataset.action === "close") {
      select(null);
    } else {
      // a card link: the card opens even when the search or a filter hides it, or the address already names it
      e.preventDefault();
      const key = F.parseHash(target.getAttribute("href")).card;
      if (location.hash === `#${key}`) openCard(key);
      else location.hash = key;
    }
  });

  window.PortalUI = { select };

  /* --- the colour scheme ------------------------------------------------------------------------------------------ */

  // Dark unless the reader picks Light; the choice is remembered in this browser, and the page works without it.
  const THEME_KEY = "bakemesh-portal-theme";

  function storedTheme() {
    try {
      return localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark";
    } catch (e) {
      return "dark"; // storage blocked, e.g. a private window: the default stands
    }
  }

  function setTheme(theme, remember) {
    document.documentElement.setAttribute("data-theme", theme);
    for (const b of $("theme").querySelectorAll("button")) b.setAttribute("aria-pressed", String(b.dataset.themeSet === theme));
    if (remember) {
      try {
        localStorage.setItem(THEME_KEY, theme);
      } catch (e) {
        /* not remembered; this visit still switches */
      }
    }
    if (cy) {
      cy.style(PortalGraph.style(colours()));
      paintBubbles();
    }
  }

  $("theme").addEventListener("click", (e) => {
    const button = e.target.closest("[data-theme-set]");
    if (button) setTheme(button.dataset.themeSet, true);
  });

  /* --- start ----------------------------------------------------------------------------------------------------- */

  $("built").textContent = F.headerText(data);
  for (const d of F.domains(data)) {
    const option = document.createElement("option");
    option.value = option.textContent = d;
    $("domain").append(option);
  }

  // Cards and links sit below the sticky bar: tell the CSS how tall the bar is.
  function measureBar() {
    document.documentElement.style.setProperty("--bar-height", `${$("bar").offsetHeight}px`);
  }
  measureBar();
  if (window.ResizeObserver) new ResizeObserver(measureBar).observe($("bar"));

  setTheme(storedTheme(), false);
  drawGraph();
  update();
  readAddress();
})();
