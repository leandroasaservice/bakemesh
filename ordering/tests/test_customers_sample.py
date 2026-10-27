"""BH-01 (customers): the till customer generator, run against a tmp_path mesh root (integration)."""

import re
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

GENERATOR = Path(__file__).resolve().parents[1] / "customers" / "generate_sample.py"
# The email contract of BH-03 (design: pattern `^[^@\s]+@[^@\s]+\.[a-z]{2,}$`, a full match).
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[a-z]{2,}")


def generate(root: Path) -> Path:
    subprocess.run([sys.executable, str(GENERATOR), "--root", str(root)], check=True, capture_output=True, text=True)
    return root / "warehouse" / "ordering.duckdb"


def rows(db: Path, sql: str) -> list[tuple]:
    con = duckdb.connect(str(db), read_only=True)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


@pytest.fixture
def db(tmp_path) -> Path:
    return generate(tmp_path)


def test_there_are_300_customers_with_distinct_ids_1_to_300(db):
    ids = [i for (i,) in rows(db, "SELECT customer_id FROM till.customers ORDER BY customer_id")]
    assert ids == list(range(1, 301))


def test_exactly_customers_17_and_211_have_a_malformed_email(db):
    emails = dict(rows(db, "SELECT customer_id, email_address FROM till.customers"))
    bad = {i for i, e in emails.items() if e is None or not EMAIL.fullmatch(e)}
    assert bad == {17, 211}


def test_both_marketing_opt_in_values_are_present_and_never_null(db):
    values = [v for (v,) in rows(db, "SELECT marketing_opt_in FROM till.customers")]
    assert set(values) == {True, False}
    assert 0.4 < sum(values) / len(values) < 0.8  # "~60% opted in"


def test_the_pii_columns_other_than_the_email_are_present_for_most_customers_and_optional_for_some(db):
    first_last = rows(
        db,
        "SELECT count(*) FROM till.customers WHERE first_name IS NULL OR last_name IS NULL OR city IS NULL OR country IS NULL",
    )
    assert first_last == [(0,)]
    phone, postal = rows(db, "SELECT count(phone_number), count(postal_zip_code) FROM till.customers")[0]
    assert 0 < phone < 300 and 0 < postal < 300  # contract: phone and postal_code are optional


def test_a_rerun_over_an_existing_till_yields_identical_rows(tmp_path):
    query = "SELECT * FROM till.customers ORDER BY ALL"
    first = rows(generate(tmp_path), query)
    second = rows(generate(tmp_path), query)
    assert first == second
    assert len(second) == 300
