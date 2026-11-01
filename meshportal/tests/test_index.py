"""Which contracts the index holds (criterion 15), and its domains table (lineage-graph door 2)."""

import pytest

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


# --- lineage-graph door 2: the domains table ----------------------------------------------------------------------

DOMAINS_SQL = "CREATE TABLE domains (domain TEXT NOT NULL PRIMARY KEY, readme TEXT, description TEXT)"


def test_the_domains_table_has_the_door_2_shape_and_a_row_per_domain_with_an_output_contract(mesh):
    mesh.add("catalog", "items", "items.v1.odcs.yaml", mesh.contract("catalog.items", "catalog", "items",
                                                                     [mesh.obj("items", mesh.prop("sku"))]))  # fmt: skip
    (mesh.root / "catalog" / "README.md").write_text("# Catalog\n\nCatalog sells cookies.\n\n## Products\n")
    mesh.add("sales", "orders", "orders.v1.odcs.yaml", mesh.contract("sales.orders", "sales", "orders",
                                                                     [mesh.obj("orders", mesh.prop("id"))]))  # fmt: skip
    # a folder with a README and only an ACL contract, and one with a README and no contract: no domain row
    acl = mesh.contract("feeds.raw", "feeds", "x", [mesh.obj("rows", mesh.prop("sku"))], servers=[CSV_SERVER])
    mesh.add("feeds", "raw", "raw.acl.odcs.yaml", acl)
    (mesh.root / "feeds" / "README.md").write_text("# Feeds\n\nRaw feeds.\n")
    (mesh.root / "docs").mkdir()
    (mesh.root / "docs" / "README.md").write_text("# Docs\n\nNot a domain.\n")
    con = index.build(mesh.root)
    (sql,) = con.execute("SELECT sql FROM sqlite_master WHERE name = 'domains'").fetchone()
    assert " ".join(sql.split()) == DOMAINS_SQL
    info = [(r[1], r[2], r[3], r[5]) for r in con.execute("PRAGMA table_info(domains)")]
    assert info == [("domain", "TEXT", 1, 1), ("readme", "TEXT", 0, 0), ("description", "TEXT", 0, 0)]
    assert con.execute("SELECT * FROM domains ORDER BY domain").fetchall() == [
        ("catalog", "catalog/README.md", "Catalog sells cookies."),
        ("sales", None, None),
    ]  # fmt: skip
    products = {d for (d,) in con.execute("SELECT DISTINCT domain FROM products")}
    assert products == {d for (d,) in con.execute("SELECT domain FROM domains")}


def test_a_wrapped_readme_paragraph_is_one_line_with_markdown_as_written(mesh):
    mesh.add("catalog", "items", "items.v1.odcs.yaml", mesh.contract("catalog.items", "catalog", "items",
                                                                     [mesh.obj("items", mesh.prop("sku"))]))  # fmt: skip
    readme = (
        "# Catalog\n\nCatalog owns `items` and the\n**menu**, a list wrapped in the\n   middle of a sentence "
        "(see [the guide](docs/guide.md)).\n\nThis page covers the domain.\n"
    )
    (mesh.root / "catalog" / "README.md").write_text(readme)
    (description,) = index.build(mesh.root).execute("SELECT description FROM domains").fetchone()
    assert description == (
        "Catalog owns `items` and the **menu**, a list wrapped in the middle of a sentence (see [the guide](docs/guide.md))."
    )
    assert "\n" not in description


@pytest.mark.parametrize(
    "readme",
    [
        b"# Catalog\n\n## Overview\n\nCatalog sells cookies.\n",
        b"# Catalog\n\n- the menu\n- the feed\n  wrapped list item\n\nCatalog sells cookies.\n",
        b"# Catalog\n\n```sh\ntask up\n```\n\nCatalog sells cookies.\n",
        b"Catalog\n=======\n\nCatalog sells cookies.\n",
        b"\xef\xbb\xbf# Catalog\n\nCatalog sells cookies.\n",
    ],
    ids=["subheading", "list", "fence", "setext", "bom"],
)
def test_the_first_paragraph_skips_what_comes_before_it(mesh, readme):
    mesh.add("catalog", "items", "items.v1.odcs.yaml", mesh.contract("catalog.items", "catalog", "items",
                                                                     [mesh.obj("items", mesh.prop("sku"))]))  # fmt: skip
    (mesh.root / "catalog" / "README.md").write_bytes(readme)
    con = index.build(mesh.root)
    assert con.execute("SELECT description FROM domains").fetchone() == ("Catalog sells cookies.",)
