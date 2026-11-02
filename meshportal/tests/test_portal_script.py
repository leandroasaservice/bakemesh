"""The page's own scripts, run under Node as they are embedded in the built page (doors 4 and 5).

The page must find what ``search`` finds, in the same order, with the same matched fields, and stem every word
of the index as SQLite's ``porter`` tokenizer does.
"""

import json
import sqlite3
from pathlib import Path
from urllib.parse import quote

from meshportal import index, search, unicode61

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
    return page.run(f"return {json.dumps(words)}.map((w) => PortalSearch.stem(w));")


def test_the_page_ranks_each_fixed_search_as_search_does(page):
    con = index.build(ROOT)
    for term in FIXED_SEARCHES:
        expected = [[m.key, m.matched] for m in search.find(con, term)]
        assert bool(expected) == (term not in EMPTY), term  # the fixed set exercises matches and misses
        got = page.run(f"return PortalSearch.create(DATA).rank({json.dumps(term)}).map((r) => [r.key, r.matched]);")
        assert got == expected, term


def test_the_page_stems_every_index_word_as_sqlite_does(page):
    con = index.build(ROOT)
    texts = [text for (text,) in con.execute("SELECT text FROM temp.items")] + FIXED_SEARCHES
    words = sorted({w for text in texts for w in search.tokens(con, text)})
    assert len(words) > 300  # 387 distinct words in the mesh on 2026-11-01
    assert page_stems(page, words) == sqlite_stems(words)


def test_the_page_stems_the_system_dictionary_as_sqlite_does(page):
    """Beyond the mesh: every plain lower-case word of the system word list (234,454 on macOS)."""
    dictionary = Path("/usr/share/dict/words")
    if not dictionary.exists():
        return
    words = sorted({w.strip().lower() for w in dictionary.read_text().split() if w.isascii() and w.isalpha()})
    assert page_stems(page, words) == sqlite_stems(words)


def test_the_page_tokenizes_every_code_point_as_unicode61_does(page, page_html):
    embedded = page_html.split('<script id="portal-unicode61">', 1)[1].split("</script>", 1)[0]
    token_chars, fold = unicode61.table()  # probed from the running SQLite
    assert json.loads(embedded.split("globalThis.Unicode61 = ", 1)[1].rstrip().rstrip(";")) == {
        "tokenChars": token_chars,
        "fold": fold,
    }
    cps = unicode61.code_points()
    texts = ["".join(map(chr, cps[i : i + 400])) for i in range(0, len(cps), 400)]
    texts += ["ÀÉÎõü straße ΟΔΟΣ οδος 한국어 データ ǖ ﬁle e\u0301t\u0301e\u0301", "\u0301abc", "a\u0301 \u0301"]
    con = sqlite3.connect(":memory:")
    expected = [search.tokens(con, text) for text in texts]
    assert page.run("return DATA.map((text) => PortalSearch.tokens(text));", data=texts) == expected


def test_the_page_ranks_non_ascii_searches_as_search_does(mesh, cli, page_of):
    texts = {
        "greek": "Ελληνικά δεδομένα για την ΟΔΟΣ και την οδός.",
        "korean": "한국어 고객 데이터.",
        "japanese": "データ製品の説明。",
        "latin": "Ǖnicode café crème, straße and the ﬁle.",
    }
    for name, text in texts.items():
        mesh.add("intl", name, f"{name}.v1.odcs.yaml", mesh.contract(
            f"intl.{name}", "intl", name, [mesh.obj(name, mesh.prop("id", description=text))],
            description={"purpose": text},
        ))  # fmt: skip
    out = mesh.root / "out"
    assert cli("build", "--root", str(mesh.root), "--out", str(out)).returncode == 0
    built = page_of((out / "index.html").read_text(encoding="utf-8"))
    con = index.build(mesh.root)
    terms = [
        "Ελληνικά",
        "ΟΔΟΣ",
        "οδος",
        "οδός",
        "한국어",
        "データ",
        "ǖnicode",
        "CAFÉ",
        "straße",
        "ﬁle",
        "file",
        "crème",
    ]
    found = 0
    for term in terms:
        expected = [[m.key, m.matched] for m in search.find(con, term)]
        found += bool(expected)
        got = built.run(f"return PortalSearch.create(DATA).rank({json.dumps(term)}).map((r) => [r.key, r.matched]);")
        assert got == expected, term
    assert found >= 8  # most of these words are found, so the comparison is not of two empty lists


def test_the_page_ranks_with_fts5_bm25_parameters(page):
    assert page.data["stats"]["k1"] == 1.2 and page.data["stats"]["b"] == 0.75
    con = index.build(ROOT)
    for term in ("customer", "campaign franchise"):
        scores = [round(m.score, 9) for m in search.find(con, term)]
        got = page.run(f"return PortalSearch.create(DATA).rank({json.dumps(term)}).map((r) => r.score);")
        assert [round(s, 9) for s in got] == scores, term


# --- the page's filters and address (doors 4 and 5), run as embedded ---------------------------------------------


def rank_filtered(page, query: str, **filters) -> list[str]:
    """The keys the page lists for a search and its filters."""
    return page.run(
        f"return PortalFilters.apply(PortalSearch.create(DATA).rank({json.dumps(query)}), {json.dumps(filters)})"
        ".map((r) => r.key);"
    )


def products(built_mesh) -> dict[str, sqlite3.Row]:
    """``products`` of ``index.sqlite`` by ``id@version``."""
    con = sqlite3.connect(built_mesh / "index.sqlite")
    con.row_factory = sqlite3.Row
    return {f"{r['contract_id']}@{r['version']}": r for r in con.execute("SELECT * FROM products")}


def test_an_empty_search_returns_every_card_grouped_by_domain(page, built_mesh):
    in_index = products(built_mesh)
    assert len(in_index) == 12
    for blank in ("", "   "):
        ranked = page.run(f"return PortalSearch.create(DATA).rank({json.dumps(blank)}).map((r) => r.key);")
        assert ranked == [c["key"] for c in page.data["cards"]] and set(ranked) == set(in_index)
    groups = page.run(
        "return PortalFilters.groupByDomain(PortalSearch.create(DATA).rank(''))"
        ".map((g) => [g.domain, g.results.map((r) => r.key)]);"
    )
    assert [domain for domain, _ in groups] == sorted({r["domain"] for r in in_index.values()})
    assert len(groups) == 5 and sum(len(keys) for _, keys in groups) == 12
    for domain, keys in groups:
        assert keys and all(in_index[k]["domain"] == domain for k in keys)
    # a search is one ranked list: `customer` puts Customers first, with the fields it matched
    first = page.run('return PortalSearch.create(DATA).rank("customer").map((r) => [r.key, r.matched]);')[0]
    assert first[0] == "ordering.customers@1.0.0" and first[1]


def test_domain_and_status_filters_keep_only_matching_cards_in_rank_order(page, built_mesh):
    in_index = products(built_mesh)
    everything = list(in_index)
    for domain in {r["domain"] for r in in_index.values()}:
        kept = rank_filtered(page, "", domain=domain)
        assert kept == [k for k in everything if in_index[k]["domain"] == domain] and kept
    assert rank_filtered(page, "", status="deprecated") == ["catalog.products@1.0.0", "ordering.transactions@1.0.0"]
    assert rank_filtered(page, "", domain="catalog", status="deprecated") == ["catalog.products@1.0.0"]
    assert rank_filtered(page, "", domain="ordering", status="deprecated") == ["ordering.transactions@1.0.0"]
    assert rank_filtered(page, "", domain="marketing", status="deprecated") == []
    assert rank_filtered(page, "", status="active") == [k for k in everything if in_index[k]["status"] == "active"]
    assert len(rank_filtered(page, "", domain="", status="")) == 12

    # while a search is typed the filters keep `search`'s order: the filtered list is a subsequence of the ranked one
    cases = [("product", {"domain": "catalog"}), ("product", {"status": "active"}), ("customers", {"pii": True}),
             ("email", {"domain": "ordering"}), ("ingredient", {"domain": "catalog", "status": "active"})]  # fmt: skip
    con = index.build(ROOT)
    for term, filters in cases:
        ranked = [m.key for m in search.find(con, term)]
        keep = {
            k for k in ranked
            if filters.get("domain", in_index[k]["domain"]) == in_index[k]["domain"]
            and filters.get("status", in_index[k]["status"]) == in_index[k]["status"]
            and (not filters.get("pii") or k in PII)
        }  # fmt: skip
        assert 1 <= len(keep) < len(ranked) or filters == {"status": "active"}, (term, filters)
        assert rank_filtered(page, term, **filters) == [k for k in ranked if k in keep], (term, filters)
    assert len(rank_filtered(page, "product", domain="catalog")) >= 2  # the order is exercised, not one card


PII = {
    "ordering.customers@1.0.0",
    "ordering.transactions@1.0.0",
    "ordering.transactions@2.0.0",
    "marketing.campaign_audience@1.0.0",
}


def test_the_pii_filter_keeps_the_three_products_with_a_pii_column(page, built_mesh):
    kept = rank_filtered(page, "", pii=True)
    assert set(kept) == PII and len(kept) == 4
    # the index agrees: these are the products with a column tagged pii
    con = sqlite3.connect(built_mesh / "index.sqlite")
    tagged = {f"{c}@{v}" for c, v in con.execute("SELECT DISTINCT contract_id, version FROM columns WHERE pii = 1")}
    assert tagged == PII
    # off, it keeps all 12; with a search it keeps rank order
    assert len(rank_filtered(page, "", pii=False)) == 12
    unfiltered = rank_filtered(page, "email")
    assert rank_filtered(page, "email", pii=True) == [k for k in unfiltered if k in PII]


def test_the_incomplete_documentation_filter_keeps_cards_missing_an_optional_field(page, built_mesh):
    con = sqlite3.connect(built_mesh / "index.sqlite")
    missing = {
        f"{c}@{v}"
        for c, v, usage, limitations, tags in con.execute(
            "SELECT contract_id, version, usage, limitations, tags FROM products"
        )
        if not usage or not limitations or json.loads(tags) == []
    }
    # on the real mesh, which may have none
    assert set(rank_filtered(page, "", incomplete=True)) == missing
    assert len(rank_filtered(page, "", incomplete=False)) == 12

    # a copy of the data with one card missing each field in turn
    target = "ordering.franchises@1.0.0"
    for field, blank in (("usage", None), ("limitations", ""), ("tags", [])):
        data = json.loads(json.dumps(page.data))
        card = next(c for c in data["cards"] if c["key"] == target)
        card[field] = blank
        card["documentation"][field] = False
        got = page.run(
            "return PortalFilters.apply(PortalSearch.create(DATA).rank(''), {incomplete: true}).map((r) => r.key);",
            data=data,
        )
        assert set(got) == missing | {target}, field
        assert got == [c["key"] for c in data["cards"] if c["key"] in got]  # in the embedded order


def test_the_address_round_trips_a_search_and_leaves_card_anchors_alone(page):
    words = [
        "email", "campaign franchise", "unit_price_cents", "ordering.customers", "100% + more", "a#b&c=d", "café crème",
        "q=nested", "x@y", '"quoted"', "  spaced  ",
    ]  # fmt: skip
    got = page.run(
        f"return {json.dumps(words)}.map((w) => [PortalFilters.formatHash(w), PortalFilters.parseHash(PortalFilters.formatHash(w))]);"
    )
    for word, (hash_, parsed) in zip(words, got, strict=True):
        assert hash_ == "#q=" + quote(word, safe="-_.!~*'()"), word  # encodeURIComponent
        assert parsed == {"q": word}, word
    assert page.run('return [PortalFilters.formatHash(""), PortalFilters.formatHash("   ")];') == ["", ""]

    # a page opened at #q=email runs that search
    assert page.run('return PortalFilters.parseHash("#q=email");') == {"q": "email"}
    ranked = page.run('return PortalSearch.create(DATA).rank(PortalFilters.parseHash("#q=email").q).map((r) => r.key);')
    assert ranked == rank_filtered(page, "email") and len(ranked) == 2

    # a card address is a card, never a search
    for card in page.data["cards"]:
        assert page.run(f'return PortalFilters.parseHash("#" + {json.dumps(card["key"])});') == {"card": card["key"]}
    assert page.run('return PortalFilters.parseHash("#catalog.products@2.0.0");') == {"card": "catalog.products@2.0.0"}
    assert page.run(
        'return ["", "#", "#foo", "#q", "catalog.products@2.0.0"].map((h) => PortalFilters.parseHash(h));'
    ) == [{}, {}, {}, {}, {}]
    assert page.run('return PortalFilters.parseHash("#q=");') == {"q": ""}
    assert page.run('return PortalFilters.parseHash("#q=100%");') == {"q": "100%"}  # a stray % is not an error
