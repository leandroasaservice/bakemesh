"""Find output contracts by words: FTS5 ``porter unicode61`` matching, ranked by ``bm25`` best first.

A term is split into tokens by SQLite's own ``unicode61`` tokenizer and each token is quoted, so FTS5 syntax and
punctuation are never parsed as a query. Every token must match. The page's script splits (with the table in
``portal/unicode61.js``), stems and ranks the same way (``portal/search.js``).
"""

import sqlite3
from dataclasses import dataclass, field

from meshportal.index import semver


def tokens(con: sqlite3.Connection, text: str) -> list[str]:
    """``text`` split and folded by ``unicode61`` (no stemming), in order; empty tokens dropped."""
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.query USING fts5(x, tokenize='unicode61')")
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.query_terms USING fts5vocab('temp', 'query', 'instance')")
    con.execute("DELETE FROM temp.query")
    con.execute("INSERT INTO temp.query (rowid, x) VALUES (1, ?)", [text.encode("utf-8", "replace").decode("utf-8")])
    return [t for (t,) in con.execute('SELECT term FROM temp.query_terms ORDER BY "offset"') if t]


def _phrases(ws: list[str], joiner: str) -> str:
    return joiner.join(f'"{w}"' for w in ws)


def tie_key(score: float) -> float:
    """``bm25`` rounded to 9 significant digits, so the page's own BM25 orders equal scores the same way."""
    return float(f"{score:.9g}")


@dataclass
class Match:
    id: str
    version: str
    status: str
    name: str
    score: float
    matched: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.id}@{self.version}"


def find(con: sqlite3.Connection, term: str) -> list[Match]:
    """The matching contract versions, best match first; equal ranks by id, then version."""
    ws = tokens(con, term)
    if not ws:
        return []
    scores = dict(con.execute("SELECT rowid, bm25(search) FROM search WHERE search MATCH ?", [_phrases(ws, " ")]))
    if not scores:
        return []
    matched: dict[int, list[str]] = {}
    for rowid, label in con.execute(
        "SELECT product, label FROM temp.items WHERE items MATCH ? ORDER BY rowid", [_phrases(ws, " OR ")]
    ):
        labels = matched.setdefault(rowid, [])
        if label not in labels:
            labels.append(label)
    found = [
        Match(cid, version, status, name, scores[rowid], matched.get(rowid, []))
        for rowid, cid, version, status, name in con.execute(
            "SELECT rowid, contract_id, version, status, name FROM products"
        )
        if rowid in scores
    ]
    return sorted(found, key=lambda m: (tie_key(m.score), m.id, semver(m.version)))
