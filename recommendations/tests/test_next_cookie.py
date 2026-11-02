"""BH-11/BH-12 e2e: recommendations/next_cookie on the real mesh. Run `task sample run` first (shared warehouse,
not parallel-safe).

Expectations come from the spec (BH-11, BH-12) and are recomputed here in Python from the PUBLISHED catalog products,
ordering transactions and recommendations product_affinity, not from the transform SQL.
"""

import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = ROOT / "recommendations" / "next_cookie"
CONTRACT = PRODUCT / "contracts" / "next_cookie.v1.odcs.yaml"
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
def world(run_result) -> dict:
    """The published inputs, read in Python: bought quantities per customer, availability, and the affinity table."""
    products = {
        pid: (name, avail)
        for pid, name, avail in query("catalog", "SELECT product_id, product_name, is_available FROM products.products")
    }
    qty: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for customer_id, product_id, quantity in query(
        "ordering", "SELECT customer_id, product_id, quantity FROM transactions_v2.transactions"
    ):
        if product_id in products:
            qty[customer_id][product_id] += quantity
    affinity: dict[str, dict[str, float]] = defaultdict(dict)
    for a, b, confidence in query(
        "recommendations", "SELECT product_id, paired_product_id, confidence FROM product_affinity.product_affinity"
    ):
        affinity[a][b] = confidence
    return {"products": products, "qty": qty, "affinity": affinity}


@pytest.fixture(scope="module")
def expected(world) -> dict[int, tuple[str, str, float]]:
    """{customer_id: (product_id, basis_product_id, score)} per BH-11."""
    result = {}
    for customer_id, bought in world["qty"].items():
        basis = min(bought, key=lambda p: (-bought[p], p))  # most-bought, tie -> lowest id
        candidates = [
            (confidence, p)
            for p, confidence in world["affinity"].get(basis, {}).items()
            if world["products"][p][1] and p not in bought  # available, never bought
        ]
        if candidates:
            confidence, product = min(candidates, key=lambda c: (-c[0], c[1]))  # best confidence, tie -> lowest id
            result[customer_id] = (product, basis, confidence)
    return result


def published() -> dict[int, tuple[str, str, float]]:
    rows = query(
        "recommendations", "SELECT customer_id, product_id, basis_product_id, score FROM next_cookie.next_cookie"
    )
    return {c: (p, b, s) for c, p, b, s in rows}


def test_never_suggests_a_product_the_customer_bought_or_one_that_is_unavailable(world):
    got = published()
    assert got, "next_cookie is empty: run `task sample run` first"
    unavailable = {p for p, (_, avail) in world["products"].items() if not avail}
    assert unavailable, "the catalog has no unavailable cookie to test against"
    for customer_id, (product, _, _) in got.items():
        assert product not in world["qty"][customer_id], customer_id
        assert product not in unavailable, customer_id


def test_basis_is_the_most_bought_product_by_quantity_with_ties_to_the_lowest_id(world):
    got = published()
    for customer_id, (_, basis, _) in got.items():
        bought = world["qty"][customer_id]
        top = max(bought.values())
        assert basis == min(p for p, q in bought.items() if q == top), customer_id


def test_suggestion_and_score_are_the_best_confidence_candidate_with_ties_to_the_lowest_id(expected):
    got = published()
    for customer_id, (product, basis, score) in expected.items():
        assert got[customer_id][0] == product, customer_id
        assert got[customer_id][1] == basis, customer_id
        assert got[customer_id][2] == pytest.approx(score, abs=1e-12), customer_id
    assert all(0 <= s <= 1 for _, _, s in got.values())


def test_a_customer_with_no_candidate_has_no_row_and_every_candidate_customer_has_one(world, expected):
    got = published()
    assert set(got) == set(expected)
    without = set(world["qty"]) - set(got)
    assert without, "expected some customers with no suggestion (their basis has no available untried pair)"
    assert len(got) == len(set(got))  # one row per customer


def test_the_contract_declares_the_score_range_the_spec_states():
    [schema] = yaml.safe_load(CONTRACT.read_text())["schema"]
    score = next(p for p in schema["properties"] if p["name"] == "score")
    assert (score["logicalTypeOptions"]["minimum"], score["logicalTypeOptions"]["maximum"]) == (0, 1)


def test_the_run_prints_the_products_v1_deprecation_warning_and_succeeds(run_result):
    assert run_result.returncode == 0, run_result.stderr
    assert DEPRECATION in run_result.stderr.splitlines()
    assert "Traceback" not in run_result.stderr


def test_the_contract_declares_its_three_inputs_with_customer_id_as_the_primary_key():
    contract = yaml.safe_load(CONTRACT.read_text())
    assert (contract["id"], contract["version"], contract["status"]) == (
        "recommendations.next_cookie",
        "1.0.0",
        "active",
    )
    props = {c["property"]: c["value"] for c in contract["customProperties"]}
    assert {i["contract"] for i in props["inputs"]} == {
        "ordering/transactions/contracts/transactions.v2.odcs.yaml",
        "catalog/products/contracts/products.v1.odcs.yaml",
        "recommendations/product_affinity/contracts/product_affinity.v1.odcs.yaml",
    }
    [schema] = contract["schema"]
    assert [p["name"] for p in schema["properties"] if p.get("primaryKey")] == ["customer_id"]
    assert all("classification" in p for p in schema["properties"])
    assert not any("pii" in p.get("tags", []) for p in schema["properties"])


def test_the_run_prints_no_deprecation_warning_for_ordering_transactions(run_result):
    assert run_result.returncode == 0, run_result.stderr
    assert "ordering.transactions" not in run_result.stderr
