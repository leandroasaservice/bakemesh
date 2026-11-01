"""``build`` (criteria 24, 30 to 32, 35): the files it writes, replacing them, and what it never touches."""

import hashlib
import json
import sqlite3
from datetime import datetime

import pytest

DOOR_1 = {
    "products": {"contract_id", "version", "tags"},
    "ports": {"contract_id", "version", "port"},
    "columns": {"contract_id", "version", "port", "column"},
    "lineage": {"consumer_id", "consumer_version", "input_name", "upstream_id", "upstream_version", "upstream_port",
                "access"},
    "status": {"contract_id", "version", "port"},
    "runs": {"contract_id", "version", "port"},
}  # fmt: skip
KEYS = {
    "products": ["contract_id", "version"],
    "ports": ["contract_id", "version", "port"],
    "columns": ["contract_id", "version", "port", "column"],
}


@pytest.fixture
def two(mesh):
    """Two products in two domains, one reading the other, both run once."""
    mesh.add("catalog", "products", "products.v1.odcs.yaml", mesh.contract(
        "catalog.products", "catalog", "products",
        [mesh.obj("products", mesh.prop("product_id"), mesh.prop("email", classification="restricted", tags=["pii"])),
         mesh.obj("recipe_lines", mesh.prop("product_id"))], tags=["menu"],
    ))  # fmt: skip
    inputs = [{"name": "menu", "contract": "catalog/products/contracts/products.v1.odcs.yaml", "object": "products"}]
    mesh.add("sales", "orders", "orders.v1.odcs.yaml", mesh.contract(
        "sales.orders", "sales", "orders", [mesh.obj("orders", mesh.prop("order_id"))],
        customProperties=[{"property": "inputs", "value": inputs}],
    ))  # fmt: skip
    now = datetime(2026, 11, 1, 9, 0)
    mesh.runs("catalog", ("catalog.products", "1.0.0", "products.products", "published", now, 5, 0))
    mesh.runs("sales", ("sales.orders", "1.0.0", "orders.orders", "published", now, 3, 1))
    return mesh


def tables(db):
    con = sqlite3.connect(db)
    try:
        return {
            name: {row[1] for row in con.execute(f"PRAGMA table_info({name})")}
            for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table')")
        }, con.execute("SELECT sql FROM sqlite_master WHERE name = 'search'").fetchone()[0]
    finally:
        con.close()


def test_build_writes_the_door_1_tables_and_the_page(two, cli):
    out = two.root / "out"
    proc = cli("build", "--root", str(two.root), "--out", str(out))
    assert proc.returncode == 0, proc.stderr
    assert sorted(p.name for p in out.iterdir()) == ["index.html", "index.sqlite"]
    found, search_sql = tables(out / "index.sqlite")
    for table, columns in DOOR_1.items():
        assert columns <= found[table], table
    assert found["lineage"] == DOOR_1["lineage"]
    assert "fts5" in search_sql and "tokenize='porter unicode61'" in search_sql
    con = sqlite3.connect(out / "index.sqlite")
    for table, key in KEYS.items():
        pk = [r[1] for r in sorted(con.execute(f"PRAGMA table_info({table})"), key=lambda r: r[5]) if r[5]]
        assert pk == key, table
    assert json.loads(
        con.execute("SELECT tags FROM products WHERE contract_id = 'catalog.products'").fetchone()[0]
    ) == ["menu"]
    assert sorted(con.execute("SELECT port FROM ports WHERE contract_id = 'catalog.products'")) == [
        ("products.products",), ("products.recipe_lines",),
    ]  # fmt: skip
    assert con.execute("SELECT count(*), count(DISTINCT contract_id || version || port) FROM status").fetchone() == (
        3,
        3,
    )
    assert con.execute("SELECT count(*) FROM runs").fetchone() == (2,)
    assert con.execute(
        "SELECT consumer_id, consumer_version, input_name, upstream_id, upstream_version, upstream_port, access "
        "FROM lineage"
    ).fetchall() == [("sales.orders", "1.0.0", "menu", "catalog.products", "1.0.0", "products.products", "hashed")]
    assert proc.stdout.startswith("discovery: 2 contracts, 3 ports, 4 columns, 1 lineage edges -> ")
    assert "<!doctype html>" in (out / "index.html").read_text().lower()


def test_out_defaults_to_the_discovery_folder_of_the_root(two, cli):
    proc = cli("build", "--root", str(two.root), cwd=two.root)
    assert proc.returncode == 0, proc.stderr
    assert (two.root / "discovery" / "index.sqlite").is_file() and (two.root / "discovery" / "index.html").is_file()
    assert proc.stdout.endswith("-> discovery/\n")


def counts(db):
    con = sqlite3.connect(db)
    try:
        return {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in (*DOOR_1, "search")}
    finally:
        con.close()


def test_a_second_build_replaces_the_index_with_no_duplicates(two, cli):
    out = two.root / "out"
    assert cli("build", "--root", str(two.root), "--out", str(out)).returncode == 0
    first = counts(out / "index.sqlite")
    assert cli("build", "--root", str(two.root), "--out", str(out)).returncode == 0
    assert counts(out / "index.sqlite") == first
    (two.root / "sales" / "orders" / "contracts" / "orders.v1.odcs.yaml").unlink()
    assert cli("build", "--root", str(two.root), "--out", str(out)).returncode == 0
    con = sqlite3.connect(out / "index.sqlite")
    for table in ("products", "ports", "columns", "status", "runs"):
        assert con.execute(f"SELECT count(*) FROM {table} WHERE contract_id = 'sales.orders'").fetchone() == (0,)
    assert con.execute("SELECT count(*) FROM lineage").fetchone() == (0,)
    assert con.execute("SELECT count(*) FROM search").fetchone() == (1,)
    assert "sales.orders" not in (out / "index.html").read_text()


@pytest.mark.parametrize(
    "text",
    ["id: [unclosed\n", "apiVersion: v3.1.0\nkind: DataContract\nid: x\nversion: 1.0.0\nstatus: 7\nschema: nope\n"],
    ids=["invalid-yaml", "invalid-odcs"],
)
def test_a_contract_that_cannot_be_loaded_keeps_the_previous_pair(two, cli, text):
    out = two.root / "out"
    assert cli("build", "--root", str(two.root), "--out", str(out)).returncode == 0
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    bad = two.root / "sales" / "orders" / "contracts" / "broken.odcs.yaml"
    bad.write_text(text)
    proc = cli("build", "--root", str(two.root), "--out", str(out))
    assert proc.returncode == 1
    assert proc.stdout == ""
    (line,) = proc.stderr.splitlines()
    assert line.startswith("meshkit: cannot load sales/orders/contracts/broken.odcs.yaml: ") and len(line) > 60
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before  # same files, same bytes, no temporary file


def digests(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())}


def test_find_show_and_build_leave_the_domain_files_byte_identical(two, cli):
    warehouse = two.root / "warehouse"
    before = digests(warehouse)
    assert set(before) == {"catalog.duckdb", "sales.duckdb"}
    for args in (["search", "menu"], ["show", "catalog.products"], ["build", "--out", str(two.root / "out")]):
        proc = cli(*args, "--root", str(two.root))
        assert proc.returncode == 0, (args, proc.stderr)
        assert digests(warehouse) == before, args


def test_an_input_reading_a_missing_contract_names_the_consumer_and_keeps_the_pair(two, cli):
    out = two.root / "out"
    assert cli("build", "--root", str(two.root), "--out", str(out)).returncode == 0
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    orders = two.root / "sales" / "orders" / "contracts" / "orders.v1.odcs.yaml"
    orders.write_text(
        orders.read_text().replace("catalog/products/contracts/products.v1.odcs.yaml", "catalog/nope.odcs.yaml")
    )
    message = (
        "meshkit: cannot load sales/orders/contracts/orders.v1.odcs.yaml: "
        "input 'menu' reads catalog/nope.odcs.yaml, which does not exist\n"
    )
    for args in (["build", "--out", str(out)], ["search", "menu"], ["show", "catalog.products"]):
        proc = cli(*args, "--root", str(two.root))
        assert (proc.returncode, proc.stdout, proc.stderr) == (1, "", message), args
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before


# --- lineage-graph C27, C28: the domains table --------------------------------------------------------------------


def domains(db) -> list[tuple]:
    con = sqlite3.connect(db)
    try:
        return con.execute("SELECT * FROM domains ORDER BY domain").fetchall()
    finally:
        con.close()


@pytest.mark.parametrize(
    ("readme", "row"),
    [(None, ("catalog", None, None)), ("# Catalog\n\n## Products\n\n- menu\n", ("catalog", "catalog/README.md", None))],
    ids=["no-readme", "title-only"],
)
def test_a_domain_without_a_readme_or_a_paragraph_builds_with_nulls(two, cli, readme, row):
    if readme is not None:
        (two.root / "catalog" / "README.md").write_text(readme)
    out = two.root / "out"
    proc = cli("build", "--root", str(two.root), "--out", str(out))
    assert proc.returncode == 0, proc.stderr
    assert domains(out / "index.sqlite") == [row, ("sales", None, None)]


def test_a_second_build_replaces_the_domains_rows(two, cli, tmp_path):
    # on the mesh: 5 rows after two builds
    mesh_out = tmp_path / "mesh-out"
    for _ in range(2):
        assert cli("build", "--out", str(mesh_out)).returncode == 0
    assert [d for d, _, _ in domains(mesh_out / "index.sqlite")] == [
        "catalog", "marketing", "ordering", "procurement", "recommendations",
    ]  # fmt: skip
    # a README edited between builds, then a domain whose output contracts are deleted
    out = two.root / "out"
    (two.root / "sales" / "README.md").write_text("# Sales\n\nSales takes orders.\n")
    assert cli("build", "--root", str(two.root), "--out", str(out)).returncode == 0
    assert domains(out / "index.sqlite")[1] == ("sales", "sales/README.md", "Sales takes orders.")
    (two.root / "sales" / "README.md").write_text("# Sales\n\nSales takes and ships orders.\n")
    assert cli("build", "--root", str(two.root), "--out", str(out)).returncode == 0
    assert domains(out / "index.sqlite") == [
        ("catalog", None, None), ("sales", "sales/README.md", "Sales takes and ships orders."),
    ]  # fmt: skip
    (two.root / "sales" / "orders" / "contracts" / "orders.v1.odcs.yaml").unlink()
    assert cli("build", "--root", str(two.root), "--out", str(out)).returncode == 0
    assert domains(out / "index.sqlite") == [("catalog", None, None)]
