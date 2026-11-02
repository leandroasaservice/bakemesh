"""procurement/supply_risk against the built mesh (run `task up` first; not parallel-safe).

The expected tables are recomputed in Python from the published upstream tables, not from the SQL.
"""

import subprocess
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = ROOT / "procurement" / "supply_risk"
CONTRACT = PRODUCT / "contracts" / "supply_risk.v1.odcs.yaml"
WAREHOUSE = ROOT / "warehouse"


def _status(approved: int) -> str:
    if approved == 0:
        return "blocked"
    if approved == 1:
        return "single_source"
    return "diversified"


def _rows(db: str, sql: str) -> list[tuple]:
    with duckdb.connect(str(WAREHOUSE / db), read_only=True) as con:
        return con.sql(sql).fetchall()


@pytest.fixture(scope="module")
def run():
    result = subprocess.run(
        [sys.executable, str(PRODUCT / "run.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    return result


@pytest.fixture(scope="module")
def published(run):
    assert run.returncode == 0, run.stderr
    product_risk = {
        r[0]: r
        for r in _rows(
            "procurement.duckdb",
            "SELECT product_id, product_name, is_available, ingredient_count, blocked_ingredients, "
            "single_source_ingredients, risk_level, sales_count, units_sold, revenue_cents, "
            "revenue_at_risk_cents FROM supply_risk.product_risk",
        )
    }
    exposure = {
        (r[0], r[1]): r[2:]
        for r in _rows(
            "procurement.duckdb",
            "SELECT product_id, ingredient_name, approved_suppliers, unapproved_suppliers, "
            "approved_origin_continents, supply_status FROM supply_risk.ingredient_exposure",
        )
    }
    return product_risk, exposure


@pytest.fixture(scope="module")
def upstream(run):
    sources = _rows(
        "catalog.duckdb",
        "SELECT ingredient_name, is_approved, origin_continent FROM ingredients.ingredient_sources",
    )
    products = _rows(
        "catalog.duckdb",
        "SELECT product_id, product_name, is_available FROM products_v2.products",
    )
    recipe = _rows(
        "catalog.duckdb",
        "SELECT product_id, ingredient_name FROM products_v2.recipe_lines",
    )
    sales = _rows(
        "ordering.duckdb",
        "SELECT product_id, quantity, total_price FROM transactions_v2.transactions",
    )
    return sources, products, recipe, sales


@pytest.fixture(scope="module")
def expected(upstream):
    sources, products, recipe, sales = upstream
    approved = defaultdict(int)
    unapproved = defaultdict(int)
    continents = defaultdict(set)
    for name, is_approved, continent in sources:
        if is_approved:
            approved[name] += 1
            continents[name].add(continent)
        else:
            unapproved[name] += 1

    exposure = {
        (pid, ing): (
            approved[ing],
            unapproved[ing],
            len(continents[ing]),
            _status(approved[ing]),
        )
        for pid, ing in recipe
    }

    menu = {pid for pid, _, _ in products}
    count, units, revenue = defaultdict(int), defaultdict(int), defaultdict(Decimal)
    for pid, quantity, total_price in sales:
        if pid in menu:
            count[pid] += 1
            units[pid] += quantity
            revenue[pid] += total_price

    product_risk = {}
    for pid, name, is_available in products:
        statuses = [s for (p, _), (*_, s) in exposure.items() if p == pid]
        blocked = statuses.count("blocked")
        single = statuses.count("single_source")
        level = "blocked" if blocked else "single_source" if single else "diversified"
        cents = int((revenue[pid] * 100).to_integral_value())
        product_risk[pid] = (
            pid,
            name,
            is_available,
            len(statuses),
            blocked,
            single,
            level,
            count[pid],
            units[pid],
            cents,
            0 if level == "diversified" else cents,
        )
    return product_risk, exposure


def test_run_publishes_both_tables_without_warnings(run):
    assert run.returncode == 0, run.stderr
    assert "supply_risk.supply_risk.product_risk v1.0.0: published 6, quarantined 0" in run.stdout
    assert "supply_risk.supply_risk.ingredient_exposure v1.0.0: published 33, quarantined 0" in run.stdout
    assert "deprecated" not in run.stderr
    assert "Traceback" not in run.stderr


def test_ingredient_exposure_matches_recomputation(published, expected):
    assert published[1] == expected[1]


def test_product_risk_matches_recomputation(published, expected):
    assert published[0] == expected[0]


def test_blocked_exactly_when_catalog_says_unavailable(published):
    product_risk, _ = published
    blocked = {pid for pid, r in product_risk.items() if r[6] == "blocked"}
    unavailable = {pid for pid, r in product_risk.items() if not r[2]}
    assert blocked == unavailable == {"ck-004"}


def test_matcha_is_blocked_and_the_sample_has_every_status(published):
    _, exposure = published
    assert exposure[("ck-004", "matcha")][3] == "blocked"
    assert {e[3] for e in exposure.values()} == {
        "blocked",
        "single_source",
        "diversified",
    }


def test_sales_reconcile_with_the_published_ledger(published, upstream):
    product_risk, _ = published
    _, _, _, sales = upstream
    assert sum(r[7] for r in product_risk.values()) == len(sales)
    assert sum(r[8] for r in product_risk.values()) == sum(q for _, q, _ in sales)
    assert sum(r[9] for r in product_risk.values()) == int(sum(t for *_, t in sales) * 100)


def test_run_log_records_the_latest_run(published):
    latest = _rows(
        "procurement.duckdb",
        "SELECT port, contract_id, contract_version, input_rows, published_rows, quarantined_rows, status "
        "FROM ops.runs QUALIFY row_number() OVER (PARTITION BY port ORDER BY finished_at DESC) = 1",
    )
    assert sorted(latest) == [
        (
            "supply_risk.ingredient_exposure",
            "procurement.supply_risk",
            "1.0.0",
            33,
            33,
            0,
            "published",
        ),
        (
            "supply_risk.product_risk",
            "procurement.supply_risk",
            "1.0.0",
            6,
            6,
            0,
            "published",
        ),
    ]


def test_contract_declarations():
    contract = yaml.safe_load(CONTRACT.read_text())
    assert (contract["id"], contract["version"], contract["status"]) == (
        "procurement.supply_risk",
        "1.0.0",
        "active",
    )
    assert contract["domain"] == "procurement"
    assert contract["team"] == [{"username": "procurement-team", "role": "owner"}]

    custom = {c["property"]: c["value"] for c in contract["customProperties"]}
    assert custom["quarantine_threshold_pct"] == 0
    assert {(i["name"], i["contract"], i["object"]) for i in custom["inputs"]} == {
        (
            "ingredients",
            "catalog/ingredients/contracts/ingredients.v1.odcs.yaml",
            "ingredient_sources",
        ),
        ("products", "catalog/products/contracts/products.v2.odcs.yaml", "products"),
        (
            "recipe_lines",
            "catalog/products/contracts/products.v2.odcs.yaml",
            "recipe_lines",
        ),
        (
            "transactions",
            "ordering/transactions/contracts/transactions.v2.odcs.yaml",
            "transactions",
        ),
    }

    objects = {o["name"]: o for o in contract["schema"]}
    assert set(objects) == {"product_risk", "ingredient_exposure"}
    keys = {name: [p["name"] for p in o["properties"] if p.get("primaryKey")] for name, o in objects.items()}
    assert keys == {
        "product_risk": ["product_id"],
        "ingredient_exposure": ["product_id", "ingredient_name"],
    }
    assert len(objects["product_risk"]["quality"]) == 3
    assert len(objects["ingredient_exposure"]["quality"]) == 1
    for o in objects.values():
        for p in o["properties"]:
            assert p["classification"] in {"public", "internal"}
            assert "customProperties" not in p


def test_ck_005_sales_count_both_its_till_names(published):
    # the till rang ck-005 up as Pecan Pies before 2026-09-15 and as Pearly Pies since (AD-016)
    product_risk, _ = published
    by_name = dict(
        _rows(
            "ordering.duckdb",
            "SELECT product_name, count(*) FROM transactions.transactions "
            "WHERE product_name IN ('Pecan Pies', 'Pearly Pies') GROUP BY 1",
        )
    )
    assert set(by_name) == {"Pecan Pies", "Pearly Pies"}
    assert product_risk["ck-005"][7] == by_name["Pecan Pies"] + by_name["Pearly Pies"]
