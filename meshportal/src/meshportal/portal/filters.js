/* The portal's filters, address and card markup: pure functions, no DOM (door 4).
 *
 * `apply` keeps the results that pass the page's filters, in the order given. `parseHash` and `formatHash` map the
 * address to a search (`#q=<words>`) or a card (`#<id>@<version>`). `renderCard` builds one card's HTML with every
 * piece of data escaped; ui.js only puts that string in the page. Node runs this file in the page tests
 * (meshportal/tests/test_portal_page.py and test_portal_script.py), so it must not touch `document` or `window`.
 */
(function (global) {
  "use strict";

  /* --- filters, grouping and the address ------------------------------------------------------------------------- */

  function isIncomplete(card) {
    const d = card.documentation;
    return !d.usage || !d.limitations || !d.tags;
  }

  // The results kept by the filters, in the order they came: domain "" is every domain, status "" every status.
  function apply(results, filters) {
    const { domain = "", status = "", pii = false, incomplete = false } = filters || {};
    return results.filter(({ card }) => {
      if (domain && card.domain !== domain) return false;
      if (status && card.status !== status) return false;
      if (pii && !card.pii) return false;
      if (incomplete && !isIncomplete(card)) return false;
      return true;
    });
  }

  // [{domain, results}] in the order each domain first appears: an empty search lists the domains in order.
  function groupByDomain(results) {
    const groups = [];
    const byDomain = new Map();
    for (const r of results) {
      const domain = r.card.domain || "";
      if (!byDomain.has(domain)) {
        const group = { domain, results: [] };
        byDomain.set(domain, group);
        groups.push(group);
      }
      byDomain.get(domain).results.push(r);
    }
    return groups;
  }

  function decode(text) {
    try {
      return decodeURIComponent(text);
    } catch (e) {
      return text; // a stray % in a hand-typed address
    }
  }

  // "#q=<words>" -> {q}, "#<id>@<version>" -> {card}, anything else -> {}.
  function parseHash(hash) {
    const h = String(hash || "");
    if (h.startsWith("#q=")) return { q: decode(h.slice(3)) };
    const m = /^#(.+@.+)$/.exec(h);
    return m ? { card: decode(m[1]) } : {};
  }

  function formatHash(q) {
    return String(q).trim() === "" ? "" : "#q=" + encodeURIComponent(q);
  }

  function domains(data) {
    return [...new Set(data.cards.map((c) => c.domain).filter(Boolean))].sort();
  }

  function headerText(data) {
    const n = data.cards.length;
    return `Built ${data.built_at}  ·  ${n} ${n === 1 ? "product" : "products"}`;
  }

  /* --- card text ------------------------------------------------------------------------------------------------- */

  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function mark(present) {
    return present ? "✓" : "✗";
  }

  function documentationLine(documentation) {
    return `usage ${mark(documentation.usage)}  limitations ${mark(documentation.limitations)}  tags ${mark(documentation.tags)}`;
  }

  // The verdict as of the build: "fresh" -> "fresh at build", "stale (...)" -> "stale at build (...)".
  function freshnessLabel(status) {
    if (status.freshness === "fresh") return "fresh at build";
    if (status.freshness === "stale") return "stale at build" + status.freshness_detail.slice("stale".length);
    return status.freshness_detail;
  }

  function lastRunText(status) {
    if (status.freshness === "unknown") return "unknown";
    if (status.last_status === null) return "no runs yet";
    return `${status.last_status} ${status.last_finished_at}  ${status.last_published_rows} published, ${status.last_quarantined_rows} quarantined`;
  }

  function href(data, path) {
    return data.root_href + "/" + path;
  }

  function cell(tag, text, cls) {
    return `<${tag}${cls ? ` class="${cls}"` : ""}>${esc(text)}</${tag}>`;
  }

  function table(headers, rows, cls) {
    const head = `<tr>${headers.map((h) => cell("th", h)).join("")}</tr>`;
    return `<div class="scroll"><table${cls ? ` class="${cls}"` : ""}><thead>${head}</thead><tbody>${rows.join("")}</tbody></table></div>`;
  }

  function snippet(label, text) {
    return (
      `<div class="snippet"><div class="snippet-head"><span>${esc(label)}</span>` +
      `<button type="button" class="copy" aria-label="Copy ${esc(label)}">Copy</button></div>` +
      `<pre>${esc(text)}</pre></div>`
    );
  }

  function link(key, text) {
    return `<a href="#${esc(key)}">${esc(text)}</a>`;
  }

  function columnsTable(port) {
    const rows = port.columns.map(
      (c) =>
        `<tr>${cell("td", c.name, "name")}${cell("td", c.logical_type)}${cell("td", c.classification)}` +
        `${cell("td", c.pii ? "pii" : "", "pii")}${cell("td", c.description, "desc")}</tr>`,
    );
    return table(["column", "type", "classification", "pii", "description"], rows, "columns");
  }

  function runsTable(port) {
    if (port.runs.length === 0) {
      return `<p class="none">${port.status.freshness === "unknown" ? "runs unknown" : "no runs yet"}</p>`;
    }
    const rows = port.runs.map(
      (r) =>
        `<tr>${cell("td", r.status)}${cell("td", r.finished_at)}${cell("td", r.published_rows)}` +
        `${cell("td", r.quarantined_rows)}</tr>`,
    );
    return (
      `<p class="label">Last ${port.runs.length} ${port.runs.length === 1 ? "run" : "runs"}, newest first</p>` +
      table(["status", "finished", "published", "quarantined"], rows, "runs")
    );
  }

  function portHtml(port) {
    const s = port.status;
    const facts = [
      ["quality rules", String(port.quality_rules)],
      ["last run", lastRunText(s)],
      ["last published", s.last_published_at || "never"],
      ["freshness", freshnessLabel(s)],
    ];
    return (
      `<section class="port"><h4>Port <code>${esc(port.port)}</code></h4>` +
      `<p class="address">Address: <code>${esc(port.database)}</code> <code>${esc(port.schema)}.${esc(port.table)}</code></p>` +
      (port.description ? `<p>${esc(port.description)}</p>` : "") +
      columnsTable(port) +
      `<dl class="facts">${facts.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>` +
      runsTable(port) +
      snippet("inputs entry", port.inputs_entry) +
      snippet("query", port.query) +
      `</section>`
    );
  }

  function readsHtml(card) {
    if (card.reads.length === 0) return `<p class="none">Reads: none</p>`;
    const items = card.reads.map((r) => {
      const text = `${r.input_name}: ${r.upstream_id} v${r.upstream_version} ${r.upstream_port}`;
      const suffix = r.suffix ? ` ${esc(r.suffix)}` : "";
      return `<li>${r.key ? link(r.key, text) : esc(text)}${suffix}</li>`;
    });
    return `<h4>Reads</h4><ul class="links">${items.join("")}</ul>`;
  }

  function readByHtml(card) {
    if (card.read_by.length === 0) return `<p class="none">Read by: none</p>`;
    const items = card.read_by.map((r) => {
      const text = `${r.consumer_id} v${r.consumer_version} as ${r.input_name}`;
      return `<li>${r.key ? link(r.key, text) : esc(text)}</li>`;
    });
    return `<h4>Read by</h4><ul class="links">${items.join("")}</ul>`;
  }

  function accessHtml(card) {
    const a = card.access;
    if (!a) return "";
    return (
      `<section class="access"><h4>Access</h4>` +
      `<p>Restricted columns: ${esc(a.columns.join(", "))}</p>` +
      `<p>Granted in clear to: ${esc(a.granted.join(", ") || "no product")}</p>` +
      `<p>${esc(a.sentence)}</p></section>`
    );
  }

  function migrationHtml(card) {
    const s = card.superseded_by;
    if (!s) return "";
    const name = `${s.id} v${s.version}`;
    return (
      `<section class="migration"><h4>Migration</h4>` +
      `<p>Superseded by ${s.key ? link(s.key, name) : esc(name)}</p>` +
      `<p>Still read by: ${esc((card.still_read_by || []).join(", ") || "none")}</p></section>`
    );
  }

  // One card as an HTML string; every value from the data is escaped. `matched` (the labels a search matched) is
  // shown when given.
  function renderCard(card, data, matched) {
    const owners = card.owners.length ? card.owners.join(", ") : "none";
    const matchedHtml =
      matched && matched.length ? `<p class="matched">Matched: ${esc(matched.join(", "))}</p>` : "";
    const links = [
      card.readme ? `<a href="${esc(href(data, card.readme))}">README</a>` : `<span class="none">no README</span>`,
      `<a href="${esc(href(data, card.contract))}">contract</a>`,
    ];
    const text = (label, value) =>
      `<div class="field"><h4>${label}</h4><p>${value ? esc(value) : '<span class="none">-</span>'}</p></div>`;
    return (
      `<article class="card" id="${esc(card.key)}" data-key="${esc(card.key)}" data-domain="${esc(card.domain)}">` +
      `<header><h3>${esc(card.name)}</h3>` +
      `<p class="ident"><code>${esc(card.id)}</code> <span class="badge">v${esc(card.version)}</span> ` +
      `<span class="badge status-${esc(card.status)}">${esc(card.status)}</span>` +
      (card.pii ? ` <span class="badge pii">pii</span>` : "") +
      `</p></header>` +
      matchedHtml +
      `<p class="meta">Domain: ${esc(card.domain)}  ·  Owner: ${esc(owners)}</p>` +
      text("Purpose", card.purpose) +
      text("Usage", card.usage) +
      text("Limitations", card.limitations) +
      `<p class="tags">Tags: ${card.tags.length ? card.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join(" ") : "-"}</p>` +
      `<p class="doc">${esc(documentationLine(card.documentation))}</p>` +
      `<p class="files">${links.join("  ·  ")}</p>` +
      `<p class="threshold">Quarantine threshold: ${esc(card.threshold)}%</p>` +
      card.ports.map(portHtml).join("") +
      `<section class="lineage">${readsHtml(card)}${readByHtml(card)}</section>` +
      accessHtml(card) +
      migrationHtml(card) +
      `</article>`
    );
  }

  global.PortalFilters = {
    apply,
    isIncomplete,
    groupByDomain,
    parseHash,
    formatHash,
    domains,
    headerText,
    esc,
    documentationLine,
    freshnessLabel,
    lastRunText,
    renderCard,
  };
})(globalThis);
