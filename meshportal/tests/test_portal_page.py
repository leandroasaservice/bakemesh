"""The built page as served: its embedded data, its scripts and the cards its script draws (door 4).

The cards are drawn in the browser by ``ui.js`` from ``PortalFilters.renderCard``, a DOM-free function that returns the
card's escaped HTML. These tests run it under Node for every card of the real mesh and parse what it returns with
``html.parser``. They also cross-check the embedded data against ``index.sqlite``, so the facts the page shows are the
facts the index holds, and check the lineage graph's data, colours and the page's network use (lineage-graph). Drawing
them (layout, the graph, scrolling) is checked in a browser, not here.

The real mesh must have been run (``task up``): its ports must have runs to be ``fresh at build``.
"""

import copy
import json
import re
import shutil
import sqlite3
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PORTAL = ROOT / "meshportal" / "src" / "meshportal" / "portal"
VOID = {"meta", "link", "br", "img", "input", "hr"}

# --- a small HTML tree --------------------------------------------------------------------------------------------


class Node:
    def __init__(self, tag: str, attrs: dict) -> None:
        self.tag, self.attrs, self.children = tag, attrs, []

    def raw(self) -> str:
        return "".join(c if isinstance(c, str) else c.raw() for c in self.children)

    def text(self) -> str:
        return " ".join(self.raw().split())

    def classes(self) -> list[str]:
        return (self.attrs.get("class") or "").split()

    def find_all(self, tag: str | None = None, cls: str | None = None) -> list["Node"]:
        found = []
        for c in self.children:
            if isinstance(c, Node):
                if (tag is None or c.tag == tag) and (cls is None or cls in c.classes()):
                    found.append(c)
                found += c.find_all(tag, cls)
        return found

    def find(self, tag: str | None = None, cls: str | None = None) -> "Node":
        [only] = self.find_all(tag, cls)
        return only


class Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.root = Node("#root", {})
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: v or "" for k, v in attrs})
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse(html: str) -> Node:
    tree = Tree()
    tree.feed(html)
    tree.close()
    return tree.root


def scripts_of(html: str) -> dict[str, str]:
    """The text of each ``<script>`` that has an id."""
    return {s.attrs["id"]: s.raw() for s in parse(html).find_all("script") if "id" in s.attrs}


# --- fixtures -----------------------------------------------------------------------------------------------------


@pytest.fixture(scope="session")
def cards(page) -> dict[str, Node]:
    """Every card of the real mesh as the page draws it: ``key`` -> its ``<article>``."""
    html = page.run("return DATA.cards.map((c) => PortalFilters.renderCard(c, DATA));")
    return {a.attrs["id"]: a for h in html for a in parse(h).find_all("article")}


@pytest.fixture(scope="session")
def index(built_mesh):
    con = sqlite3.connect(built_mesh / "index.sqlite")
    con.row_factory = sqlite3.Row
    return con


def drawn(page, card: dict, **changes) -> Node:
    """One card, changed as ``changes`` say, drawn by the page's script."""
    data = copy.deepcopy(page.data)
    data["cards"] = [{**card, **changes}]
    return parse(page.run("return PortalFilters.renderCard(DATA.cards[0], DATA);", data=data)).find("article")


def card_of(page, key: str) -> dict:
    return next(c for c in page.data["cards"] if c["key"] == key)


def facts(port_section: Node) -> dict[str, str]:
    """A port's facts as the page lists them: ``quality rules``, ``last run``, ``last published``, ``freshness``."""
    return {
        dt.text(): dd.text() for dt, dd in zip(port_section.find_all("dt"), port_section.find_all("dd"), strict=True)
    }


def restricted_columns(article: Node) -> list[str]:
    """The names of the columns the page's tables mark ``restricted``."""
    return [
        tr.find_all("td")[0].text()
        for table in article.find_all("table", "columns")
        for tr in table.find("tbody").find_all("tr")
        if tr.find_all("td")[2].text() == "restricted"
    ]


def entry(li: Node) -> tuple[str, str | None]:
    """A ``Reads`` or ``Read by`` entry: its text and the address it links to, if it links."""
    links = li.find_all("a")
    return li.text(), links[0].attrs["href"] if links else None


# --- C47 ----------------------------------------------------------------------------------------------------------


def test_the_page_has_one_card_per_version_grouped_by_domain_with_its_anchor(page, cards, index, page_html):
    keys = [c["key"] for c in page.data["cards"]]
    assert len(keys) == 12 and len(set(keys)) == 12
    assert all(k == f"{c['id']}@{c['version']}" for k, c in zip(keys, page.data["cards"], strict=True))
    in_index = {f"{r['contract_id']}@{r['version']}": r["domain"] for r in index.execute("SELECT * FROM products")}
    assert {c["key"]: c["domain"] for c in page.data["cards"]} == in_index

    # the cards come in domain order, so the page's one section per domain holds each domain's cards together
    domains = [c["domain"] for c in page.data["cards"]]
    assert domains == sorted(domains)
    groups = page.run(
        'return PortalFilters.groupByDomain(PortalSearch.create(DATA).rank("")).map((g) => [g.domain, g.results.map((r) => r.key)]);'
    )
    assert [g[0] for g in groups] == ["catalog", "marketing", "ordering", "procurement", "recommendations"]
    assert [k for _, ks in groups for k in ks] == keys

    # each card is one element whose id is the anchor, and `catalog.products@2.1.0` is one of them
    assert list(cards) == keys
    assert all(a.tag == "article" and "card" in a.classes() for a in cards.values())
    assert "catalog.products@2.1.0" in cards
    assert cards["catalog.products@2.1.0"].find("h3").text() == "Cookie menu"

    # the page's script draws the sections and scrolls to the anchor
    ui = scripts_of(page_html)["portal-ui"]
    assert "groupByDomain" in ui and "<h2>" in ui and "scrollIntoView" in ui and "parseHash" in ui


def test_each_card_holds_the_show_facts(page, cards, index):
    for c in page.data["cards"]:
        article = cards[c["key"]]
        text = article.text()
        row = index.execute(
            "SELECT * FROM products WHERE contract_id = ? AND version = ?", [c["id"], c["version"]]
        ).fetchone()
        # the facts are the index's, not only the embedded copy's
        assert (c["name"], c["status"], c["domain"], c["purpose"]) == (
            row["name"], row["status"], row["domain"], row["purpose"],
        )  # fmt: skip
        assert article.find("h3").text() == c["name"]
        assert article.find("p", "ident").find("code").text() == c["id"] and f"v{c['version']}" in text
        assert article.find("span", "status-" + c["status"]).text() == c["status"]
        assert f"Domain: {c['domain']}" in text
        for owner in c["owners"]:
            assert owner in text.split("Owner:")[1].split("Purpose")[0]
        for field in ("purpose", "usage", "limitations"):
            assert c[field] and c[field] in text, (c["key"], field)
        assert [t.text() for t in article.find("p", "tags").find_all("span", "tag")] == c["tags"]
        for port in c["ports"]:
            assert f"{port['database']} {port['schema']}.{port['table']}" in text
            assert port["description"] in text
            body = article.find_all("table", "columns")[c["ports"].index(port)].find("tbody")
            rows = [[td.text() for td in tr.find_all("td")] for tr in body.find_all("tr")]
            assert [r[:4] for r in rows] == [
                [col["name"], col["logical_type"], col["classification"], "pii" if col["pii"] else ""]
                for col in port["columns"]
            ]
            in_sqlite = index.execute(
                'SELECT "column", logical_type, classification, pii FROM columns '
                "WHERE contract_id = ? AND version = ? AND port = ? ORDER BY position",
                [c["id"], c["version"], port["port"]],
            ).fetchall()
            assert [[r[0], r[1], r[2], "pii" if r[3] else ""] for r in in_sqlite] == [r[:4] for r in rows]
    # the three products with a column tagged pii show that tag on a column, in every version
    with_pii = {k for k, a in cards.items() if any(td.text() == "pii" for td in a.find_all("td", "pii"))}
    assert with_pii == {
        "ordering.customers@1.0.0",
        "ordering.transactions@1.0.0",
        "ordering.transactions@2.0.0",
        "marketing.campaign_audience@1.0.0",
    }


def test_the_documentation_line_marks_each_optional_field_in_the_page(page):
    card = card_of(page, "ordering.customers@1.0.0")
    line = lambda **doc: drawn(page, card, documentation={**card["documentation"], **doc}).find("p", "doc").raw()  # noqa: E731
    assert line() == "usage ✓  limitations ✓  tags ✓"
    assert line(limitations=False) == "usage ✓  limitations ✗  tags ✓"
    assert line(usage=False, tags=False) == "usage ✗  limitations ✓  tags ✗"


def test_each_card_holds_the_card_sections_with_copy_controls(page, cards):
    for c in page.data["cards"]:
        article = cards[c["key"]]
        snippets = article.find_all("div", "snippet")
        assert len(snippets) == 2 * len(c["ports"])
        for port, (entry, query) in zip(c["ports"], zip(snippets[::2], snippets[1::2]), strict=True):
            assert entry.find("pre").raw() == port["inputs_entry"]
            assert query.find("pre").raw() == port["query"]
            for s in (entry, query):
                button = s.find("button")
                assert button.attrs["type"] == "button" and "copy" in button.classes() and button.text() == "Copy"
        assert f"Quarantine threshold: {c['threshold']:g}%" in article.text()
        for port, section in zip(c["ports"], article.find_all("section", "port"), strict=True):
            shown = facts(section)
            assert shown["quality rules"] == str(port["quality_rules"])
            assert set(shown) == {"quality rules", "last run", "last published", "freshness"}
            runs = section.find_all("table", "runs")
            assert len(runs) == bool(port["runs"]) and len(port["runs"]) <= 10
            if runs:
                assert [tr.find_all("td")[0].text() for tr in runs[0].find("tbody").find_all("tr")] == [
                    r["status"] for r in port["runs"]
                ]  # fmt: skip
            else:
                assert "no runs yet" in section.text()

    customers = cards["ordering.customers@1.0.0"]
    assert customers.find_all("pre")[0].raw() == (
        "- name: customers\n  contract: ordering/customers/contracts/customers.v1.odcs.yaml\n  object: customers"
    )
    assert customers.find_all("pre")[1].raw() == (
        "ATTACH 'warehouse/ordering.duckdb' AS ordering (READ_ONLY); SELECT * FROM ordering.customers.customers LIMIT 10;"
    )
    last_run = facts(customers.find("section", "port"))["last run"]
    assert last_run.startswith("published ") and last_run.endswith("298 published, 2 quarantined")

    # the access section (C34): only a contract with restricted columns has one
    access = customers.find("section", "access")
    assert len(access.find_all("p")) == 3
    assert access.find_all("p")[0].text() == "Restricted columns: " + ", ".join(restricted_columns(customers))
    assert access.find_all("p")[1].text() == "Granted in clear to: marketing.campaign_audience"
    assert access.find_all("p")[2].text() == (
        "Other domains read these columns as SHA-256 digests; ask ordering-team for a roles grant."
    )
    assert len(access.find_all("p")[0].text().split(": ")[1].split(", ")) == 5
    assert not cards["ordering.franchises@1.0.0"].find_all("section", "access")

    # the migration section (C35): only a deprecated version with `superseded_by` has one
    migration = cards["catalog.products@1.0.0"].find("section", "migration")
    assert migration.find_all("p")[0].text() == "Superseded by catalog.products v2.1.0"
    assert migration.find("a").attrs["href"] == "#catalog.products@2.1.0"
    assert migration.find_all("p")[1].text() == (
        "Still read by: recommendations.next_cookie, recommendations.product_affinity"
    )
    assert not cards["catalog.products@2.1.0"].find_all("section", "migration")

    # the quality rules (C36): supply_risk has 4 in all across its two ports
    risk = cards["procurement.supply_risk@1.0.0"]
    rules = [facts(s)["quality rules"] for s in risk.find_all("section", "port")]
    assert rules == ["3", "1"]  # product_risk, then ingredient_exposure: 4 in all


def test_a_port_without_runs_says_no_runs_yet_and_an_unreadable_one_says_unknown(page):
    card = card_of(page, "ordering.customers@1.0.0")
    never = copy.deepcopy(card["ports"])
    never[0]["runs"] = []
    never[0]["status"] = {**never[0]["status"], "last_status": None, "last_finished_at": None, "freshness": "never published",
                          "freshness_detail": "never published", "last_published_at": None}  # fmt: skip
    section = drawn(page, card, ports=never).find("section", "port")
    assert "no runs yet" in section.text() and section.find_all("table", "runs") == []
    assert facts(section)["last run"] == "no runs yet" and facts(section)["last published"] == "never"
    assert facts(section)["freshness"] == "never published"

    unreadable = copy.deepcopy(card["ports"])
    unreadable[0]["runs"] = []
    unreadable[0]["status"] = {**unreadable[0]["status"], "freshness": "unknown", "freshness_detail": "unknown"}
    section = drawn(page, card, ports=unreadable).find("section", "port")
    assert facts(section)["last run"] == "unknown" and facts(section)["freshness"] == "unknown"
    assert "runs unknown" in section.text()


def test_the_page_escapes_every_value_it_draws(page):
    card = card_of(page, "ordering.customers@1.0.0")
    evil = '<img src=x onerror="alert(1)"> & "q"'
    article = drawn(page, card, name=evil, purpose=evil, usage=evil, tags=[evil], owners=[evil])
    assert article.find_all("img") == []
    assert article.find("h3").raw() == evil and article.find("p", "meta").raw().endswith(evil)
    assert article.find("p", "tags").find("span", "tag").raw() == evil
    ports = copy.deepcopy(card["ports"])
    ports[0]["query"] = "</pre><script>alert(1)</script>"
    ports[0]["columns"][0]["name"] = evil
    again = drawn(page, card, ports=ports)
    assert again.find_all("script") == [] and again.find_all("img") == []
    assert again.find_all("pre")[1].raw() == "</pre><script>alert(1)</script>"


# --- C55 ----------------------------------------------------------------------------------------------------------


def test_readme_and_contract_links_are_relative_and_resolve(page, cards, built_mesh):
    root_href = page.data["root_href"]
    assert not Path(root_href).is_absolute() and "://" not in root_href
    assert (built_mesh / root_href).resolve() == ROOT.resolve()  # relative to the page's folder
    for c in page.data["cards"]:
        links = {a.text(): a.attrs["href"] for a in cards[c["key"]].find("p", "files").find_all("a")}
        assert links["contract"] == f"{root_href}/{c['contract']}"
        assert (built_mesh / links["contract"]).resolve().is_file(), links["contract"]
        assert (built_mesh / links["contract"]).resolve() == ROOT.resolve() / c["contract"]
        if c["readme"]:
            assert links["README"] == f"{root_href}/{c['readme']}"
            assert (built_mesh / links["README"]).resolve().is_file(), links["README"]
        else:
            assert "README" not in links
        assert all(not h.startswith(("/", "http", "file:")) for h in links.values())
    assert sum(1 for c in page.data["cards"] if c["readme"]) >= 10  # the mesh's products have READMEs


# --- C57 ----------------------------------------------------------------------------------------------------------


def test_reads_and_read_by_entries_link_to_existing_cards(page, cards, index):
    keys = set(cards)
    reads = read_by = 0
    for c in page.data["cards"]:
        lineage = cards[c["key"]].find("section", "lineage")
        items = {h.text(): h for h in lineage.find_all("h4")}
        entries = lineage.find_all("li")
        expected = []
        for r in c["reads"]:
            text = f"{r['input_name']}: {r['upstream_id']} v{r['upstream_version']} {r['upstream_port']}"
            expected.append((text + (f" {r['suffix']}" if r["suffix"] else ""), r["key"]))
        expected += [
            (f"{r['consumer_id']} v{r['consumer_version']} as {r['input_name']}", r["key"]) for r in c["read_by"]
        ]
        assert [entry(li) for li in entries] == [(text, f"#{key}" if key else None) for text, key in expected]
        for li in entries:
            for a in li.find_all("a"):
                assert a.attrs["href"][1:] in keys  # a card of the page
        assert ("Reads" in items) == bool(c["reads"]) and ("Read by" in items) == bool(c["read_by"])
        if not c["reads"]:
            assert "Reads: none" in lineage.text()
        if not c["read_by"]:
            assert "Read by: none" in lineage.text()
        reads += len(c["reads"])
        read_by += len(c["read_by"])
    assert reads == 19 == index.execute("SELECT count(*) FROM lineage").fetchone()[0]
    assert read_by == 18  # every edge but the one from the external feed

    audience = cards["marketing.campaign_audience@1.0.0"].find("section", "lineage")
    texts = [li.text() for li in audience.find_all("li")][:5]
    assert "customers: ordering.customers v1.0.0 customers.customers (restricted columns in clear)" in texts
    assert any(
        t.startswith("transactions: ordering.transactions v2.0.0") and t.endswith("(restricted columns hashed)")
        for t in texts
    )
    assert any(t.startswith("franchises: ordering.franchises v1.0.0") and not t.endswith(")") for t in texts)
    link = next(a for a in audience.find_all("a") if a.text().startswith("customers:"))
    assert link.attrs["href"] == "#ordering.customers@1.0.0"

    # the ACL feed is text, not a link
    ingredients = cards["catalog.ingredients@1.0.0"].find("section", "lineage")
    [feed] = ingredients.find_all("ul")[0].find_all("li")  # the only Reads entry
    assert feed.text().startswith("supplier_feed: catalog.supplier-feed v1.0.0 ")
    assert feed.text().endswith(" (external feed, ACL)")
    assert feed.find_all("a") == []
    assert cards["procurement.supply_risk@1.0.0"].find("section", "lineage").find("p", "none").text() == "Read by: none"


# --- C58 ----------------------------------------------------------------------------------------------------------


def test_the_page_states_its_build_time_count_and_freshness_at_build(page, cards, page_html):
    data = page.data
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", data["built_at"])
    header = page.run("return PortalFilters.headerText(DATA);")
    assert header.startswith(f"Built {data['built_at']}") and header.endswith("12 products")
    assert page.run("return PortalFilters.headerText({built_at: 'T', cards: [1]});") == "Built T  ·  1 product"
    ui = scripts_of(page_html)
    assert "headerText(data)" in ui["portal-ui"]
    assert 'id="built"' in page_html

    # every port is judged as of the build, and says so
    for c in data["cards"]:
        for port in c["ports"]:
            assert port["status"]["as_of"] == data["built_at"]
    fresh = [facts(s)["freshness"] for a in cards.values() for s in a.find_all("section", "port")]
    assert len(fresh) == 16 and set(fresh) == {"fresh at build"}, "run `task up` first: every port fresh"

    card = card_of(page, "ordering.customers@1.0.0")
    for freshness, detail, shown in [
        ("fresh", "fresh", "fresh at build"),
        ("stale", "stale (last published 2 days ago, promised every 1 day)",
         "stale at build (last published 2 days ago, promised every 1 day)"),
        ("no sla", "no sla", "no sla"),
        ("never published", "never published", "never published"),
        ("unknown", "unknown", "unknown"),
    ]:  # fmt: skip
        ports = copy.deepcopy(card["ports"])
        ports[0]["status"] = {**ports[0]["status"], "freshness": freshness, "freshness_detail": detail}
        assert facts(drawn(page, card, ports=ports).find("section", "port"))["freshness"] == shown


# --- lineage-graph C1 to C3: the graph data ---------------------------------------------------------------------


FEED = "catalog.supplier-feed@1.0.0"
DOMAINS = ["catalog", "marketing", "ordering", "procurement", "recommendations"]


def test_the_graph_data_has_a_bubble_per_domain_a_node_per_version_and_an_edge_per_lineage_edge(page, index):
    graph = page.data["graph"]
    assert graph["domains"] == DOMAINS
    products = [n for n in graph["nodes"] if not n["external"]]
    external = [n for n in graph["nodes"] if n["external"]]
    assert sorted(n["id"] for n in products) == sorted(c["key"] for c in page.data["cards"]) and len(products) == 12
    assert [(n["id"], n["name"]) for n in external] == [(FEED, "catalog.supplier-feed v1.0.0")]
    edges = sorted((e["source"], e["target"], e["input"]) for e in graph["edges"])
    expected = sorted(
        (f"{r['upstream_id']}@{r['upstream_version']}", f"{r['consumer_id']}@{r['consumer_version']}", r["input_name"])
        for r in index.execute("SELECT * FROM lineage")
    )
    assert edges == expected and len(edges) == 19
    ids = {n["id"] for n in graph["nodes"]}
    assert all(s in ids and t in ids for s, t, _ in edges)
    between = [i for s, t, i in edges if (s, t) == ("catalog.products@2.1.0", "procurement.supply_risk@1.0.0")]
    assert sorted(between) == ["products", "recipe_lines"]  # one edge per input, never merged


def test_each_product_node_is_in_its_domain_and_the_external_feed_in_none(page):
    domain = {c["key"]: c["domain"] for c in page.data["cards"]}
    for n in page.data["graph"]["nodes"]:
        assert n["domain"] == (None if n["external"] else domain[n["id"]]), n["id"]
    by_id = {n["id"]: n for n in page.data["graph"]["nodes"]}
    assert by_id["catalog.products@1.0.0"]["domain"] == by_id["catalog.products@2.1.0"]["domain"] == "catalog"
    assert by_id[FEED]["domain"] is None


def test_each_node_carries_its_short_label_status_and_card_key(page):
    cards = {c["key"]: c for c in page.data["cards"]}
    nodes = page.data["graph"]["nodes"]
    assert len(nodes) == 13
    for n in nodes:
        if n["external"]:
            assert (n["label"], n["status"], n["card"]) == ("catalog.supplier-feed v1.0.0", None, None)
            continue
        c = cards[n["id"]]
        assert n["label"] == f"{c['id'].removeprefix(c['domain'] + '.')} v{c['version']}", n["id"]
        assert n["status"] == c["status"] and n["card"] == c["key"]
    v2 = next(n for n in nodes if n["id"] == "catalog.products@2.1.0")
    assert (v2["label"], v2["card"], v2["status"]) == ("products v2.1.0", "catalog.products@2.1.0", "active")


# --- lineage-graph C4, C5, C38: colours, the legend, the bakery look ---------------------------------------------

# criterion 4: slot -> (light hue, light tint, dark hue, dark tint)
SLOTS = {
    1: ("#b7791f", "#f7e7c6", "#e3b15a", "#3a2d14"),
    2: ("#b4405e", "#f6dde3", "#e7839c", "#3b1d25"),
    3: ("#5f7f2e", "#e4edd3", "#a9c77a", "#26301a"),
    4: ("#2f8273", "#d6ede8", "#7fcdbe", "#173029"),
    5: ("#4a5a9a", "#dee2f2", "#9da9e0", "#1f2440"),
}
# every colour in style.css at bcc97d2, before this feature
BEFORE = {
    "#17140f", "#211d16", "#231f1a", "#2a251c", "#2d6a3e", "#3a2c1a", "#3a342a", "#6a6157", "#7fcf93", "#8a4b12",
    "#9a3412", "#a39a8a", "#ddd5c8", "#e8b074", "#ece5d8", "#f0a070", "#f1ece3", "#f6e8d6", "#fbf8f3", "#ffffff",
}  # fmt: skip
DISPLAY = '"Iowan Old Style", "Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif'


def style_of(page_html) -> str:
    return parse(page_html).find("style").raw()


def tokens(css: str) -> tuple[dict, dict]:
    """The custom properties of the light scheme (``:root[data-theme="light"]``) and of the dark one (``:root``)."""
    dark_at = css.index(":root {")
    light_at = css.index(':root[data-theme="light"] {')
    dark_block = css[dark_at : css.index("\n}\n", dark_at)]
    light_block = css[light_at : css.index("\n}\n", light_at)]

    def props(block):
        return {k: v.strip() for k, v in re.findall(r"(--[\w-]+):\s*([^;]+);", block)}

    return {**props(dark_block), **props(light_block)}, props(dark_block)  # light is the root and its overrides


def luminance(hex_colour: str) -> float:
    rgb = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_the_domain_colour_tokens_meet_wcag_contrast_in_both_schemes(page_html):
    light, dark = tokens(style_of(page_html))
    for s, (lh, lt, dh, dt) in SLOTS.items():
        assert (light[f"--d{s}-hue"], light[f"--d{s}-tint"]) == (lh, lt), s
        assert (dark[f"--d{s}-hue"], dark[f"--d{s}-tint"]) == (dh, dt), s
    on_tint, against_page = [], []
    for scheme in (light, dark):
        for s in SLOTS:
            on_tint.append(contrast(scheme["--text"], scheme[f"--d{s}-tint"]))
            against_page.append(contrast(scheme[f"--d{s}-hue"], scheme["--surface"]))
    assert (light["--surface"], dark["--surface"]) == ("#ffffff", "#211d16")
    assert min(on_tint) >= 4.5 and round(min(on_tint), 1) == 10.7
    assert min(against_page) >= 3 and round(min(against_page), 1) == 3.6


def test_the_legend_names_each_domain_deprecated_external_feed_context_and_dot_size(page, page_html):
    assert parse(page_html).find_all("div", "legend")[0].attrs["id"] == "legend"
    legend = parse(page.run("return PortalGraph.create(DATA).legend();"))
    keys = legend.find_all("span", "key")
    colours = ["wheat crust", "raspberry jam", "pistachio", "mint icing", "blueberry"]
    for i, (d, colour) in enumerate(zip(DOMAINS, colours, strict=True)):
        assert keys[i].text() == f"{d} · {colour}" and f"slot-{i + 1}" in keys[i].classes()
        assert keys[i].find_all("i", "swatch")
    assert [k.text() for k in keys[5:]] == ["deprecated", "external feed", "context", "a bigger dot has more edges"]
    assert keys[5].find_all("i", "hollow") and keys[6].find_all("i", "diamond") and keys[7].find_all("i", "context")


def test_the_bakery_look_uses_the_system_serif_and_adds_only_the_five_domain_colours(page_html):
    css = style_of(page_html)
    light, dark = tokens(css)
    assert light["--display"] == DISPLAY
    assert re.search(r"h1, h2, h3 \{\s*font-family: var\(--display\);", css)
    assert "@font-face" not in css and "url(" not in css and "@import" not in css
    assert (light["--bg"], light["--accent"]) == ("#fbf8f3", "#8a4b12")
    assert (dark["--bg"], dark["--accent"]) == ("#17140f", "#e8b074")
    allowed = BEFORE | {c for colours in SLOTS.values() for c in colours}
    assert len(allowed) == 40
    own = {k: v for k, v in scripts_of(page_html).items() if k not in {"portal-data", "portal-cytoscape"}}
    for name, text in [("style", css), *own.items()]:
        found = {c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", text)}
        assert found <= allowed, (name, found - allowed)
        assert not re.search(r"\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(", text), name
    declarations = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)  # comments may name colours
    named = re.findall(
        r":\s*(?:[\w-]+\s+)*(red|green|blue|white|black|gray|grey|orange|yellow|purple|pink|brown)\b", declarations
    )
    assert named == []


# --- lineage-graph C32, C33: nothing from the network, and the graph that cannot be drawn ----------------------


def test_the_page_loads_nothing_from_the_network_and_inlines_the_vendored_cytoscape(page, page_html):
    tree = parse(page_html)
    for el in tree.find_all():
        for attr in ("src", "href", "action", "poster", "srcset"):
            value = el.attrs.get(attr, "")
            assert not re.match(r"(https?:)?//", value.strip(), re.IGNORECASE), (el.tag, attr, value)
    assert tree.find_all("link") == [] and tree.find_all("iframe") == []
    assert all("src" not in s.attrs for s in tree.find_all("script"))
    assert "mermaid" not in page_html.lower()

    scripts = scripts_of(page_html)
    assert list(scripts) == ["portal-data", "portal-unicode61", "portal-search", "portal-filters", "portal-graph",
                             "portal-cytoscape", "portal-ui"]  # fmt: skip
    vendored = (PORTAL / "cytoscape.min.js").read_bytes()
    assert len(vendored) == 373_734 and b"Cytoscape Consortium" in vendored[:200]
    assert scripts["portal-cytoscape"].encode("utf-8") == vendored  # inlined byte for byte
    for name in ("portal-unicode61", "portal-search", "portal-filters", "portal-graph", "portal-ui"):
        code = scripts[name]
        assert not re.search(r"\bfetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon|importScripts|import\s*\(", code), name
        assert "http://" not in code and "https://" not in code, name
    [style] = tree.find_all("style")
    assert not re.search(r"@import|url\(", style.raw())

    # Cytoscape draws no compound parent: the bubbles are the page's own
    elements = page.run("return PortalGraph.create(DATA).elements();")
    assert len(elements) == 32 and all("parent" not in e["data"] for e in elements)  # 13 nodes, 19 edges
    assert 'layout: { name: "preset" }' in scripts["portal-ui"]


# ui.js under Node, on a document of stub elements and with no Cytoscape: drawing the graph throws.
UI_STUB = """
const listeners = {};
const els = {};
function element(id) {
  return {
    id, textContent: "", innerHTML: "", hidden: false, value: "", checked: false, className: "", offsetHeight: 40,
    dataset: {}, style: { setProperty() {}, removeProperty() {} },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    addEventListener(type, fn) { (listeners[id + ":" + type] ||= []).push(fn); },
    append() {}, replaceChildren() { this.innerHTML = ""; }, querySelectorAll() { return []; },
    querySelector() { return null; }, scrollIntoView() {}, focus() {},
  };
}
globalThis.window = globalThis;
globalThis.document = {
  getElementById(id) { return id === "portal-data" ? { textContent: PAGE_DATA } : (els[id] ||= element(id)); },
  createElement(tag) { return element(tag); },
  documentElement: { attributes: {}, style: { setProperty() {} }, setAttribute(k, v) { this.attributes[k] = v; } },
  addEventListener(type, fn) { (listeners["document:" + type] ||= []).push(fn); },
};
globalThis.addEventListener = (type, fn) => { (listeners["window:" + type] ||= []).push(fn); };
globalThis.location = { hash: "", pathname: "/index.html", search: "" };
globalThis.history = { replaceState() {} };
globalThis.getComputedStyle = () => ({ getPropertyValue: () => "" });
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
globalThis.requestAnimationFrame = () => 0;
"""

UI_RUNNER = """
const fs = require("fs"), vm = require("vm");
const job = JSON.parse(fs.readFileSync(0, "utf8"));
const ctx = { TextEncoder, TextDecoder, console, PAGE_DATA: job.data };
if (job.storage) {
  const store = { ...job.storage };
  ctx.localStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = String(v); }, store };
}
vm.createContext(ctx);
for (const code of job.scripts) vm.runInContext(code, ctx);
process.stdout.write(JSON.stringify(vm.runInContext("(() => {" + job.body + "})()", ctx)));
"""


UI_SCRIPTS = ["portal-unicode61", "portal-search", "portal-filters", "portal-graph", "portal-ui"]


def run_ui(scripts: dict, body: str, storage: dict | None = None):
    job = {"scripts": [UI_STUB, *[scripts[s] for s in UI_SCRIPTS]], "data": scripts["portal-data"], "body": body}
    if storage is not None:
        job["storage"] = storage
    proc = subprocess.run(
        [shutil.which("node"), "-e", UI_RUNNER], input=json.dumps(job), capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_the_page_says_the_graph_could_not_be_drawn_when_drawing_throws(page_html):
    scripts = scripts_of(page_html)
    assert "portal-cytoscape" in scripts  # the real page has it; this run leaves it out, so `cytoscape` is undefined
    body = """
        const message = els["graph-message"];
        const drawn = { text: message.textContent, hidden: message.hidden };
        els.q.value = "email";
        for (const fn of listeners["q:input"]) fn();
        return { drawn, cards: (els.app.innerHTML.match(/<article /g) || []).length,
                 count: els.count.textContent, graph: els.graph.innerHTML };
    """
    got = run_ui(scripts, body)  # drawing threw, and the page went on
    message = "The lineage graph could not be drawn; each card's Reads and Read by list the same links."
    assert got["drawn"] == {"text": message, "hidden": False}
    assert got["cards"] == 2 and got["count"] == "2 of 12 products"  # search and filters work as before
    assert "The lineage graph needs internet access" not in page_html


# --- the name and the colour scheme (user, 2026-11-01) --------------------------------------------------------------


def test_the_page_is_named_bakemesh_portal_and_opens_dark_with_a_light_switch(page_html):
    tree = parse(page_html)
    assert tree.find("title").text() == "bakemesh portal" and tree.find("h1").text() == "bakemesh portal"
    switch = tree.find("div", "theme")
    assert [(b.text(), b.attrs["data-theme-set"], b.attrs["aria-pressed"]) for b in switch.find_all("button")] == [
        ("Dark", "dark", "true"), ("Light", "light", "false"),
    ]  # fmt: skip
    css = style_of(page_html)
    assert "prefers-color-scheme" not in css  # the system's setting no longer decides
    dark_root = css[css.index(":root {") : css.index("\n}\n", css.index(":root {"))]
    assert "color-scheme: dark;" in dark_root and "--bg: #17140f;" in dark_root
    light_root = css[css.index(':root[data-theme="light"] {') :]
    assert "color-scheme: light;" in light_root[: light_root.index("}")]

    scripts = scripts_of(page_html)
    press = """
        const opened = document.documentElement.attributes["data-theme"];
        const light = { dataset: { themeSet: "light" } };
        for (const fn of listeners["theme:click"]) fn({ target: { closest: () => light } });
        return { opened, after: document.documentElement.attributes["data-theme"],
                 stored: typeof localStorage === "undefined" ? null : localStorage.store["bakemesh-portal-theme"] };
    """
    assert run_ui(scripts, press, storage={}) == {"opened": "dark", "after": "light", "stored": "light"}
    # a choice made before is how the page opens; with no storage at all it opens dark and still switches
    reopened = run_ui(scripts, 'return document.documentElement.attributes["data-theme"];',
                      storage={"bakemesh-portal-theme": "light"})  # fmt: skip
    assert reopened == "light"
    assert run_ui(scripts, press) == {"opened": "dark", "after": "light", "stored": None}
