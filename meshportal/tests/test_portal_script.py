"""The page's own scripts, run under Node as they are embedded in the built page (doors 4 and 5).

The page must find what ``search`` finds, in the same order, with the same matched fields, and stem every word
of the index as SQLite's ``porter`` tokenizer does.
"""

import json
import sqlite3
from pathlib import Path

from meshportal import index, search

ROOT = Path(__file__).resolve().parents[2]

FIXED_SEARCHES = [
    "customer", "customers", "email", "pii", "unit_price_cents", "campaign franchise", "menu", "supplier",
    "ordering.customers", "NOT", "email*", '"', "zzzz",
]  # fmt: skip
EMPTY = {'"', "zzzz"}


def sqlite_stems(words: list[str]) -> list[str]:
    """Each word's term as FTS5 ``porter unicode61`` stores it."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE VIRTUAL TABLE t USING fts5(x, tokenize='porter unicode61')")
    con.executemany("INSERT INTO t (rowid, x) VALUES (?, ?)", list(enumerate(words, 1)))
    con.execute("CREATE VIRTUAL TABLE v USING fts5vocab(t, instance)")
    by_row = {doc: term for term, doc in con.execute("SELECT term, doc FROM v")}
    return [by_row[i] for i in range(1, len(words) + 1)]


def page_stems(page, words: list[str]) -> list[str]:
    return page.run(f"return {json.dumps(words)}.map((w) => PortalSearch.stem(PortalSearch.fold(w)));")


def test_the_page_ranks_each_fixed_search_as_search_does(page):
    con = index.build(ROOT)
    for term in FIXED_SEARCHES:
        expected = [[m.key, m.matched] for m in search.find(con, term)]
        assert bool(expected) == (term not in EMPTY), term  # the fixed set exercises matches and misses
        got = page.run(f"return PortalSearch.create(DATA).rank({json.dumps(term)}).map((r) => [r.key, r.matched]);")
        assert got == expected, term


def test_the_page_stems_every_index_word_as_sqlite_does(page):
    con = index.build(ROOT)
    words = sorted(
        {w.lower() for (text,) in con.execute("SELECT text FROM temp.items") for w in search.words(text)}
        | {w.lower() for t in FIXED_SEARCHES for w in search.words(t)}
    )
    assert len(words) > 300  # 387 distinct words in the mesh on 2026-11-01
    assert page_stems(page, words) == sqlite_stems(words)


def test_the_page_stems_the_system_dictionary_as_sqlite_does(page):
    """Beyond the mesh: every plain lower-case word of the system word list (234,454 on macOS)."""
    dictionary = Path("/usr/share/dict/words")
    if not dictionary.exists():
        return
    words = sorted({w.strip().lower() for w in dictionary.read_text().split() if w.isascii() and w.isalpha()})
    assert page_stems(page, words) == sqlite_stems(words)


def test_the_page_ranks_with_fts5_bm25_parameters(page):
    assert page.data["stats"]["k1"] == 1.2 and page.data["stats"]["b"] == 0.75
    con = index.build(ROOT)
    for term in ("customer", "campaign franchise"):
        scores = [round(m.score, 9) for m in search.find(con, term)]
        got = page.run(f"return PortalSearch.create(DATA).rank({json.dumps(term)}).map((r) => r.score);")
        assert [round(s, 9) for s in got] == scores, term
