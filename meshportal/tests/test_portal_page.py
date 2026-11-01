"""The built page as served: its embedded data, its scripts and the cards its script draws (door 4).

The cards are drawn in the browser by ``ui.js`` from ``PortalFilters.renderCard``, a DOM-free function that returns the
card's escaped HTML. These tests run it under Node for every card of the real mesh and parse what it returns with
``html.parser``. They also cross-check the embedded data against ``index.sqlite``, so the facts the page shows are the
facts the index holds. Drawing them (layout, the graph, scrolling) is checked in a browser, not here.

The real mesh must have been run (``task up``): its ports must have runs to be ``fresh at build``.
"""

import copy
import re
import sqlite3
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"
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
    assert len(keys) == 11 and len(set(keys)) == 11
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

    # each card is one element whose id is the anchor, and `catalog.products@2.0.0` is one of them
    assert list(cards) == keys
    assert all(a.tag == "article" and "card" in a.classes() for a in cards.values())
    assert "catalog.products@2.0.0" in cards
    assert cards["catalog.products@2.0.0"].find("h3").text() == "Cookie menu"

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
    # the three products with a column tagged pii show that tag on a column
    with_pii = {k for k, a in cards.items() if any(td.text() == "pii" for td in a.find_all("td", "pii"))}
    assert with_pii == {"ordering.customers@1.0.0", "ordering.transactions@1.0.0", "marketing.campaign_audience@1.0.0"}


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
    assert migration.find_all("p")[0].text() == "Superseded by catalog.products v2.0.0"
    assert migration.find("a").attrs["href"] == "#catalog.products@2.0.0"
    assert migration.find_all("p")[1].text() == (
        "Still read by: recommendations.next_cookie, recommendations.product_affinity"
    )
    assert not cards["catalog.products@2.0.0"].find_all("section", "migration")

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
    assert reads == 18 == index.execute("SELECT count(*) FROM lineage").fetchone()[0]
    assert read_by == 17  # every edge but the one from the external feed

    audience = cards["marketing.campaign_audience@1.0.0"].find("section", "lineage")
    texts = [li.text() for li in audience.find_all("li")][:5]
    assert "customers: ordering.customers v1.0.0 customers.customers (restricted columns in clear)" in texts
    assert any(
        t.startswith("transactions: ordering.transactions v1.0.0") and t.endswith("(restricted columns hashed)")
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
    assert header.startswith(f"Built {data['built_at']}") and header.endswith("11 products")
    assert page.run("return PortalFilters.headerText({built_at: 'T', cards: [1]});") == "Built T  ·  1 product"
    ui = scripts_of(page_html)
    assert "headerText(data)" in ui["portal-ui"]
    assert 'id="built"' in page_html

    # every port is judged as of the build, and says so
    for c in data["cards"]:
        for port in c["ports"]:
            assert port["status"]["as_of"] == data["built_at"]
    fresh = [facts(s)["freshness"] for a in cards.values() for s in a.find_all("section", "port")]
    assert len(fresh) == 14 and set(fresh) == {"fresh at build"}, "run `task up` first: every port fresh"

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


# --- C59 ----------------------------------------------------------------------------------------------------------


def test_the_lineage_graph_source_has_a_node_per_version_and_an_edge_per_lineage_edge(page, index, page_html):
    lines = [line.strip() for line in page.data["graph"].splitlines()]
    assert lines[0] == "flowchart LR"
    nodes = dict(re.findall(r'^(\w+)\[/?"(.+?)"/?\]$', "\n".join(lines[1:]), re.MULTILINE))
    edges = re.findall(r"^(\w+) -->\|(\w+)\| (\w+)$", "\n".join(lines[1:]), re.MULTILINE)
    assert len(nodes) == 12 and len(edges) == 18
    assert len(lines) == 1 + 12 + 18  # nothing else in the source

    versions = {f"{c['id']} v{c['version']}" for c in page.data["cards"]}
    drawn_versions = {label for ident, label in nodes.items() if ident.startswith("p")}
    assert drawn_versions == versions and len(drawn_versions) == 11
    external = [label for ident, label in nodes.items() if ident.startswith("x")]
    assert external == ["catalog.supplier-feed v1.0.0 (external feed)"]

    by_label = {label: ident for ident, label in nodes.items()}
    expected = set()
    for r in index.execute("SELECT * FROM lineage"):
        up = f"{r['upstream_id']} v{r['upstream_version']}"
        source = by_label.get(up) or by_label[up + " (external feed)"]
        expected.add((source, r["input_name"], by_label[f"{r['consumer_id']} v{r['consumer_version']}"]))
    assert set(edges) == expected and len(expected) == 18

    # the page draws exactly this source, and says what it shows when Mermaid cannot load
    ui = scripts_of(page_html)["portal-ui"]
    assert "data.graph" in ui and "mermaid.run" in ui
    message = "The lineage graph needs internet access; each card's Reads and Read by list the same links."
    assert message in ui
    assert "window.PortalUI && window.PortalUI.graphUnavailable()" in page_html


# --- C62 ----------------------------------------------------------------------------------------------------------


def test_the_page_loads_only_the_pinned_mermaid_script(page, cards, page_html):
    tree = parse(page_html)
    srcs = [s.attrs["src"] for s in tree.find_all("script") if "src" in s.attrs]
    assert srcs == [MERMAID]
    assert tree.find_all("link") == []
    assert tree.find_all("img") == [] and tree.find_all("iframe") == []
    for node in [tree, *cards.values()]:
        for attr in ("src", "href", "action", "poster", "srcset"):
            for el in [node, *node.find_all()]:
                value = el.attrs.get(attr, "")
                assert not re.match(r"(https?:)?//", value) or value == MERMAID, (attr, value)

    # nothing in the page's own code reaches the network
    own = {k: v for k, v in scripts_of(page_html).items() if k != "portal-data"}
    assert set(own) == {"portal-unicode61", "portal-search", "portal-filters", "portal-ui"}
    for name, code in own.items():
        assert not re.search(r"\bfetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon|importScripts|import\s*\(", code), name
        assert "http://" not in code and "https://" not in code, name
    [style] = tree.find_all("style")
    assert not re.search(r"@import|url\(", style.raw())

    # opened from disk the page needs no server: searching `email` lists the two cards
    found = page.run('return PortalSearch.create(DATA).rank("email").map((r) => r.key);')
    assert set(found) == {"ordering.customers@1.0.0", "marketing.campaign_audience@1.0.0"} and len(found) == 2
