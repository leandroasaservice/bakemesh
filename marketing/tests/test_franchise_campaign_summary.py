"""BH-14 e2e: marketing/franchise_campaign_summary on the real mesh. Run `task sample run` first (shared warehouse,
not parallel-safe).

Expectations come from the spec (BH-14) and are recomputed here in Python from the PUBLISHED marketing
campaign_audience and ordering franchises, not from the transform SQL.
"""

import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = ROOT / "marketing" / "franchise_campaign_summary"
CONTRACT = PRODUCT / "contracts" / "franchise_campaign_summary.v1.odcs.yaml"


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
    franchises = {
        f: name for f, name in query("ordering", "SELECT franchise_id, franchise_name FROM franchises.franchises")
    }
    audience = query(
        "marketing", "SELECT home_franchise_id, offer_product_name FROM campaign_audience.campaign_audience"
    )
    offers: dict[int, Counter] = defaultdict(Counter)
    for franchise_id, offer in audience:
        offers[franchise_id][offer] += 1
    return {"franchises": franchises, "audience_rows": len(audience), "offers": offers}


@pytest.fixture(scope="module")
def expected(world) -> dict[int, tuple[str, int, str | None]]:
    """{franchise_id: (franchise_name, audience_size, top_offer_product_name)} per BH-14."""
    result = {}
    for franchise_id, name in world["franchises"].items():
        counts = world["offers"].get(franchise_id, Counter())
        top = (
            min(counts, key=lambda offer: (-counts[offer], offer)) if counts else None
        )  # most frequent, tie -> alphabetical
        result[franchise_id] = (name, sum(counts.values()), top)
    return result


def published() -> dict[int, tuple[str, int, str | None]]:
    rows = query(
        "marketing",
        "SELECT franchise_id, franchise_name, audience_size, top_offer_product_name FROM franchise_campaign_summary.franchise_campaign_summary",
    )
    return {f: (name, size, top) for f, name, size, top in rows}


def test_there_is_one_row_per_published_franchise(world):
    got = published()
    assert len(got) == 48
    assert set(got) == set(world["franchises"])
    assert (
        len(query("marketing", "SELECT franchise_id FROM franchise_campaign_summary.franchise_campaign_summary")) == 48
    )  # one each
    assert {f: name for f, (name, _, _) in got.items()} == world["franchises"]


def test_audience_sizes_add_up_to_the_audience_rows_and_match_each_franchise(world, expected):
    got = published()
    assert world["audience_rows"] > 0
    assert sum(size for _, size, _ in got.values()) == world["audience_rows"]
    assert {f: size for f, (_, size, _) in got.items()} == {f: size for f, (_, size, _) in expected.items()}
    assert all(isinstance(size, int) and size >= 0 for _, size, _ in got.values())


def test_the_top_offer_is_the_most_frequent_one_with_ties_to_the_alphabetically_first(world, expected):
    got = published()
    assert {f: top for f, (_, _, top) in got.items()} == {f: top for f, (_, _, top) in expected.items()}
    ties = [f for f, counts in world["offers"].items() if sorted(counts.values())[-2:-1] == [max(counts.values())]]
    assert ties, "the sample has no top-offer tie to test against"


def test_the_top_offer_is_null_exactly_when_the_audience_is_empty(world):
    got = published()
    empty = [f for f, (_, size, _) in got.items() if size == 0]
    assert empty, "the sample has no franchise without an audience to test against"
    assert any(size > 0 for _, size, _ in got.values())
    for franchise_id, (_, size, top) in got.items():
        assert (top is None) == (size == 0), franchise_id


def test_the_run_succeeds_and_the_contract_declares_no_pii_column(run_result):
    assert run_result.returncode == 0, run_result.stderr
    assert "Traceback" not in run_result.stderr
    contract = yaml.safe_load(CONTRACT.read_text())
    assert (contract["id"], contract["version"], contract["status"]) == (
        "marketing.franchise_campaign_summary",
        "1.0.0",
        "active",
    )
    [schema] = contract["schema"]
    assert [p["name"] for p in schema["properties"]] == [
        "franchise_id",
        "franchise_name",
        "audience_size",
        "top_offer_product_name",
    ]
    assert [p["name"] for p in schema["properties"] if p.get("primaryKey")] == ["franchise_id"]
    assert all("classification" in p for p in schema["properties"])
    assert not any(c.get("property") == "pii" for p in schema["properties"] for c in p.get("customProperties", []))
    assert all(p["classification"] != "restricted" for p in schema["properties"])


def test_the_contract_declares_the_audience_size_minimum_the_spec_states():
    [schema] = yaml.safe_load(CONTRACT.read_text())["schema"]
    audience_size = next(p for p in schema["properties"] if p["name"] == "audience_size")
    assert audience_size["logicalType"] == "integer"
    assert audience_size["logicalTypeOptions"]["minimum"] == 0


def test_the_contract_reads_the_audience_and_the_franchises():
    contract = yaml.safe_load(CONTRACT.read_text())
    props = {c["property"]: c["value"] for c in contract["customProperties"]}
    assert {i["contract"] for i in props["inputs"]} == {
        "marketing/campaign_audience/contracts/campaign_audience.v1.odcs.yaml",
        "ordering/franchises/contracts/franchises.v1.odcs.yaml",
    }
