"""The card's contract facts (criteria 17, 19, 28, 29), on a small mesh."""

from meshportal import cards, index


def products(mesh, version="1.0.0", file="products.v1.odcs.yaml", **extra):
    doc = mesh.contract(
        "catalog.products", "catalog", f"products_v{version.split('.')[0]}",
        [mesh.obj("products", mesh.prop("product_id", "integer", primaryKey=True),
                  mesh.prop("email", classification="restricted", tags=["pii"]), description="One row per cookie.")],
        version=version, name="Cookie menu", **extra,
    )  # fmt: skip
    return mesh.add("catalog", "products", file, doc)


def show(mesh, cid="catalog.products"):
    con = index.build(mesh.root)
    return [cards.card(con, cid, v) for v in cards.versions(con, cid)]


def test_a_card_gives_every_contract_fact(mesh):
    products(mesh, description={"purpose": "The menu.", "usage": "Join on product_id.", "limitations": "No stock."},
             tags=["menu", "source-aligned"])  # fmt: skip
    (c,) = show(mesh)
    assert (c["id"], c["version"], c["name"], c["status"], c["domain"]) == (
        "catalog.products", "1.0.0", "Cookie menu", "active", "catalog",
    )  # fmt: skip
    assert c["owners"] == ["catalog-team"]
    assert (c["purpose"], c["usage"], c["limitations"], c["tags"]) == (
        "The menu.", "Join on product_id.", "No stock.", ["menu", "source-aligned"],
    )  # fmt: skip
    (port,) = c["ports"]
    assert (port["database"], port["port"], port["schema"], port["table"]) == (
        "warehouse/catalog.duckdb", "products_v1.products", "products_v1", "products",
    )  # fmt: skip
    assert [(col["name"], col["logical_type"], col["classification"], col["pii"]) for col in port["columns"]] == [
        ("product_id", "integer", "public", False),
        ("email", "string", "restricted", True),
    ]
    text = cards.render(c)
    for line in (
        "catalog.products v1.0.0 (active) Cookie menu",
        "  domain: catalog    owner: catalog-team",
        "  purpose: The menu.",
        "  usage: Join on product_id.",
        "  limitations: No stock.",
        "  tags: menu, source-aligned",
        "  Port products_v1.products: warehouse/catalog.duckdb products_v1.products",
        "      product_id  integer  public",
        "      email  string  restricted  pii",
    ):
        assert line in text.splitlines(), line


def test_the_owner_is_read_from_either_team_form(mesh):
    products(mesh, team=[{"username": "ana", "role": "owner"}, {"username": "bo", "role": "member"}])
    assert show(mesh)[0]["owners"] == ["ana"]
    other = type(mesh)(mesh.root.parent / "other")
    products(other, team={"name": "catalog", "members": [{"username": "cy", "role": "owner"}]})
    assert show(other)[0]["owners"] == ["cy"]


def test_cards_are_ordered_oldest_version_first_in_semver_order(mesh):
    for version in ("10.0.0", "2.0.0", "1.0.0"):
        products(mesh, version=version, file=f"products.v{version.split('.')[0]}.odcs.yaml")
    assert [c["version"] for c in show(mesh)] == ["1.0.0", "2.0.0", "10.0.0"]


def test_read_by_comes_from_the_contracts_not_the_readme(mesh):
    products(mesh)
    (mesh.root / "catalog" / "products" / "README.md").write_text("Read by: nobody.\n")
    assert show(mesh)[0]["read_by"] == []
    inputs = [{"name": "menu", "contract": "catalog/products/contracts/products.v1.odcs.yaml", "object": "products"}]
    mesh.add("sales", "orders", "orders.v1.odcs.yaml", mesh.contract(
        "sales.orders", "sales", "orders", [mesh.obj("orders", mesh.prop("order_id"))],
        customProperties=[{"property": "inputs", "value": inputs}],
    ))  # fmt: skip
    (c,) = show(mesh)
    assert [(r["consumer_id"], r["consumer_version"], r["input_name"]) for r in c["read_by"]] == [
        ("sales.orders", "1.0.0", "menu")
    ]
    assert "    sales.orders v1.0.0 as menu" in cards.render(c).splitlines()


def test_a_port_never_run_shows_no_runs_yet(mesh):
    products(mesh)
    (c,) = show(mesh)
    assert c["ports"][0]["runs"] == []
    lines = cards.render(c).splitlines()
    assert "    last run: no runs yet" in lines and "    runs: no runs yet" in lines


def test_the_documentation_line_marks_each_optional_field(mesh):
    products(mesh, description={"purpose": "P.", "usage": "U."}, tags=["menu"])
    (c,) = show(mesh)
    assert c["documentation"] == {"usage": True, "limitations": False, "tags": True}
    assert "  documentation: usage ✓  limitations ✗  tags ✓" in cards.render(c).splitlines()


def test_a_card_gives_the_readme_and_contract_paths(mesh):
    products(mesh)
    (mesh.root / "catalog" / "products" / "README.md").write_text("# Products\n")
    (c,) = show(mesh)
    assert (c["readme"], c["contract"]) == (
        "catalog/products/README.md",
        "catalog/products/contracts/products.v1.odcs.yaml",
    )
    lines = cards.render(c).splitlines()
    assert "  readme: catalog/products/README.md" in lines
    assert "  contract: catalog/products/contracts/products.v1.odcs.yaml" in lines
