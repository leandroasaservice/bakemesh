"""BH-13 e2e: marketing/campaign_audience on the real mesh. Run `task sample run` first (shared warehouse,
not parallel-safe).

Expectations come from the spec (BH-13) and are recomputed here in Python from the PUBLISHED ordering customers,
franchises and transactions, recommendations next_cookie and catalog products v2, not from the transform SQL.
"""

import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = ROOT / "marketing" / "campaign_audience"
CONTRACT = PRODUCT / "contracts" / "campaign_audience.v1.odcs.yaml"
COLUMNS = [
    "customer_id", "first_name", "email", "home_franchise_id", "home_franchise_name",
    "offer_product_id", "offer_product_name", "offer_price_cents", "score",
]  # fmt: skip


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
    """The published inputs, read in Python."""
    customers = {
        c: (first, email, opt_in)
        for c, first, email, opt_in in query(
            "ordering", "SELECT customer_id, first_name, email, marketing_opt_in FROM customers.customers"
        )
    }
    franchises = {
        f: name for f, name in query("ordering", "SELECT franchise_id, franchise_name FROM franchises.franchises")
    }
    visits: dict[int, Counter] = defaultdict(Counter)
    for customer_id, franchise_id in query(
        "ordering", "SELECT customer_id, franchise_id FROM transactions.transactions"
    ):
        visits[customer_id][franchise_id] += 1
    next_cookie = {
        c: (p, s)
        for c, p, s in query("recommendations", "SELECT customer_id, product_id, score FROM next_cookie.next_cookie")
    }
    products = {
        p: (name, cents)
        for p, name, cents in query(
            "catalog", "SELECT product_id, product_name, unit_price_cents FROM products_v2.products"
        )
    }
    return {
        "customers": customers,
        "franchises": franchises,
        "visits": visits,
        "next_cookie": next_cookie,
        "products": products,
    }


def published() -> dict[int, tuple]:
    rows = query("marketing", f"SELECT {', '.join(COLUMNS)} FROM campaign_audience.campaign_audience")
    return {row[0]: row[1:] for row in rows}


def test_every_audience_row_is_an_opted_in_customer(world):
    got = published()
    assert got, "campaign_audience is empty: run `task sample run` first"
    assert all(world["customers"][c][2] is True for c in got)
    assert any(not opt_in for _, _, opt_in in world["customers"].values()), (
        "the sample has no opted-out customer to test against"
    )


def test_the_audience_is_exactly_opted_in_customers_with_a_next_cookie_among_the_published_customers(world):
    expected = {c for c, (_, _, opt_in) in world["customers"].items() if opt_in and c in world["next_cookie"]}
    got = published()
    assert set(got) == expected
    assert len(got) == len(
        query("marketing", "SELECT customer_id FROM campaign_audience.campaign_audience")
    )  # one row each
    # each exclusion rule actually bites on the sample
    assert {c for c, (_, _, opt_in) in world["customers"].items() if not opt_in} & set(world["next_cookie"])
    assert set(world["next_cookie"]) - set(world["customers"]), "no quarantined customer has a next_cookie row"
    assert {c for c in world["customers"] if world["customers"][c][2]} - set(world["next_cookie"])


def test_home_franchise_is_the_one_with_most_of_the_customers_transactions_ties_to_the_lowest_id(world):
    got = published()
    ties = 0
    for customer_id, (_, _, franchise_id, franchise_name, *_rest) in got.items():
        counts = world["visits"][customer_id]
        top = max(counts.values())
        winners = sorted(f for f, n in counts.items() if n == top)
        ties += len(winners) > 1
        assert franchise_id == winners[0], customer_id
        assert franchise_name == world["franchises"][franchise_id], customer_id
    assert ties, "the sample has no home-franchise tie to test against"


def test_the_offer_is_the_next_cookie_priced_and_named_from_products_v2(world):
    got = published()
    for customer_id, (_, _, _, _, product_id, product_name, price_cents, score) in got.items():
        suggested, suggested_score = world["next_cookie"][customer_id]
        name, cents = world["products"][suggested]
        assert (product_id, product_name, price_cents) == (suggested, name, cents), customer_id
        assert score == pytest.approx(suggested_score, abs=1e-12), customer_id
    assert all(isinstance(row[6], int) and row[6] >= 1 for row in got.values())


def test_first_name_and_email_come_from_the_published_customers(world):
    for customer_id, (first_name, email, *_rest) in published().items():
        assert (first_name, email) == world["customers"][customer_id][:2], customer_id


def test_the_run_prints_no_deprecation_warning_and_succeeds(run_result):
    assert run_result.returncode == 0, run_result.stderr
    assert "deprecated" not in run_result.stderr
    assert "Traceback" not in run_result.stderr


def test_the_contract_reads_products_v2_declares_pii_and_classifies_every_column():
    contract = yaml.safe_load(CONTRACT.read_text())
    assert (contract["id"], contract["version"], contract["status"]) == (
        "marketing.campaign_audience",
        "1.0.0",
        "active",
    )
    props = {c["property"]: c["value"] for c in contract["customProperties"]}
    assert {i["contract"] for i in props["inputs"]} == {
        "ordering/customers/contracts/customers.v1.odcs.yaml",
        "ordering/franchises/contracts/franchises.v1.odcs.yaml",
        "ordering/transactions/contracts/transactions.v1.odcs.yaml",
        "recommendations/next_cookie/contracts/next_cookie.v1.odcs.yaml",
        "catalog/products/contracts/products.v2.odcs.yaml",
    }
    [schema] = contract["schema"]
    assert [p["name"] for p in schema["properties"]] == COLUMNS
    assert [p["name"] for p in schema["properties"] if p.get("primaryKey")] == ["customer_id"]
    assert all("classification" in p for p in schema["properties"])
    pii = {
        p["name"]
        for p in schema["properties"]
        if any(c.get("property") == "pii" and c.get("value") is True for c in p.get("customProperties", []))
    }
    assert pii == {"first_name", "email"}
    assert all(p["classification"] == "restricted" for p in schema["properties"] if p["name"] in pii)
