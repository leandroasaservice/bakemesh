"""BH-01 (transactions), BH-19/BH-20 inputs: the till transaction generator against a tmp_path mesh root (integration)."""

import hashlib
import importlib.util
import subprocess
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

ORDERING = Path(__file__).resolve().parents[1]
COOKIE_NAMES = {
    "Golden Gate Ginger",
    "Outback Oatmeal",
    "Austin Almond Biscotti",
    "Tokyo Tidbits",
    "Pearly Pies",
    "Orchard Oasis",
}
TILL_NAMES = COOKIE_NAMES | {"Pecan Pies"}  # ck-005 was sold as Pecan Pies until 2026-09-15 (AD-016)
RENAMED_ON = datetime(2026, 9, 15)
# SHA-256 of the till's 3,000 sales generated at 84b53e6, before the rename: each row's repr, ordered by id, joined by
# newlines. With Pecan Pies read back as Pearly Pies, the generator must still give exactly these rows.
DIGEST_BEFORE_RENAME = "e52a9862fe4d97188f10b60d4fce6c26b351d00785ce99f9751ae521206f7519"


def run(script: str, root: Path, *flags: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(ORDERING / script / "generate_sample.py"), "--root", str(root), *flags],
        check=check,
        capture_output=True,
        text=True,
    )


def generate(root: Path, *flags: str) -> Path:
    run("franchises", root)
    run("customers", root)
    run("transactions", root, *flags)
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


def test_there_are_3000_transactions_with_ids_1_to_3000(db):
    assert [i for (i,) in rows(db, "SELECT transaction_id FROM till.transactions ORDER BY 1")] == list(range(1, 3001))


def test_every_transaction_references_an_existing_customer_and_franchise(db):
    orphans = rows(
        db,
        "SELECT transaction_id FROM till.transactions t "
        "WHERE t.customer_id NOT IN (SELECT customer_id FROM till.customers) "
        "OR t.franchise_id NOT IN (SELECT franchise_id FROM till.franchises)",
    )
    assert orphans == []
    assert rows(db, "SELECT count(*) FROM till.transactions WHERE customer_id IS NULL OR franchise_id IS NULL") == [
        (0,)
    ]


def test_products_are_the_seven_till_names_and_each_is_sold(db):
    sold = {p for (p,) in rows(db, "SELECT DISTINCT product FROM till.transactions")}
    assert sold == TILL_NAMES  # names, not Catalog's ck-00x ids


def _generator():
    spec = importlib.util.spec_from_file_location(
        "transactions_generator", ORDERING / "transactions" / "generate_sample.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ck_005_is_rung_up_as_pecan_pies_before_2026_09_15_and_pearly_pies_from_then(db):
    till_name = _generator().till_name
    assert till_name("Pearly Pies", datetime(2026, 9, 14, 23, 59, 59)) == "Pecan Pies"
    assert till_name("Pearly Pies", datetime(2026, 9, 15, 0, 0, 0)) == "Pearly Pies"
    assert till_name("Tokyo Tidbits", datetime(2026, 9, 1, 8, 0, 0)) == "Tokyo Tidbits"
    ck_005 = rows(db, "SELECT date_time, product FROM till.transactions WHERE product IN ('Pecan Pies', 'Pearly Pies')")
    assert {p for _, p in ck_005} == {"Pecan Pies", "Pearly Pies"}
    assert all((p == "Pecan Pies") == (at < RENAMED_ON) for at, p in ck_005)


def test_the_sales_equal_the_seeded_output_before_the_rename_but_for_the_name(db):
    sales = rows(db, "SELECT * FROM till.transactions ORDER BY transaction_id")
    before = [tuple("Pearly Pies" if v == "Pecan Pies" else v for v in row) for row in sales]
    assert len(before) == 3000
    assert hashlib.sha256("\n".join(repr(r) for r in before).encode()).hexdigest() == DIGEST_BEFORE_RENAME


def test_unknown_cookie_names_12_sales_seoul_sesame_and_changes_nothing_else(tmp_path):
    baseline = rows(generate(tmp_path / "a"), "SELECT * FROM till.transactions ORDER BY transaction_id")
    db = generate(tmp_path / "b", "--scenario", "unknown-cookie")
    sales = rows(db, "SELECT * FROM till.transactions ORDER BY transaction_id")
    assert len(sales) == 3000
    unknown = [row for row in sales if row[4] == "Seoul Sesame"]
    assert len(unknown) == 12
    renamed_back = [
        (*row[:4], baseline[i][4], *row[5:]) if row[4] == "Seoul Sesame" else row for i, row in enumerate(sales)
    ]
    assert renamed_back == baseline


def test_card_numbers_are_16_digits_and_payment_methods_are_visa_mastercard_or_amex(db):
    cards = [c for (c,) in rows(db, "SELECT card_number FROM till.transactions")]
    assert all(len(c) == 16 and c.isdigit() for c in cards)
    assert {m for (m,) in rows(db, "SELECT DISTINCT payment_method FROM till.transactions")} == {
        "visa",
        "mastercard",
        "amex",
    }


def test_the_total_price_is_quantity_times_unit_price_on_every_row(db):
    data = rows(db, "SELECT quantity, unit_price, total_price FROM till.transactions")
    assert len(data) == 3000
    assert all(total == quantity * price for quantity, price, total in data)
    assert all(price > 0 for _, price, _ in data) and all(isinstance(price, Decimal) for _, price, _ in data)


def test_exactly_ids_100_1500_2900_have_quantity_zero_and_the_rest_one_to_twelve(db):
    zero = {i for (i,) in rows(db, "SELECT transaction_id FROM till.transactions WHERE quantity = 0")}
    assert zero == {100, 1500, 2900}
    assert rows(db, "SELECT count(*) FROM till.transactions WHERE quantity NOT BETWEEN 0 AND 12") == [(0,)]


@pytest.mark.parametrize("scenario", [None, "duplicate-key", "over-threshold", "unknown-cookie"])
def test_a_rerun_over_an_existing_till_yields_identical_rows(tmp_path, scenario):
    flags = ("--scenario", scenario) if scenario else ()
    query = "SELECT * FROM till.transactions ORDER BY ALL"
    first = rows(generate(tmp_path, *flags), query)
    second = rows(generate(tmp_path, *flags), query)
    assert first == second
    assert len(second) == (3001 if scenario == "duplicate-key" else 3000)


def test_duplicate_key_adds_one_copy_of_transaction_42_and_nothing_else(tmp_path):
    baseline = rows(generate(tmp_path / "a"), "SELECT * FROM till.transactions ORDER BY ALL")
    db = generate(tmp_path / "b", "--scenario", "duplicate-key")
    assert rows(db, "SELECT count(*) FROM till.transactions") == [(3001,)]
    repeated = rows(db, "SELECT transaction_id, count(*) FROM till.transactions GROUP BY 1 HAVING count(*) > 1")
    assert repeated == [(42, 2)]
    copies = rows(db, "SELECT * FROM till.transactions WHERE transaction_id = 42")
    assert copies[0] == copies[1]
    assert rows(db, "SELECT * FROM till.transactions ORDER BY ALL") == sorted(baseline + [copies[0]])
    assert rows(db, "SELECT count(*) FROM till.transactions WHERE quantity = 0") == [(3,)]


def test_over_threshold_gives_203_zero_quantity_rows_above_five_percent(tmp_path):
    db = generate(tmp_path, "--scenario", "over-threshold")
    assert rows(db, "SELECT count(*) FROM till.transactions") == [(3000,)]
    zero = {i for (i,) in rows(db, "SELECT transaction_id FROM till.transactions WHERE quantity = 0")}
    assert len(zero) == 203
    assert {100, 1500, 2900} <= zero
    assert 203 / 3000 * 100 > 5
    assert rows(db, "SELECT count(*) FROM till.transactions WHERE total_price <> quantity * unit_price") == [(0,)]
    assert rows(db, "SELECT count(DISTINCT transaction_id) FROM till.transactions") == [
        (3000,)
    ]  # no duplicate key here


def test_without_customers_and_franchises_it_stops_with_a_message_not_a_stack_trace(tmp_path):
    proc = run("transactions", tmp_path, check=False)
    assert proc.returncode != 0
    assert "till.customers" in proc.stderr and "Traceback" not in proc.stderr
