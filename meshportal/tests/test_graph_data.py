"""The lineage graph's data on a small mesh (lineage-graph C1): what the real mesh does not hold."""

from meshportal import cards, index, page

CSV_SERVER = {"server": "feed", "type": "local", "format": "csv", "path": "external/feed.csv"}


def test_two_readers_of_one_acl_upstream_share_one_external_feed_node(mesh):
    acl = mesh.contract("catalog.feed", "catalog", "x", [mesh.obj("feed_rows", mesh.prop("sku"))], servers=[CSV_SERVER])
    mesh.add("catalog", "items", "feed.acl.odcs.yaml", acl)
    inputs = [{"name": "feed", "contract": "catalog/items/contracts/feed.acl.odcs.yaml", "object": "feed_rows"}]
    for product in ("items", "prices"):
        mesh.add("catalog", product, f"{product}.v1.odcs.yaml", mesh.contract(
            f"catalog.{product}", "catalog", product, [mesh.obj(product, mesh.prop("sku"))],
            customProperties=[{"property": "inputs", "value": inputs}],
        ))  # fmt: skip
    con = index.build(mesh.root)
    graph = page.graph([cards.card(con, cid, version) for cid, version in cards.keys(con)])
    external = [n for n in graph["nodes"] if n["external"]]
    assert [(n["id"], n["label"], n["domain"], n["card"]) for n in external] == [
        ("catalog.feed@1.0.0", "catalog.feed v1.0.0", None, None),
    ]  # fmt: skip
    assert sorted((e["source"], e["target"], e["input"]) for e in graph["edges"]) == [
        ("catalog.feed@1.0.0", "catalog.items@1.0.0", "feed"),
        ("catalog.feed@1.0.0", "catalog.prices@1.0.0", "feed"),
    ]  # fmt: skip
    assert graph["domains"] == ["catalog"] and len(graph["nodes"]) == 3
