"""Find output contracts by words: FTS5 ``porter unicode61`` matching, ranked by ``bm25`` best first.

A term is split into plain words (runs of letters and digits, as ``unicode61`` splits text) and each word is quoted,
so FTS5 syntax and punctuation are never parsed as a query. Every word must match. The page's script splits, stems
and ranks the same way (``portal/search.js``).
"""

import re
import sqlite3
from dataclasses import dataclass, field

from meshportal.index import semver

WORD = re.compile(r"[^\W_]+")


def words(term: str) -> list[str]:
    return WORD.findall(term)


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
    ws = words(term)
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
