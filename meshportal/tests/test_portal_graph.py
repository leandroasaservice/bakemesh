"""The lineage graph's rules, run under Node as ``graph.js`` is embedded in the built page (lineage-graph, door 1).

What the graph shows for a search, what a hover or a selection lights, where the nodes start and settle, the domain
bubbles, the panels and the legend are pure functions of ``PortalGraph``; ``ui.js`` only hands them to Cytoscape and
the canvas. These tests run them on the real mesh's embedded data (``task up`` first). Drawing, gestures, widths and
motion are checked in a browser (the walk), not here.
"""

import copy
import json
import math
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

FEED = "catalog.supplier-feed@1.0.0"
ING = "catalog.ingredients@1.0.0"
P1 = "catalog.products@1.0.0"
P2 = "catalog.products@2.1.0"
CA = "marketing.campaign_audience@1.0.0"
FCS = "marketing.franchise_campaign_summary@1.0.0"
CUS = "ordering.customers@1.0.0"
FR = "ordering.franchises@1.0.0"
TR = "ordering.transactions@1.0.0"  # deprecated, read by no product (AD-016)
TR2 = "ordering.transactions@2.0.0"
SR = "procurement.supply_risk@1.0.0"
NC = "recommendations.next_cookie@1.0.0"
PA = "recommendations.product_affinity@1.0.0"
DOMAINS = ["catalog", "marketing", "ordering", "procurement", "recommendations"]
COLOURS = {  # criterion 4, for the stylesheet: page colours and the five hues and tints, light
    "surface": "#ffffff", "text": "#231f1a", "muted": "#6a6157", "font": "system-ui", "display": "Georgia",
    "mono": "monospace", "hue": ["#b7791f", "#b4405e", "#5f7f2e", "#2f8273", "#4a5a9a"],
    "tint": ["#f7e7c6", "#f6dde3", "#e4edd3", "#d6ede8", "#dee2f2"],
}  # fmt: skip
EVIL = '<img src=x onerror="alert(1)"> & "q"'


def run(page, body: str, data=None):
    """``body`` with ``G`` the graph of the page's data, and ``shownFor(q, filters)`` what a search leaves in it."""
    prelude = (
        "const G = PortalGraph.create(DATA);"
        "const S = PortalSearch.create(DATA);"
        "const matchesFor = (q, f) => PortalFilters.apply(S.rank(q), f || {}).map((r) => r.card.key);"
        "const shownFor = (q, f) => G.shown(matchesFor(q, f));"
    )
    return page.run(prelude + body, data=data)


def edges_of(page, indices) -> set[tuple[str, str, str]]:
    edges = page.data["graph"]["edges"]
    return {(edges[i]["source"], edges[i]["target"], edges[i]["input"]) for i in indices}


def lineage(index) -> list[tuple[str, str, str]]:
    """``(source, target, input)`` per lineage row, upstream and consumer as ``<id>@<version>``."""
    return [
        (f"{r['upstream_id']}@{r['upstream_version']}", f"{r['consumer_id']}@{r['consumer_version']}", r["input_name"])
        for r in index.execute("SELECT * FROM lineage")
    ]


@pytest.fixture(scope="module")
def index(built_mesh):
    con = sqlite3.connect(built_mesh / "index.sqlite")
    con.row_factory = sqlite3.Row
    return con


# --- C4, C5, C6: colours, dots, labels ----------------------------------------------------------------------------


def test_domains_take_colour_slots_in_name_order_and_a_sixth_wraps_to_slot_1(page):
    got = run(page, "return G.domains.map((d) => [d, G.slot(d)]);")
    assert got == [[d, i + 1] for i, d in enumerate(DOMAINS)]
    six = {"graph": {"domains": list("abcdef"), "nodes": [], "edges": []}, "cards": [], "domains": {}}
    got = page.run("const G = PortalGraph.create(DATA); return DATA.graph.domains.map((d) => G.slot(d));", data=six)
    assert got == [1, 2, 3, 4, 5, 1]


def test_each_dot_is_sized_by_its_edge_count(page):
    degree = {n["id"]: 0 for n in page.data["graph"]["nodes"]}
    for e in page.data["graph"]["edges"]:
        degree[e["source"]] += 1
        degree[e["target"]] += 1
    sizes = run(page, "return Object.fromEntries(G.nodes.map((n) => [n.id, G.size(n.id)]));")
    assert len(sizes) == 13
    for node, size in sizes.items():
        assert size == pytest.approx(16 + 6 * math.sqrt(degree[node])), node
    assert degree[CA] == 6 and round(sizes[CA], 1) == 30.7 and max(sizes, key=sizes.get) == CA
    assert degree[CUS] == 1 and sizes[CUS] == 22
    # the size reaches Cytoscape as each node's `size`, which the stylesheet uses for width and height
    elements = run(page, "return G.elements().filter((e) => e.group === 'nodes');")
    assert {e["data"]["id"]: e["data"]["size"] for e in elements} == sizes


def rules(page) -> list[tuple[str, dict]]:
    return [(r["selector"], r["style"]) for r in page.run(f"return PortalGraph.style({json.dumps(COLOURS)});")]


def test_deprecated_dots_are_hollow_and_dashed_and_the_external_feed_a_grey_diamond(page):
    elements = {e["data"]["id"]: e for e in run(page, "return G.elements().filter((e) => e.group === 'nodes');")}
    assert elements[P1]["classes"].split() == ["product", "deprecated"] and elements[P1]["data"]["slot"] == 1
    assert elements[TR]["classes"].split() == ["product", "deprecated"] and elements[TR]["data"]["slot"] == 3
    assert elements[FEED]["classes"] == "external"
    assert all(elements[k]["classes"] == "product" for k in elements if k not in {P1, TR, FEED})
    style = rules(page)
    order = [s for s, _ in style]
    sheet = dict(style)
    assert sheet["node.product, node.external"]["width"] == "data(size)"
    assert sheet["node.deprecated"]["border-style"] == "dashed"
    assert sheet["node.external"]["shape"] == "diamond"
    assert sheet["node.external"]["background-color"] == COLOURS["muted"]  # grey
    for s in range(1, 6):
        hue = COLOURS["hue"][s - 1]
        assert sheet[f"node.product[slot = {s}]"]["background-color"] == hue
        hollow = sheet[f"node.deprecated[slot = {s}]"]
        assert hollow["background-color"] == COLOURS["surface"] and hollow["border-color"] == hue
        # a deprecated node is also a product: its hollow rule must come after the filled one to win
        assert order.index(f"node.deprecated[slot = {s}]") > order.index(f"node.product[slot = {s}]")


def test_an_empty_search_shows_every_bubble_node_and_edge(page):
    v = run(page, "return shownFor('');")
    assert len(v["nodes"]) == 13 and len(v["edges"]) == 19 and v["domains"] == DOMAINS
    assert v["context"] == [FEED]  # the feed is shown as what `catalog.ingredients` reads


def test_an_edge_is_labelled_only_while_lit(page):
    edges = run(page, "return G.elements().filter((e) => e.group === 'edges');")
    assert [e["data"]["label"] for e in edges] == [e["input"] for e in page.data["graph"]["edges"]]
    style = rules(page)
    sheet = dict(style)
    assert sheet["edge"]["label"] == "data(label)" and sheet["edge"]["text-opacity"] == 0
    assert sheet["edge.lit"]["text-opacity"] == 1
    assert [s for s, st in style if st.get("text-opacity", 0) > 0] == ["edge.lit"]


# --- C7, C8: row places and the forces ----------------------------------------------------------------------------


def longest_paths(edges) -> dict[str, int]:
    ups: dict[str, list[str]] = {}
    for s, t, _ in edges:
        ups.setdefault(t, []).append(s)
        ups.setdefault(s, [])

    def depth(n):
        return max((depth(u) + 1 for u in ups[n]), default=0)

    return {n: depth(n) for n in ups}


def test_depth_is_the_longest_path_from_a_node_that_reads_nothing(page, index):
    # a node with no edge at all (transactions v1, read by nobody since AD-016) reads nothing: depth 0
    expected = {n["id"]: 0 for n in page.data["graph"]["nodes"]} | longest_paths(lineage(index))
    got = run(page, "return Object.fromEntries(G.nodes.map((n) => [n.id, G.depth(n.id)]));")
    assert got == expected and len(got) == 13
    # transactions v2 reads products v2 (depth 2), so everything downstream of the sales sits deeper (AD-016)
    assert got[TR2] == 3 and got[TR] == 0 and got[PA] == 4 and got[NC] == 5
    assert got[FCS] == 7 and got[SR] == 4 and got[P1] == 0 and got[CA] == 6


def rows(places: dict) -> list[list[str]]:
    """The row places as rows top to bottom, each the node ids left to right."""
    out: dict[int, list] = {}
    for node, p in places.items():
        out.setdefault(p["row"], []).append((p["x"], node))
    for row, nodes in out.items():
        assert all(places[n]["y"] == places[nodes[0][1]]["y"] for _, n in nodes), row
    return [[n for _, n in sorted(out[r])] for r in sorted(out)]


def test_row_places_on_the_mesh_put_procurement_beside_recommendations_in_row_3(page):
    places = run(page, "return G.rowPlaces(shownFor('').nodes);")
    assert rows(places) == [
        [FEED, CUS, FR, TR, TR2],  # row 1: the feed, then `ordering` (depths 0, 0, 0, 3: mean 0.75)
        [P1, ING, P2],  # row 2: `catalog` (by depth: 0, 1, 2; mean 1)
        [SR, PA, NC],  # row 3: `procurement` (depth 4), then `recommendations` (depths 4 and 5, mean 4.5)
        [CA, FCS],  # row 4: `marketing` (depths 6 and 7, mean 6.5); the empty rows between close up
    ]
    ys = sorted({p["y"] for p in places.values()})
    assert len(ys) == 4 and ys[0] < ys[1] < ys[2] < ys[3]  # row 1 on top


def test_row_places_close_up_the_rows_the_procurement_filter_empties(page):
    places = run(page, "return G.rowPlaces(shownFor('', {domain: 'procurement'}).nodes);")
    assert rows(places) == [[ING, P2], [TR2], [SR]]  # `catalog` (mean 1.5), `ordering` (3), `procurement` (4)


SETTLED = """
const v = shownFor('');
const sim = G.layout();
sim.show(v, true);
sim.settle();
const at = sim.positions();
"""


def test_settled_bubbles_do_not_overlap_and_dots_keep_70_to_150_from_their_domain(page):
    got = run(page, SETTLED + """
        const bs = G.bubbles(v, at);
        const xs = Object.values(at).map((p) => p.x), ys = Object.values(at).map((p) => p.y);
        let points = 0, inTwo = 0;
        for (let x = Math.min(...xs) - 200; x <= Math.max(...xs) + 200; x += 7) {
          for (let y = Math.min(...ys) - 200; y <= Math.max(...ys) + 200; y += 7) {
            points++;
            if (bs.filter((b) => PortalGraph.inside(b.members, b.others, x, y)).length > 1) inTwo++;
          }
        }
        return {points, inTwo, running: sim.running(), groups: bs.map((b) => b.members.map((m) => [m.id, m.x, m.y]))};
    """)  # fmt: skip
    assert got["running"] is False
    assert got["points"] > 10_000 and got["inTwo"] == 0
    for group in got["groups"]:
        for node, x, y in group:
            others = [math.hypot(x - ox, y - oy) for other, ox, oy in group if other != node]
            if others:
                assert 70 <= min(others) <= 150, (node, min(others))


def test_a_domain_of_4_or_5_dots_still_keeps_them_70_to_150_apart(page):
    # every two dots of a domain are sprung to rest 100 apart, which 4 dots cannot all be; the spacing force keeps
    # the 70 floor anyway (cookie-identity C33). Here ordering gets a 5th dot with no edge, recommendations a 3rd and
    # a 4th read from transactions v2.
    data = copy.deepcopy(page.data)
    graph = data["graph"]
    template = next(n for n in graph["nodes"] if n["id"] == CUS)
    extra = {
        "ordering": ["ordering.extra@1.0.0"],
        "recommendations": ["recommendations.a@1.0.0", "recommendations.b@1.0.0"],
    }
    for domain, ids in extra.items():
        for node_id in ids:
            graph["nodes"].append({**template, "id": node_id, "name": node_id, "label": node_id, "domain": domain,
                                   "card": node_id})  # fmt: skip
    graph["edges"] += [{"source": TR2, "target": t, "input": "transactions"} for t in extra["recommendations"]]
    got = page.run("""
        const G = PortalGraph.create(DATA);
        const v = G.shown(G.nodes.filter((n) => !n.external).map((n) => n.id));
        const sim = G.layout();
        sim.show(v, true);
        sim.settle();
        const at = sim.positions();
        return {running: sim.running(), groups: G.bubbles(v, at).map((b) => [b.domain, b.members.map((m) => [m.id, m.x, m.y])])};
    """, data=data)  # fmt: skip
    assert got["running"] is False
    sizes = {domain: len(members) for domain, members in got["groups"]}
    assert sizes["ordering"] == 5 and sizes["recommendations"] == 4
    for domain, group in got["groups"]:
        if domain not in extra:  # the claim is about the grown domains; the real mesh's test covers the rest
            continue
        for node, x, y in group:
            others = [math.hypot(x - ox, y - oy) for other, ox, oy in group if other != node]
            assert 70 <= min(others) <= 150, (domain, node, min(others))


def test_settled_depth_0_nodes_sit_above_depth_3_and_more(page):
    got = run(page, SETTLED + "return G.nodes.map((n) => [G.depth(n.id), at[n.id].y]);")
    top = [y for d, y in got if d == 0]
    bottom = [y for d, y in got if d >= 3]
    assert len(top) == 5 and len(bottom) == 6  # transactions v2 and everything it feeds sit at depth 3 and more
    assert sum(top) / len(top) < sum(bottom) / len(bottom)  # y grows downwards on the page


def test_settling_from_the_row_places_is_deterministic(page):
    first = run(page, SETTLED + "return at;")
    again = run(page, SETTLED + "return at;")
    assert first == again and len(first) == 13


# --- C9: the field outline ----------------------------------------------------------------------------------------


def expected_field(members, others, x, y) -> float:
    def k(d2, r):
        return 0 if d2 >= r * r else (1 - d2 / (r * r)) ** 2

    own = sum(k((x - m["x"]) ** 2 + (y - m["y"]) ** 2, 120 + m["r"]) for m in members)
    away = sum(k((x - o["x"]) ** 2 + (y - o["y"]) ** 2, 70 + o["r"]) for o in others)
    return own - 1.4 * away


def test_the_field_is_the_sum_criterion_38_gives(page):
    members = [{"x": 0, "y": 0, "r": 11}, {"x": 100, "y": 20, "r": 15}]
    others = [{"x": 200, "y": 0, "r": 12}, {"x": 60, "y": 150, "r": 20}]
    points = [[0, 0], [50, 10], [130, 0], [180, 5], [60, 100], [-140, 0], [300, 300], [100, 20]]
    got = page.run(
        f"return {json.dumps(points)}.map(([x, y]) => PortalGraph.field({json.dumps(members)}, {json.dumps(others)}, x, y));"
    )
    for (x, y), value in zip(points, got, strict=True):
        assert value == pytest.approx(expected_field(members, others, x, y)), (x, y)
    assert page.run("return PortalGraph.FIELD;")["threshold"] == 0.75
    inside = page.run(
        f"return {json.dumps(points)}.map(([x, y]) => PortalGraph.inside({json.dumps(members)}, {json.dumps(others)}, x, y));"
    )
    assert inside == [expected_field(members, others, x, y) > 0.75 for x, y in points]


def test_two_dots_150_apart_make_one_bubble_and_300_apart_two(page):
    def midpoint_inside(gap):
        members = [{"x": 0, "y": 0, "r": 11}, {"x": gap, "y": 0, "r": 11}]
        return page.run(f"return PortalGraph.inside({json.dumps(members)}, [], {gap / 2}, 0);")

    assert midpoint_inside(150) is True  # one bubble around both
    assert midpoint_inside(300) is False  # the outline pinches off between them: two


def test_every_settled_dot_is_inside_its_own_bubble_and_no_other(page):
    got = run(page, SETTLED + """
        return G.bubbles(v, at).map((b) => ({
          domain: b.domain,
          own: b.members.map((m) => PortalGraph.inside(b.members, b.others, m.x, m.y)),
          foreign: b.others.map((o) => [o.id, PortalGraph.inside(b.members, b.others, o.x, o.y)]),
        }));
    """)  # fmt: skip
    assert [b["domain"] for b in got] == DOMAINS
    for b in got:
        assert all(b["own"]), b["domain"]
        assert not [o for o, inside in b["foreign"] if inside], b["domain"]
    # the feed is in no bubble: it is never a member, always one of the others
    assert all(FEED in [o for o, _ in b["foreign"]] for b in got)


# --- C10, C11: dragging, re-showing, Reset layout -----------------------------------------------------------------


def test_a_held_node_pulls_its_neighbours_and_nothing_stays_pinned_after_release(page):
    got = run(page, SETTLED + """
        const before = sim.positions();
        const held = before["catalog.ingredients@1.0.0"];
        sim.hold("catalog.ingredients@1.0.0", held.x + 200, held.y);
        for (let i = 0; i < 240; i++) sim.step();  // the forces settle around the held node
        const during = sim.positions();
        const pinnedWhileHeld = sim.pinned();
        sim.release();
        return {before, during, pinnedWhileHeld, pinnedAfter: sim.pinned()};
    """)  # fmt: skip
    b, d = got["before"], got["during"]
    assert d[ING]["x"] == b[ING]["x"] + 200  # it follows the pointer
    for neighbour in (FEED, P2, SR):
        assert d[neighbour]["x"] > b[neighbour]["x"] + 10, neighbour
    assert got["pinnedWhileHeld"] == [ING]
    assert got["pinnedAfter"] == []


def test_moving_a_bubble_moves_its_products_as_one_and_the_others_give_way(page):
    got = run(page, SETTLED + """
        const before = sim.positions();
        sim.moveDomain("procurement", -150, -120);
        const moved = sim.positions();
        sim.release();
        sim.settle();
        const after = sim.positions();
        const bs = G.bubbles(v, after);
        const xs = Object.values(after).map((p) => p.x), ys = Object.values(after).map((p) => p.y);
        let inTwo = 0;
        for (let x = Math.min(...xs) - 200; x <= Math.max(...xs) + 200; x += 7)
          for (let y = Math.min(...ys) - 200; y <= Math.max(...ys) + 200; y += 7)
            if (bs.filter((b) => PortalGraph.inside(b.members, b.others, x, y)).length > 1) inTwo++;
        return {before, moved, inTwo, pinned: sim.pinned()};
    """)  # fmt: skip
    b, m = got["before"], got["moved"]
    assert m[SR]["x"] == b[SR]["x"] - 150 and m[SR]["y"] == b[SR]["y"] - 120
    assert all(m[k] == b[k] for k in b if k != SR)  # only procurement's products move with the bubble
    assert got["inTwo"] == 0 and got["pinned"] == []


def test_a_node_that_stays_shown_keeps_its_place_and_a_new_one_starts_at_its_row_place(page):
    got = run(page, """
        const sim = G.layout();
        sim.show(shownFor('', {domain: 'procurement'}), true);
        sim.settle();
        const before = sim.positions();
        const email = shownFor('email');
        sim.show(email, false);
        return {before, after: sim.positions(), places: G.rowPlaces(email.nodes)};
    """)  # fmt: skip
    before, after, places = got["before"], got["after"], got["places"]
    assert set(before) == {SR, ING, P2, TR2} and set(after) == {CA, CUS, P2, FR, TR2, NC, FCS}
    for kept in (P2, TR2):
        assert after[kept] == before[kept], kept
    for new in (CA, CUS, FR, NC, FCS):
        assert after[new] == {"x": places[new]["x"], "y": places[new]["y"]}, new


def test_reset_layout_returns_every_shown_node_to_its_row_place(page):
    got = run(page, SETTLED + """
        sim.hold("ordering.customers@1.0.0", 900, 900);
        sim.release();
        sim.show(v, true);
        return {at: sim.positions(), places: G.rowPlaces(v.nodes), alpha: sim.alpha()};
    """)  # fmt: skip
    assert len(got["at"]) == 13
    for node, p in got["at"].items():
        assert p == {"x": got["places"][node]["x"], "y": got["places"][node]["y"]}, node
    assert got["alpha"] == 1  # the forces run again


# --- C12: hover -----------------------------------------------------------------------------------------------------


def test_the_neighbourhood_of_ingredients_is_4_nodes_and_3_edges(page):
    near = run(page, "return G.neighbourhood('catalog.ingredients@1.0.0', shownFor(''));")
    assert set(near["nodes"]) == {ING, FEED, P2, SR}
    assert edges_of(page, near["edges"]) == {(FEED, ING, "supplier_feed"), (ING, P2, "ingredients"),
                                             (ING, SR, "ingredients")}  # fmt: skip


# --- C13 to C16, C18: the graph follows the search ----------------------------------------------------------------


def test_email_shows_its_2_matches_and_5_context_nodes(page):
    v = run(page, "return shownFor('email');")
    assert set(v["matches"]) == {CA, CUS}
    assert set(v["context"]) == {FR, TR2, NC, P2, FCS}
    assert len(v["nodes"]) == 7


def test_domain_procurement_shows_supply_risk_and_3_context_nodes(page):
    v = run(page, "return shownFor('', {domain: 'procurement'});")
    assert v["matches"] == [SR] and set(v["context"]) == {ING, P2, TR2} and len(v["nodes"]) == 4


def test_domain_catalog_shows_the_external_feed_as_context(page):
    v = run(page, "return shownFor('', {domain: 'catalog'});")
    assert set(v["matches"]) == {ING, P1, P2}
    assert FEED in v["context"] and FEED in v["nodes"]


FILTERS = [{"domain": d} for d in DOMAINS] + [
    {"status": "active"}, {"status": "deprecated"}, {"pii": True}, {"incomplete": True},
]  # fmt: skip


def test_every_filter_leaves_the_graph_the_matches_the_cards_keep(page, index):
    neighbours = lineage(index)
    for f in FILTERS:
        got = run(page, f"const f = {json.dumps(f)}; return {{cards: matchesFor('', f), shown: shownFor('', f)}};")
        assert sorted(got["shown"]["matches"]) == sorted(got["cards"]), f
        context = {s for s, t, _ in neighbours if t in got["cards"]} | {
            t for s, t, _ in neighbours if s in got["cards"]
        }
        assert set(got["shown"]["context"]) == context - set(got["cards"]), f
    for q in ("email", "customer", "zzzz"):
        got = run(page, f"return {{cards: matchesFor({json.dumps(q)}), shown: shownFor({json.dumps(q)})}};")
        assert sorted(got["shown"]["matches"]) == sorted(got["cards"]), q


def test_email_shows_6_edges_and_hides_the_edge_between_two_context_nodes(page):
    v = run(page, "return shownFor('email');")
    shown = edges_of(page, v["edges"])
    assert shown == {(P2, CA, "products"), (CUS, CA, "customers"), (FR, CA, "franchises"), (TR2, CA, "transactions"),
                     (NC, CA, "next_cookie"), (CA, FCS, "campaign_audience")}  # fmt: skip
    assert (TR2, NC, "transactions") not in shown and (FR, FCS, "franchises") not in shown


def test_domain_procurement_shows_its_4_edges(page):
    v = run(page, "return shownFor('', {domain: 'procurement'});")
    assert sorted(i for _, _, i in edges_of(page, v["edges"])) == ["ingredients", "products", "recipe_lines",
                                                                    "transactions"]  # fmt: skip
    assert len(v["edges"]) == 4


def test_domain_procurement_shows_3_bubbles(page):
    v = run(page, "return shownFor('', {domain: 'procurement'});")
    assert v["domains"] == ["catalog", "ordering", "procurement"]


def test_context_nodes_are_marked_apart_from_matches(page):
    v = run(page, "return shownFor('email');")
    assert not set(v["matches"]) & set(v["context"])
    assert dict(rules(page))[".context"]["opacity"] < 1  # drawn faded


def test_no_match_shows_no_node(page):
    v = run(page, "return shownFor('zzzz');")
    assert v == {"matches": [], "context": [], "nodes": [], "edges": [], "domains": []}


# --- C19, C20, C23, C25, C29: what a selection lights -------------------------------------------------------------


def test_the_chain_of_products_v2_is_9_nodes_and_13_edges(page):
    # products v2 feeds transactions v2 (AD-016), so its downstream side reaches every reader of sales
    lit = run(page, f"return G.chain({json.dumps(P2)});")
    assert set(lit["nodes"]) == {P2, ING, FEED, CA, FCS, SR, TR2, PA, NC}
    assert edges_of(page, lit["edges"]) == {(FEED, ING, "supplier_feed"), (ING, P2, "ingredients"),
                                            (P2, CA, "products"), (CA, FCS, "campaign_audience"),
                                            (P2, SR, "products"), (P2, SR, "recipe_lines"),
                                            (P2, TR2, "product_names"), (TR2, PA, "transactions"),
                                            (TR2, NC, "transactions"), (TR2, CA, "transactions"),
                                            (TR2, SR, "transactions"), (PA, NC, "product_affinity"),
                                            (NC, CA, "next_cookie")}  # fmt: skip
    faded = edges_of(page, set(range(19)) - set(lit["edges"]))
    assert (ING, SR, "ingredients") in faded and (FR, FCS, "franchises") in faded  # the strong case


def test_the_chain_of_customers_is_3_nodes_and_2_edges(page):
    lit = run(page, f"return G.chain({json.dumps(CUS)});")
    assert set(lit["nodes"]) == {CUS, CA, FCS}
    assert edges_of(page, lit["edges"]) == {(CUS, CA, "customers"), (CA, FCS, "campaign_audience")}


def closure(edges, node):
    def grow(step):
        seen, frontier = {node}, [node]
        while frontier:
            n = frontier.pop()
            for nxt in step(n):
                if nxt not in seen:
                    seen.add(nxt)
                    frontier.append(nxt)
        return seen

    up = grow(lambda n: [s for s, t, _ in edges if t == n])
    down = grow(lambda n: [t for s, t, _ in edges if s == n])
    return up | down, {e for e in edges if e[1] in up or e[0] in down}


def test_every_chain_equals_the_closure_of_the_lineage_table(page, index):
    edges = lineage(index)
    for node in run(page, "return G.nodes.map((n) => n.id);"):
        lit = run(page, f"return G.chain({json.dumps(node)});")
        nodes, on_path = closure(edges, node)
        assert set(lit["nodes"]) == nodes, node
        assert edges_of(page, lit["edges"]) == on_path, node


def test_a_selection_under_a_filter_lights_the_shown_part_of_the_whole_chain(page):
    lit = run(page, f"return G.chain({json.dumps(P2)}, shownFor('', {{domain: 'procurement'}}));")
    assert set(lit["nodes"]) == {P2, ING, SR, TR2}  # `ingredients` is lit though its edge into products v2 is hidden
    # products v2 -> transactions v2 is on the chain but hidden: it joins two context nodes
    assert edges_of(page, lit["edges"]) == {(P2, SR, "products"), (P2, SR, "recipe_lines"), (TR2, SR, "transactions")}


def test_the_external_feed_panel_and_its_chain_of_9_nodes_and_14_edges(page, html):
    lit = run(page, f"return G.chain({json.dumps(FEED)});")
    assert set(lit["nodes"]) == {FEED, ING, P2, SR, CA, FCS, TR2, PA, NC} and len(lit["edges"]) == 14
    panel = html(run(page, f"return G.panel({json.dumps(FEED)}, shownFor(''));"))
    assert panel.find("h3").text() == "catalog.supplier-feed"
    assert [b.text() for b in panel.find_all("span", "badge")] == ["v1.0.0", "external feed"]
    [read_by] = panel.find_all("ul", "entries")
    assert [b.attrs["data-select"] for b in read_by.find_all("button")] == [ING]
    assert read_by.find("button").text() == "catalog.ingredients v1.0.0"


def test_a_selection_the_filters_hide_is_cleared(page):
    got = run(page, """
        const v = shownFor('', {domain: 'procurement'});
        return [G.keepSelection('ordering.customers@1.0.0', v), G.keepSelection('catalog.products@2.1.0', v),
                G.keepSelection('d:marketing', v), G.keepSelection('d:catalog', v), G.keepSelection(null, v)];
    """)  # fmt: skip
    assert got == [None, P2, None, "d:catalog", None]


def test_selecting_procurement_lights_its_product_4_edges_and_their_other_ends(page):
    lit = run(page, "return G.domainChain('procurement');")
    assert set(lit["nodes"]) == {SR, ING, P2, TR2}
    assert edges_of(page, lit["edges"]) == {(ING, SR, "ingredients"), (P2, SR, "products"), (P2, SR, "recipe_lines"),
                                            (TR2, SR, "transactions")}  # fmt: skip


# --- C21, C22, C27, C30: the panels -------------------------------------------------------------------------------


def freshness(status: dict) -> str:
    if status["freshness"] == "fresh":
        return "fresh at build"
    if status["freshness"] == "stale":
        return "stale at build" + status["freshness_detail"][len("stale") :]
    return status["freshness_detail"]


def test_the_product_panel_gives_each_products_facts_and_open_card(page, html):
    for card in page.data["cards"]:
        panel = html(run(page, f"return G.panel({json.dumps(card['key'])}, shownFor(''));"))
        assert panel.find("h3").text() == card["name"]
        ident = panel.find("p", "id")
        assert ident.find("code").text() == card["id"]
        assert [b.text() for b in ident.find_all("span", "badge")] == [f"v{card['version']}", card["status"]]
        facts = dict(zip([d.text() for d in panel.find_all("dt")], panel.find_all("dd"), strict=True))
        assert facts["Domain"].text() == card["domain"]
        assert facts["Owners"].text() == (", ".join(card["owners"]) or "none")
        ports = [(li.find("code").text(), li.text()) for li in facts["Freshness"].find_all("li")]
        assert ports == [(p["port"], f"{p['port']} {freshness(p['status'])}") for p in card["ports"]], card["key"]
        assert panel.find("p", "purpose").text() == card["purpose"]
        lists = sections(panel)
        reads = [f"{r['upstream_id']} v{r['upstream_version']}" for r in card["reads"]]
        read_by = [f"{r['consumer_id']} v{r['consumer_version']}" for r in card["read_by"]]
        for title, expected in (("Reads", reads), ("Read by", read_by)):
            got = [
                li.find(None, "entry" if "(external" not in li.text() else "feed").text()
                for li in lists[title].find_all("li")
            ]
            assert [x.removesuffix(" (external feed)") for x in got] == expected, (card["key"], title)
            if not expected:
                assert lists[title].text() in {"nothing", "nobody"}
        [open_card] = [a for a in panel.find_all("a", "open")]
        assert open_card.text() == "Open card" and open_card.attrs["href"] == f"#{card['key']}"


def sections(panel) -> dict:
    """Each ``<h4>`` of a panel and the element after it: its ``ul.entries``, or ``p.none`` when the list is empty."""
    top = [c for c in panel.children if not isinstance(c, str)]
    return {h.text(): top[i + 1] for i, h in enumerate(top) if h.tag == "h4"}


def entries(panel, title):
    return sections(panel)[title].find_all("li")


def test_panel_entries_select_shown_products_link_hidden_ones_and_leave_the_feed_as_text(page, html):
    procurement = "shownFor('', {domain: 'procurement'})"
    panel = html(run(page, f"return G.panel({json.dumps(P2)}, {procurement});"))
    read_by = {li.find(None, "entry").text(): li.find(None, "entry") for li in entries(panel, "Read by")}
    assert read_by["procurement.supply_risk v1.0.0"].tag == "button"
    assert read_by["procurement.supply_risk v1.0.0"].attrs["data-select"] == SR
    assert read_by["marketing.campaign_audience v1.0.0"].tag == "a"
    assert read_by["marketing.campaign_audience v1.0.0"].attrs["href"] == f"#{CA}"
    panel = html(run(page, f"return G.panel({json.dumps(ING)}, {procurement});"))
    [feed] = entries(panel, "Reads")
    assert feed.find_all("a") == [] and feed.find_all("button") == []
    assert feed.find("span", "feed").text() == "catalog.supplier-feed v1.0.0 (external feed)"


def domain_panel(page, html, domain, data=None):
    return html(run(page, f"return G.panel('d:{domain}', shownFor(''));", data=data))


def test_a_domain_without_a_description_says_no_readme(page, html):
    data = copy.deepcopy(page.data)
    data["domains"]["catalog"] = {"readme": None, "description": None}
    panel = domain_panel(page, html, "catalog", data)
    assert "No README for this domain." in [p.text() for p in panel.find_all("p", "none")]
    assert panel.find_all("p", "readme") == []


def test_the_catalog_domain_panel(page, html, built_mesh):
    panel = domain_panel(page, html, "catalog")
    assert panel.find("h3").text() == "catalog"
    assert panel.find("p", "purpose").text() == page.data["domains"]["catalog"]["description"]
    link = panel.find("p", "readme").find("a")
    assert link.text() == "catalog/README.md"
    assert (built_mesh / link.attrs["href"]).resolve() == ROOT / "catalog" / "README.md"
    facts = {dt.text(): dd.text() for dt, dd in zip(panel.find_all("dt"), panel.find_all("dd"), strict=True)}
    assert facts["Owners"] == "catalog-team"
    ports = [p for c in page.data["cards"] if c["domain"] == "catalog" for p in c["ports"]]
    fresh = sum(p["status"]["freshness"] == "fresh" for p in ports)
    assert facts["Fresh"] == f"{fresh} of {len(ports)} ports fresh at build" and len(ports) == 6
    products = [li.find("button") for li in entries(panel, "Products")]
    assert [(b.text(), b.attrs["data-select"]) for b in products] == [
        ("ingredients v1.0.0", ING), ("products v1.0.0", P1), ("products v2.1.0", P2),
    ]  # fmt: skip
    assert [li.text() for li in entries(panel, "Reads from")] == ["catalog.supplier-feed (external feed)"]
    read_by = [li.find("button") for li in entries(panel, "Read by")]
    assert [(b.text(), b.attrs["data-select"]) for b in read_by] == [
        ("marketing", "d:marketing"), ("ordering", "d:ordering"), ("procurement", "d:procurement"),
        ("recommendations", "d:recommendations"),
    ]  # fmt: skip


def test_the_marketing_domain_panel_is_read_by_nobody(page, html):
    panel = domain_panel(page, html, "marketing")
    assert [li.find("button").attrs["data-select"] for li in entries(panel, "Reads from")] == [
        "d:catalog", "d:ordering", "d:recommendations",
    ]  # fmt: skip
    assert sections(panel)["Read by"].text() == "nobody"


# --- C37: escaping --------------------------------------------------------------------------------------------------


def test_the_panels_and_legend_escape_every_value_they_draw(page, html):
    data = copy.deepcopy(page.data)
    card = next(c for c in data["cards"] if c["key"] == CUS)
    card.update(name=EVIL, purpose=EVIL, owners=[EVIL])
    data["domains"]["ordering"]["description"] = EVIL
    product = html(run(page, f"return G.panel({json.dumps(CUS)}, shownFor(''));", data=data))
    assert product.find_all("img") == []
    assert product.find("h3").raw() == EVIL  # drawn as text: the parser reads the escaped value back
    assert product.find("h3").text() != "" and product.find("p", "purpose").find_all("img") == []
    domain = html(run(page, "return G.panel('d:ordering', shownFor(''));", data=data))
    assert domain.find_all("img") == [] and domain.find("p", "purpose").raw() == EVIL
    # a domain named with markup: its bubble, legend entry and panel stay text
    evil_domain = copy.deepcopy(page.data)
    evil_domain["graph"]["domains"] = [EVIL]
    for n in evil_domain["graph"]["nodes"]:
        if n["domain"] == "ordering":
            n["domain"] = EVIL
    for c in evil_domain["cards"]:
        if c["domain"] == "ordering":
            c["domain"] = EVIL
    legend = html(page.run("return PortalGraph.create(DATA).legend();", data=evil_domain))
    assert legend.find_all("img") == [] and legend.find(None, "slot-1").raw().startswith(EVIL)
    panel = html(page.run(f"const G = PortalGraph.create(DATA); return G.panel({json.dumps('d:' + EVIL)}, G.all());",
                           data=evil_domain))  # fmt: skip
    assert panel.find_all("img") == [] and panel.find("h3").raw() == EVIL


# --- found by the Verifier ---------------------------------------------------------------------------------------


def test_a_node_shown_again_after_a_filter_hid_it_starts_at_its_row_place(page):
    got = run(page, """
        const sim = G.layout();
        const full = shownFor('');
        sim.show(full, true);
        sim.settle();
        const settled = sim.positions();
        sim.show(shownFor('', {domain: 'procurement'}), false);
        sim.settle();
        sim.show(shownFor(''), false);
        return {settled, again: sim.positions(), places: G.rowPlaces(full.nodes)};
    """)  # fmt: skip
    place = got["places"][CUS]
    # row 1 is the feed, a 220 gap, then ordering's 4 dots 150 apart: 670 wide, centred, so customers at -115
    assert (place["x"], place["y"]) == (-115, 0)
    assert got["again"][CUS] == {"x": -115, "y": 0} and got["settled"][CUS] != got["again"][CUS]
    # what stayed shown through the filter (supply_risk and its 3 context nodes) kept its place
    hidden_then = {n for n in got["settled"] if n not in {SR, ING, P2, TR2}}
    for node in hidden_then:
        assert got["again"][node] == {"x": got["places"][node]["x"], "y": got["places"][node]["y"]}, node


def test_moving_the_catalog_bubble_moves_its_3_products_by_one_offset(page):
    got = run(page, SETTLED + """
        const before = sim.positions();
        sim.moveDomain("catalog", 90, -60);
        const moved = sim.positions();
        sim.release();
        sim.settle();
        const after = sim.positions();
        const bs = G.bubbles(v, after);
        const xs = Object.values(after).map((p) => p.x), ys = Object.values(after).map((p) => p.y);
        let inTwo = 0;
        for (let x = Math.min(...xs) - 200; x <= Math.max(...xs) + 200; x += 7)
          for (let y = Math.min(...ys) - 200; y <= Math.max(...ys) + 200; y += 7)
            if (bs.filter((b) => PortalGraph.inside(b.members, b.others, x, y)).length > 1) inTwo++;
        return {before, moved, inTwo};
    """)  # fmt: skip
    b, m = got["before"], got["moved"]
    for node in (ING, P1, P2):
        assert m[node]["x"] == pytest.approx(b[node]["x"] + 90) and m[node]["y"] == pytest.approx(b[node]["y"] - 60), (
            node
        )
    assert all(m[k] == b[k] for k in b if k not in {ING, P1, P2})
    assert got["inTwo"] == 0
