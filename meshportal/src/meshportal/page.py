"""The portal (door 4): one HTML file with the index data embedded, searched and ranked in the browser.

The page embeds every card, FTS5's own stemmed terms for each searched field value (read from an ``fts5vocab``
table) and the BM25 statistics of the ``search`` table, so its script ranks a search exactly as ``search`` does.
It loads nothing from the network: the lineage graph is drawn by Cytoscape.js, vendored and inlined like the page's
own scripts (lineage-graph door 1).
"""

import json
import sqlite3
from datetime import datetime
from importlib.resources import files

from meshportal.cards import card, keys

K1, B = 1.2, 0.75
ASSETS = ("style.css", "unicode61.js", "search.js", "filters.js", "graph.js", "ui.js", "cytoscape.min.js")


def data(con: sqlite3.Connection, built_at: datetime, root_href: str = "..") -> dict:
    """``root_href`` is the mesh root relative to the page's folder: README and contract links start with it."""
    cards = [card(con, cid, version) for cid, version in keys(con)]
    rowids = dict(con.execute("SELECT contract_id || '@' || version, rowid FROM products"))
    items = _items(con)
    for c in cards:
        c["search"] = items.get(rowids[c["key"]], [])
    return {
        "built_at": built_at.isoformat(sep=" ", timespec="seconds"),
        "root_href": root_href,
        "cards": cards,
        "stats": _stats(con),
        "graph": graph(cards),
        "domains": _domains(con),
    }


def _items(con: sqlite3.Connection) -> dict[int, list]:
    """Per contract version, each searched field value as ``[label, [stemmed terms in order]]``."""
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.item_terms USING fts5vocab('temp', 'items', 'instance')")
    terms: dict[int, list[str]] = {}
    for term, doc in con.execute('SELECT term, doc FROM temp.item_terms ORDER BY doc, "offset"'):
        terms.setdefault(doc, []).append(term)
    out: dict[int, list] = {}
    for rowid, product, label in con.execute("SELECT rowid, product, label FROM temp.items ORDER BY rowid"):
        out.setdefault(product, []).append([label, terms.get(rowid, [])])
    return out


def _stats(con: sqlite3.Connection) -> dict:
    """The BM25 inputs FTS5 uses: row count, average row length in tokens, and rows per term."""
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.search_terms USING fts5vocab('main', 'search', 'row')")
    rows = con.execute("SELECT term, doc, cnt FROM temp.search_terms").fetchall()
    (n,) = con.execute("SELECT count(*) FROM search").fetchone()
    tokens = sum(cnt for _, _, cnt in rows)
    return {"rows": n, "avgdl": tokens / n if n else 0, "df": {t: doc for t, doc, _ in rows}, "k1": K1, "b": B}


def graph(cards: list[dict]) -> dict:
    """The lineage graph as data: a bubble per domain, a node per contract version, an external-feed node per ACL
    upstream and an edge per input, never merged. A node's ``id`` is ``<id>@<version>``; ``card`` is its card's key,
    ``None`` for an external feed."""
    nodes = [
        {
            "id": c["key"],
            "name": f"{c['id']} v{c['version']}",
            "label": f"{_short(c['id'], c['domain'])} v{c['version']}",
            "domain": c["domain"],
            "status": c["status"],
            "card": c["key"],
            "external": False,
        }
        for c in cards
    ]
    cards_by_key = {c["key"] for c in cards}
    edges = []
    for c in cards:
        for r in c["reads"]:
            source = f"{r['upstream_id']}@{r['upstream_version']}"
            if r["key"] not in cards_by_key and all(n["id"] != source for n in nodes):
                name = f"{r['upstream_id']} v{r['upstream_version']}"
                nodes.append({"id": source, "name": name, "label": name, "domain": None, "status": None, "card": None,
                              "external": True})  # fmt: skip
            edges.append({"source": source, "target": c["key"], "input": r["input_name"]})
    domains = sorted({c["domain"] for c in cards if c["domain"]})
    return {"domains": domains, "nodes": nodes, "edges": edges}


def _short(cid: str, domain: str | None) -> str:
    """The id without its domain prefix: ``catalog.products`` in ``catalog`` is ``products``."""
    return cid[len(domain) + 1 :] if domain and cid.startswith(domain + ".") else cid


def _domains(con: sqlite3.Connection) -> dict[str, dict]:
    """The ``domains`` rows (lineage-graph door 2), by domain."""
    rows = con.execute("SELECT domain, readme, description FROM domains ORDER BY domain")
    return {domain: {"readme": readme, "description": description} for domain, readme, description in rows}


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def render(con: sqlite3.Connection, built_at: datetime, root_href: str = "..") -> str:
    assets = files("meshportal") / "portal"
    page = (assets / "page.html").read_text(encoding="utf-8")
    page = page.replace("<!--portal:data-->", _json(data(con, built_at, root_href)))
    for name in ASSETS:
        page = page.replace(f"<!--portal:{name}-->", (assets / name).read_text(encoding="utf-8"))
    return page
