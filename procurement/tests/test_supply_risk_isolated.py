"""procurement/supply_risk on a mini-mesh in a temporary root; needs no built warehouse.

Each test copies the product and its three upstream contracts into tmp_path and writes the upstream
tables by hand, with the edge cases the sample data never produces: a cookie with no sales, one with no
recipe lines, an ingredient no supplier offers, and a sale under a name the menu no longer uses, which counts for
its cookie because sales carry Catalog's product_id (AD-016). The
failure tests then break an upstream table or contract and check that the run stops with the right
guarantee and leaves the published tables as they were.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

MESH = Path(__file__).resolve().parents[2]
PRODUCT = Path("procurement/supply_risk")
UPSTREAM_CONTRACTS = [
    Path("catalog/ingredients/contracts/ingredients.v1.odcs.yaml"),
    Path("catalog/products/contracts/products.v2.odcs.yaml"),
    Path("ordering/transactions/contracts/transactions.v2.odcs.yaml"),
]

SUPPLIERS = [
    # supplier_id, ingredient_name, supplier_name, origin_continent, origin_city, is_approved
    (1, "flour", "Mill One", "Europe", "Lyon", True),
    (2, "flour", "Mill Two", "Asia", None, True),
    (3, "flour", "Mill Three", "Europe", None, False),
    (1, "eggs", "Mill One", "Europe", "Lyon", True),
    (4, "eggs", "Farm Four", "Europe", None, False),
    (1, "sugar", "Mill One", "Europe", "Lyon", True),
    (5, "sugar", "Cane Five", "Europe", None, True),
    (6, "matcha", "Tea Six", "Asia", "Uji", False),
]
PRODUCTS = [
    # product_id, product_name, unit_price_cents, is_available
    ("ck-001", "Alpha", 150, True),  # flour + eggs: single_source
    ("ck-002", "Beta", 200, False),  # matcha, no approved supplier: blocked
    ("ck-003", "Gamma", 300, True),  # flour + sugar: diversified, never sold
    (
        "ck-004",
        "Delta",
        99,
        True,
    ),  # no recipe lines: diversified, like Catalog's is_available
    ("ck-005", "Epsilon", 500, False),  # saffron, which no supplier offers: blocked
]
RECIPE = [
    ("ck-001", "flour"),
    ("ck-001", "eggs"),
    ("ck-002", "matcha"),
    ("ck-003", "flour"),
    ("ck-003", "sugar"),
    ("ck-005", "saffron"),
]
SALES = [
    # product_name, product_id, quantity, unit_price, total_price
    ("Alpha", "ck-001", 2, "1.50", "3.00"),
    ("Alpha", "ck-001", 1, "1.50", "1.50"),
    ("Beta", "ck-002", 3, "2.00", "6.00"),
    ("Delta", "ck-004", 1, "0.99", "0.99"),
    ("Old Alpha", "ck-001", 4, "1.00", "4.00"),  # Alpha's name before a rename: counts for ck-001
    ("Omega", "ck-099", 2, "1.00", "2.00"),  # a cookie Catalog names but not on the menu: ignored
]

EXPECTED_PRODUCT_RISK = [
    # product_id, product_name, is_available, ingredient_count, blocked_ingredients,
    # single_source_ingredients, risk_level, sales_count, units_sold, revenue_cents, revenue_at_risk_cents
    ("ck-001", "Alpha", True, 2, 0, 1, "single_source", 3, 7, 850, 850),
    ("ck-002", "Beta", False, 1, 1, 0, "blocked", 1, 3, 600, 600),
    ("ck-003", "Gamma", True, 2, 0, 0, "diversified", 0, 0, 0, 0),
    ("ck-004", "Delta", True, 0, 0, 0, "diversified", 1, 1, 99, 0),
    ("ck-005", "Epsilon", False, 1, 1, 0, "blocked", 0, 0, 0, 0),
]
EXPECTED_EXPOSURE = [
    # product_id, ingredient_name, approved_suppliers, unapproved_suppliers,
    # approved_origin_continents, supply_status
    ("ck-001", "eggs", 1, 1, 1, "single_source"),
    ("ck-001", "flour", 2, 1, 2, "diversified"),
    ("ck-002", "matcha", 0, 1, 0, "blocked"),
    ("ck-003", "flour", 2, 1, 2, "diversified"),
    ("ck-003", "sugar", 2, 0, 1, "diversified"),
    ("ck-005", "saffron", 0, 0, 0, "blocked"),
]


@pytest.fixture
def root(tmp_path: Path) -> Path:
    shutil.copytree(MESH / PRODUCT, tmp_path / PRODUCT, ignore=shutil.ignore_patterns("__pycache__"))
    for contract in UPSTREAM_CONTRACTS:
        (tmp_path / contract).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(MESH / contract, tmp_path / contract)
    (tmp_path / "warehouse").mkdir()

    with duckdb.connect(str(tmp_path / "warehouse" / "catalog.duckdb")) as con:
        con.execute("CREATE SCHEMA ingredients")
        con.execute("CREATE SCHEMA products_v2")
        con.execute(
            "CREATE TABLE ingredients.ingredient_sources (supplier_id INTEGER, ingredient_name VARCHAR, "
            "supplier_name VARCHAR, origin_continent VARCHAR, origin_city VARCHAR, is_approved BOOLEAN)"
        )
        con.executemany(
            "INSERT INTO ingredients.ingredient_sources VALUES (?, ?, ?, ?, ?, ?)",
            SUPPLIERS,
        )
        con.execute(
            "CREATE TABLE products_v2.products (product_id VARCHAR, product_name VARCHAR, "
            "unit_price_cents BIGINT, is_available BOOLEAN)"
        )
        con.executemany("INSERT INTO products_v2.products VALUES (?, ?, ?, ?)", PRODUCTS)
        con.execute("CREATE TABLE products_v2.recipe_lines (product_id VARCHAR, ingredient_name VARCHAR)")
        con.executemany("INSERT INTO products_v2.recipe_lines VALUES (?, ?)", RECIPE)

    with duckdb.connect(str(tmp_path / "warehouse" / "ordering.duckdb")) as con:
        con.execute("CREATE SCHEMA transactions_v2")
        con.execute(
            "CREATE TABLE transactions_v2.transactions (transaction_id INTEGER, customer_id INTEGER, "
            "franchise_id INTEGER, transacted_at TIMESTAMP, product_name VARCHAR, product_id VARCHAR, quantity INTEGER, "
            "unit_price DECIMAL(10,2), total_price DECIMAL(10,2), payment_method VARCHAR, card_last4 VARCHAR)"
        )
        con.executemany(
            "INSERT INTO transactions_v2.transactions VALUES "
            "(?, 1, 1, TIMESTAMP '2026-09-01 08:00', ?, ?, ?, CAST(? AS DECIMAL(10,2)), "
            "CAST(? AS DECIMAL(10,2)), 'visa', '1234')",
            [(i, *sale) for i, sale in enumerate(SALES, start=1)],
        )
    return tmp_path


def _run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(root / PRODUCT / "run.py")],
        cwd=root,
        capture_output=True,
        text=True,
    )


def _sql(root: Path, db: str, sql: str) -> list[tuple]:
    with duckdb.connect(str(root / "warehouse" / db), read_only=True) as con:
        return con.sql(sql).fetchall()


def _execute(root: Path, db: str, sql: str) -> None:
    with duckdb.connect(str(root / "warehouse" / db)) as con:
        con.execute(sql)


def _published(root: Path) -> tuple[list[tuple], list[tuple]]:
    product_risk = _sql(
        root,
        "procurement.duckdb",
        "SELECT product_id, product_name, is_available, ingredient_count, blocked_ingredients, "
        "single_source_ingredients, risk_level, sales_count, units_sold, revenue_cents, "
        "revenue_at_risk_cents FROM supply_risk.product_risk ORDER BY product_id",
    )
    exposure = _sql(
        root,
        "procurement.duckdb",
        "SELECT product_id, ingredient_name, approved_suppliers, unapproved_suppliers, "
        "approved_origin_continents, supply_status FROM supply_risk.ingredient_exposure "
        "ORDER BY product_id, ingredient_name",
    )
    return product_risk, exposure


def _published_first(root: Path) -> tuple[list[tuple], list[tuple]]:
    first = _run(root)
    assert first.returncode == 0, first.stderr
    return _published(root)


def test_edge_cases_are_published_as_specified(root):
    result = _run(root)

    assert result.returncode == 0, result.stderr
    assert "published 5, quarantined 0" in result.stdout
    assert "published 6, quarantined 0" in result.stdout
    assert _published(root) == (EXPECTED_PRODUCT_RISK, EXPECTED_EXPOSURE)


def test_missing_upstream_column_stops_the_run_and_keeps_the_snapshot(root):
    before = _published_first(root)
    _execute(
        root,
        "catalog.duckdb",
        "ALTER TABLE products_v2.products DROP COLUMN product_name",
    )

    result = _run(root)

    assert result.returncode == 1
    assert "broke input conformance" in result.stderr
    assert "catalog.products v2.1.0 object products: column product_name is missing" in result.stderr
    assert "Traceback" not in result.stderr
    assert _published(root) == before


def test_upstream_column_outside_its_type_family_stops_the_run(root):
    before = _published_first(root)
    _execute(
        root,
        "ordering.duckdb",
        "ALTER TABLE transactions_v2.transactions ALTER quantity TYPE VARCHAR",
    )

    result = _run(root)

    assert result.returncode == 1
    assert "broke input conformance" in result.stderr
    assert "column quantity" in result.stderr
    assert _published(root) == before


def test_one_quarantined_row_trips_the_breaker_and_keeps_the_snapshot(root):
    before = _published_first(root)
    # Upstream rows are trusted by meshkit, so an id outside Catalog's own pattern reaches this product,
    # where the product_id pattern quarantines it and the threshold of 0 fails the run.
    _execute(
        root,
        "catalog.duckdb",
        "INSERT INTO products_v2.products VALUES ('CK-9', 'Rogue', 100, true)",
    )

    result = _run(root)

    assert result.returncode == 1
    assert "broke quarantine threshold" in result.stderr
    assert _published(root) == before
    quarantined = _sql(
        root,
        "procurement.duckdb",
        "SELECT rule, payload FROM ops.supply_risk__product_risk__quarantine "
        "WHERE run_id = (SELECT max_by(run_id, finished_at) FROM ops.runs)",
    )
    assert len(quarantined) == 1
    assert quarantined[0][0] == "product_id pattern"
    assert "CK-9" in quarantined[0][1]


def test_disagreeing_with_catalog_availability_fails_the_quality_check(root):
    before = _published_first(root)
    # Catalog now says Beta can be baked although matcha still has no approved supplier.
    _execute(
        root,
        "catalog.duckdb",
        "UPDATE products_v2.products SET is_available = true WHERE product_id = 'ck-002'",
    )

    result = _run(root)

    assert result.returncode == 1
    assert "broke datacontract test" in result.stderr
    assert "a cookie is blocked exactly when Catalog marks it unavailable" in result.stderr
    assert _published(root) == before


def test_retired_upstream_contract_stops_the_run(root):
    before = _published_first(root)
    contract = root / "ordering/transactions/contracts/transactions.v2.odcs.yaml"
    contract.write_text(contract.read_text().replace("status: active", "status: retired", 1))

    result = _run(root)

    assert result.returncode == 1
    assert "broke input status" in result.stderr
    assert _published(root) == before


def test_missing_upstream_table_stops_the_run(root):
    _execute(root, "ordering.duckdb", "DROP TABLE transactions_v2.transactions")

    result = _run(root)

    assert result.returncode == 1
    assert "broke input conformance" in result.stderr
    assert not (root / "warehouse" / "procurement.duckdb").exists() or not _sql(
        root,
        "procurement.duckdb",
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'supply_risk'",
    )
