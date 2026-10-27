"""BH-10/BH-12 e2e: recommendations/product_affinity on the real mesh. Run `task sample run` first (shared warehouse,
not parallel-safe).

Expectations come from the spec (BH-10, BH-12) and are recomputed here in Python from the PUBLISHED catalog products
and ordering transactions, not from the transform SQL.
"""

import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = ROOT / "recommendations" / "product_affinity"
CONTRACT = PRODUCT / "contracts" / "product_affinity.v1.odcs.yaml"
DEPRECATION = (
    "meshkit: warning: catalog.products v1.0.0 is deprecated; "
    "superseded by catalog/products/contracts/products.v2.odcs.yaml"
)


def query(domain: str, sql: str, *params) -> list[tuple]:
    con = duckdb.connect(str(ROOT / "warehouse" / f"{domain}.duckdb"), read_only=True)
    try:
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


@pytest.fixture(scope="module")
def run_result() -> subprocess.CompletedProcess:
    """Run the product for real (idempotent republish) to capture its stderr."""
    return subprocess.run([sys.executable, str(PRODUCT / "run.py")], capture_output=True, text=True, cwd=ROOT)


@pytest.fixture(scope="module")
def expected(run_result) -> dict[tuple[str, str], tuple[int, float]]:
    """{(product_id, paired_product_id): (shared_customers, confidence)} from the published upstream tables."""
    ids = dict(query("catalog", "SELECT product_name, product_id FROM products.products"))
    buyers: dict[str, set[int]] = defaultdict(set)  # product_id -> distinct customers
    for customer_id, product_name in query(
        "ordering", "SELECT customer_id, product_name FROM transactions.transactions"
    ):
        if product_name in ids:  # transactions for an unknown cookie are ignored
            buyers[ids[product_name]].add(customer_id)
    result = {}
    for a in buyers:
        for b in buyers:
            shared = len(buyers[a] & buyers[b])
            if a != b and shared >= 1:
                result[(a, b)] = (shared, shared / len(buyers[a]))
    return result


def published() -> dict[tuple[str, str], tuple[int, float]]:
    rows = query(
        "recommendations",
        "SELECT product_id, paired_product_id, shared_customers, confidence FROM product_affinity.product_affinity",
    )
    return {(a, b): (n, c) for a, b, n, c in rows}


def test_no_product_is_paired_with_itself_and_every_pair_is_unique():
    rows = query("recommendations", "SELECT product_id, paired_product_id FROM product_affinity.product_affinity")
    assert rows, "product_affinity is empty: run `task sample run` first"
    assert all(a != b for a, b in rows)
    assert len(set(rows)) == len(rows)


def test_shared_customers_and_confidence_equal_the_values_recomputed_from_published_transactions_and_products(expected):
    got = published()
    assert expected, "no co-purchases recomputed from the published transactions"
    assert set(got) == set(expected)
    for pair, (shared, confidence) in expected.items():
        assert got[pair][0] == shared, pair
        assert got[pair][1] == pytest.approx(confidence, abs=1e-12), pair


def test_values_stay_in_the_contract_ranges_and_shared_customers_is_symmetric():
    got = published()
    assert all(n >= 1 and 0 <= c <= 1 for n, c in got.values())
    # shared_customers is symmetric, confidence is relative to the first cookie's buyers
    assert all(got[(a, b)][0] == got[(b, a)][0] for (a, b) in got)


def test_the_contract_declares_the_shared_customers_minimum_and_the_confidence_range_the_spec_states():
    [schema] = yaml.safe_load(CONTRACT.read_text())["schema"]
    options = {p["name"]: p.get("logicalTypeOptions", {}) for p in schema["properties"]}
    assert options["shared_customers"]["minimum"] == 1
    assert (options["confidence"]["minimum"], options["confidence"]["maximum"]) == (0, 1)


def test_the_run_prints_the_products_v1_deprecation_warning_and_succeeds(run_result):
    assert run_result.returncode == 0, run_result.stderr
    assert DEPRECATION in run_result.stderr.splitlines()
    assert "Traceback" not in run_result.stderr


def test_the_contract_declares_products_v1_and_transactions_as_inputs_and_the_pair_primary_key():
    contract = yaml.safe_load(CONTRACT.read_text())
    assert (contract["id"], contract["version"], contract["status"]) == (
        "recommendations.product_affinity",
        "1.0.0",
        "active",
    )
    props = {c["property"]: c["value"] for c in contract["customProperties"]}
    assert {i["contract"] for i in props["inputs"]} == {
        "catalog/products/contracts/products.v1.odcs.yaml",
        "ordering/transactions/contracts/transactions.v1.odcs.yaml",
    }
    [schema] = contract["schema"]
    pk = {p["name"]: p["primaryKeyPosition"] for p in schema["properties"] if p.get("primaryKey")}
    assert pk == {"product_id": 1, "paired_product_id": 2}
    assert all("classification" in p for p in schema["properties"])


def test_the_run_log_records_the_published_pairs(run_result):
    rows = query(
        "recommendations",
        "SELECT contract_id, contract_version, published_rows, quarantined_rows FROM ops.runs "
        "WHERE product = 'product_affinity' AND status = 'published' ORDER BY finished_at DESC LIMIT 1",
    )
    assert rows == [("recommendations.product_affinity", "1.0.0", len(published()), 0)]
