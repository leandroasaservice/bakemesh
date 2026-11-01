"""Which contracts the index holds (criterion 15)."""

from meshportal import index

CSV_SERVER = {"server": "feed", "type": "local", "format": "csv", "path": "external/feed.csv"}


def test_acl_contracts_are_left_out_of_the_index(mesh):
    acl = mesh.contract("catalog.feed", "catalog", "x", [mesh.obj("feed_rows", mesh.prop("sku"))], servers=[CSV_SERVER])
    mesh.add("catalog", "items", "feed.acl.odcs.yaml", acl)
    inputs = [{"name": "feed", "contract": "catalog/items/contracts/feed.acl.odcs.yaml", "object": "feed_rows"}]
    mesh.add("catalog", "items", "items.v1.odcs.yaml", mesh.contract(
        "catalog.items", "catalog", "items", [mesh.obj("items", mesh.prop("sku"))],
        customProperties=[{"property": "inputs", "value": inputs}],
    ))  # fmt: skip
    con = index.build(mesh.root)
    assert con.execute("SELECT contract_id FROM products").fetchall() == [("catalog.items",)]
    assert con.execute("SELECT count(*) FROM search WHERE contract_id = 'catalog feed'").fetchone() == (0,)
    for table in ("ports", "columns", "status"):
        assert con.execute(f"SELECT count(*) FROM {table} WHERE contract_id = 'catalog.feed'").fetchone() == (0,)
    # the ACL is still the upstream of the consumer's lineage edge
    assert con.execute("SELECT upstream_id, access FROM lineage").fetchall() == [("catalog.feed", "acl")]
