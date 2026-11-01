/* The portal's page: reads the embedded data, searches and filters as you type, draws the cards and the lineage graph.
 *
 * All the DOM code is here. The markup of a card comes from PortalFilters.renderCard, which escapes every value, so
 * the only strings put in the page with innerHTML are that escaped markup. Opened from disk: no fetch, no server.
 */
(function () {
  "use strict";

  const GRAPH_UNAVAILABLE =
    "The lineage graph needs internet access; each card's Reads and Read by list the same links.";
  const GRAPH_FAILED = "The lineage graph could not be drawn; each card's Reads and Read by list the same links.";
  const COPIED_MS = 1500;
  const TEXT_INPUTS = new Set(["text", "search", "email", "url", "tel", "password", "number", ""]);

  const $ = (id) => document.getElementById(id);
  const data = JSON.parse($("portal-data").textContent);
  const search = PortalSearch.create(data);
  const F = PortalFilters;

  const box = $("q");
  const app = $("app");
  const graph = $("graph");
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

  function graphMessage(text) {
    const p = document.createElement("p");
    p.className = "none";
    p.textContent = text;
    graph.replaceChildren(p);
  }

  function graphUnavailable() {
    graphMessage(GRAPH_UNAVAILABLE);
  }

  // The graph sits above the cards, so drawing it moves them: keep a card address in view.
  function keepAnchor() {
    const parsed = F.parseHash(location.hash);
    if (anchored && parsed.card) scrollToCard(parsed.card);
  }

  async function drawGraph() {
    if (typeof mermaid === "undefined") return graphUnavailable();
    const source = document.createElement("pre");
    source.className = "mermaid";
    source.textContent = data.graph;
    graph.replaceChildren(source);
    try {
      const dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
      mermaid.initialize({
        startOnLoad: false,
        securityLevel: "strict",
        theme: dark ? "dark" : "default",
        flowchart: { useMaxWidth: true, htmlLabels: false },
      });
      await mermaid.run({ nodes: [source] });
      keepAnchor();
    } catch (e) {
      graphMessage(GRAPH_FAILED);
    }
  }

  window.PortalUI = { graphUnavailable };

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

  update();
  readAddress();
  if (document.readyState === "complete") drawGraph();
  else window.addEventListener("load", drawGraph); // the Mermaid script loads after this one
})();
