"""BH-03 e2e: ordering/customers on the real mesh. Run `task sample run` first (shared warehouse, not parallel-safe).

Expectations come from the spec (BH-01/BH-03, MK-24) and from the till's own rows read in Python, not from the
transform SQL. The quarantine table is append-only, so every read is filtered by the latest run's id.
"""

import hashlib
import json
import re
from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "ordering" / "customers" / "contracts" / "customers.v1.odcs.yaml"
ORDERING_DB = ROOT / "warehouse" / "ordering.duckdb"
PII = {"first_name", "last_name", "email", "phone", "postal_code"}
PLANTED = {17, 211}
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[a-z]{2,}")  # BH-03: email pattern, a full match


def query(sql: str, *params) -> list[tuple]:
    con = duckdb.connect(str(ORDERING_DB), read_only=True)
    try:
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@pytest.fixture(scope="module")
def latest_run() -> str:
    rows = query(
        "SELECT run_id FROM ops.runs WHERE product = 'customers' AND status = 'published' ORDER BY finished_at DESC LIMIT 1"
    )
    assert rows, "no published run of ordering/customers: run `task sample run` first"
    return rows[0][0]


@pytest.fixture(scope="module")
def till() -> dict[int, dict]:
    con = duckdb.connect(str(ORDERING_DB), read_only=True)
    try:
        cur = con.execute("SELECT * FROM till.customers")
        names = [d[0] for d in cur.description]
        return {r[0]: dict(zip(names, r)) for r in cur.fetchall()}
    finally:
        con.close()


def test_298_of_the_300_customers_are_published_all_with_a_well_formed_email(till):
    published = {i for (i,) in query("SELECT customer_id FROM customers.customers")}
    assert len(till) == 300
    assert len(published) == 298
    assert published == set(till) - PLANTED
    emails = [e for (e,) in query("SELECT email FROM customers.customers")]
    assert all(EMAIL.fullmatch(e) for e in emails)


def test_quarantine_holds_ids_17_and_211_on_the_email_pattern_rule(latest_run):
    rows = query("SELECT rule, payload FROM ops.customers__customers__quarantine WHERE run_id = ?", latest_run)
    assert len(rows) == 2
    assert {rule for rule, _ in rows} == {"email pattern"}
    assert {json.loads(payload)["customer_id"] for _, payload in rows} == PLANTED


def test_the_quarantined_payload_holds_the_sha256_of_the_email_and_not_the_email(latest_run, till):
    rows = query("SELECT payload FROM ops.customers__customers__quarantine WHERE run_id = ?", latest_run)
    for (payload,) in rows:
        row = json.loads(payload)
        original = till[row["customer_id"]]
        assert row["email"] == sha256(original["email_address"])
        assert re.fullmatch(r"[0-9a-f]{64}", row["email"])
        assert original["email_address"] not in payload
        # every PII column is hashed, a null stays null, the rest is kept as is (MK-24)
        for column, source in {
            "first_name": "first_name",
            "last_name": "last_name",
            "phone": "phone_number",
            "postal_code": "postal_zip_code",
        }.items():
            value = original[source]
            assert row[column] == (None if value is None else sha256(value))
        assert (row["city"], row["country"], row["marketing_opt_in"]) == (
            original["city"],
            original["country"],
            original["marketing_opt_in"],
        )


def test_the_contract_declares_the_five_pii_properties_restricted_and_nothing_else_pii():
    [customers] = yaml.safe_load(CONTRACT.read_text())["schema"]
    pii, restricted = set(), set()
    for prop in customers["properties"]:
        flags = {c["property"]: c["value"] for c in prop.get("customProperties", [])}
        if flags.get("pii") is True:
            pii.add(prop["name"])
        if prop["classification"] == "restricted":
            restricted.add(prop["name"])
    assert pii == PII
    assert restricted == PII
    by_name = {p["name"]: p for p in customers["properties"]}
    assert by_name["customer_id"].get("primaryKey") is True
    assert (
        by_name["marketing_opt_in"]["logicalType"] == "boolean" and by_name["marketing_opt_in"].get("required") is True
    )
    assert "pattern" in by_name["email"]["logicalTypeOptions"]


def test_the_published_rows_equal_the_till_with_its_columns_renamed(till):
    published = query(
        "SELECT customer_id, first_name, last_name, email, phone, postal_code, city, country, marketing_opt_in "
        "FROM customers.customers ORDER BY customer_id"
    )
    expected = [
        (i, t["first_name"], t["last_name"], t["email_address"], t["phone_number"], t["postal_zip_code"], t["city"], t["country"], t["marketing_opt_in"])
        for i, t in sorted(till.items())
        if i not in PLANTED
    ]  # fmt: skip
    assert published == expected
    types = dict(query("SELECT column_name, column_type FROM (DESCRIBE customers.customers)"))
    assert types["marketing_opt_in"] == "BOOLEAN"


def test_the_run_log_counts_298_published_and_2_quarantined(latest_run):
    rows = query(
        "SELECT contract_id, contract_version, input_rows, published_rows, quarantined_rows FROM ops.runs WHERE run_id = ?",
        latest_run,
    )
    assert rows == [("ordering.customers", "1.0.0", 300, 298, 2)]
