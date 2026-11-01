"""The portal (door 4): one HTML file with the index data embedded, searched and ranked in the browser.

The page embeds every card, FTS5's own stemmed terms for each searched field value (read from an ``fts5vocab``
table) and the BM25 statistics of the ``search`` table, so its script ranks a search exactly as ``search`` does.
It loads no script but the pinned Mermaid URL, used for the lineage graph only.
"""

import json
import sqlite3
from datetime import datetime
from importlib.resources import files

from meshportal.cards import card, keys

MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"
K1, B = 1.2, 0.75
ASSETS = ("style.css", "unicode61.js", "search.js", "filters.js", "ui.js")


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
        "mermaid": MERMAID,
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


def graph(cards: list[dict]) -> str:
    """Mermaid source: a node per contract version, an external-feed node per ACL upstream, an edge per input."""
    ids = {c["key"]: f"p{i}" for i, c in enumerate(cards)}
    lines = ["flowchart LR"]
    lines += [f'  {ids[c["key"]]}["{c["id"]} v{c["version"]}"]' for c in cards]
    external: dict[str, str] = {}
    for c in cards:
        for r in c["reads"]:
            upstream = r["key"] and ids.get(r["key"])
            if upstream is None:
                label = f"{r['upstream_id']} v{r['upstream_version']}"
                if label not in external:
                    external[label] = f"x{len(external)}"
                    lines.append(f'  {external[label]}[/"{label} (external feed)"/]')
                upstream = external[label]
            lines.append(f"  {upstream} -->|{r['input_name']}| {ids[c['key']]}")
    return "\n".join(lines)


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def render(con: sqlite3.Connection, built_at: datetime, root_href: str = "..") -> str:
    assets = files("meshportal") / "portal"
    page = (assets / "page.html").read_text(encoding="utf-8")
    page = page.replace("<!--portal:data-->", _json(data(con, built_at, root_href)))
    for name in ASSETS:
        page = page.replace(f"<!--portal:{name}-->", (assets / name).read_text(encoding="utf-8"))
    return page.replace("<!--portal:mermaid-->", MERMAID)
