"""Ordering's tills: write till.transactions, the 3,000 sales of the Bakehouse tills (BH-01).

Each sale references an existing customer and franchise (run the franchises and customers generators first),
sells one of the six cookies at the till's own price and keeps the full 16-digit card number: the till is
the system of record, the published product will not. The till rings a cookie up by name, and Pearly Pies was
called Pecan Pies before 2026-09-15 (AD-016). Three sales are planted with `quantity = 0` (ids 100,
1500, 2900). `total_price = quantity * unit_price` on every row. Rewriting the table gives identical rows.

    uv run python ordering/transactions/generate_sample.py [--root PATH] [--scenario NAME]

Scenarios, for the demos:
    duplicate-key   the till writes one more copy of transaction 42
    over-threshold  200 more sales get `quantity = 0` (203 of 3,000 = 6.8%, above the contract's 5%)
    unknown-cookie  12 sales are rung up as Seoul Sesame, a cookie Catalog has not listed
"""

import argparse
import random
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import duckdb

SEED = 20261025
COUNT = 3000
PLANTED_ZERO = (100, 1500, 2900)
DUPLICATED_ID = 42
EXTRA_ZERO = 200
UNKNOWN_COOKIE = "Seoul Sesame"
UNKNOWN_SALES = 12
# The till's own price list, in USD, by cookie name: the till knows names, not Catalog's product ids.
PRICES = {
    "Golden Gate Ginger": Decimal("3.50"),
    "Outback Oatmeal": Decimal("3.25"),
    "Austin Almond Biscotti": Decimal("4.00"),
    "Tokyo Tidbits": Decimal("4.50"),
    "Pearly Pies": Decimal("3.75"),
    "Orchard Oasis": Decimal("3.95"),
}
PAYMENT_METHODS = ["visa", "mastercard", "amex"]
FIRST_SALE = datetime(2026, 9, 1, 8, 0, 0)
SELLING_SECONDS = 30 * 24 * 3600
# Names the tills used before a rename: (menu name, old name, first day of the menu name).
RENAMES = [("Pearly Pies", "Pecan Pies", datetime(2026, 9, 15))]


def till_name(cookie: str, at: datetime) -> str:
    """The name the till rang ``cookie`` up under at ``at``."""
    for name, old_name, renamed_on in RENAMES:
        if cookie == name and at < renamed_on:
            return old_name
    return cookie


def transaction_rows(customer_ids: list[int], franchise_ids: list[int], scenario: str | None = None) -> list[tuple]:
    rng = random.Random(SEED)
    cookies = list(PRICES)
    rows = []
    for transaction_id in range(1, COUNT + 1):
        product = rng.choice(cookies)
        quantity = 0 if transaction_id in PLANTED_ZERO else rng.randint(1, 12)
        unit_price = PRICES[product]
        customer_id = rng.choice(customer_ids)
        franchise_id = rng.choice(franchise_ids)
        at = FIRST_SALE + timedelta(seconds=rng.randrange(SELLING_SECONDS))
        rows.append(
            (
                transaction_id,
                customer_id,
                franchise_id,
                at,
                till_name(product, at),
                quantity,
                unit_price,
                quantity * unit_price,
                rng.choice(PAYMENT_METHODS),
                f"{rng.randrange(10**16):016d}",
            )
        )
    if scenario == "over-threshold":
        ordinary = [i for i in range(1, COUNT + 1) if i not in PLANTED_ZERO]
        for transaction_id in ordinary[::14][:EXTRA_ZERO]:  # a fixed spread over the day's sales
            row = rows[transaction_id - 1]
            rows[transaction_id - 1] = (*row[:5], 0, row[6], Decimal("0.00"), *row[8:])
    if scenario == "unknown-cookie":
        ordinary = [i for i in range(1, COUNT + 1) if i not in PLANTED_ZERO]
        for transaction_id in ordinary[:: len(ordinary) // UNKNOWN_SALES][:UNKNOWN_SALES]:  # a fixed spread
            row = rows[transaction_id - 1]
            rows[transaction_id - 1] = (*row[:4], UNKNOWN_COOKIE, *row[5:])
    if scenario == "duplicate-key":
        rows.append(rows[DUPLICATED_ID - 1])
    return rows


def write_transactions(root: Path, scenario: str | None = None) -> Path:
    db = root / "warehouse" / "ordering.duckdb"
    db.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db))
    try:
        try:
            customer_ids = [i for (i,) in con.execute("SELECT customer_id FROM till.customers ORDER BY 1").fetchall()]
            franchise_ids = [
                i for (i,) in con.execute("SELECT franchise_id FROM till.franchises ORDER BY 1").fetchall()
            ]
        except duckdb.CatalogException as err:
            raise SystemExit(
                f"till.customers and till.franchises must exist first: run their generators ({err})"
            ) from None
        con.execute(
            "CREATE OR REPLACE TABLE till.transactions (transaction_id INTEGER, customer_id INTEGER, franchise_id INTEGER, "
            "date_time TIMESTAMP, product VARCHAR, quantity INTEGER, unit_price DECIMAL(10,2), total_price DECIMAL(10,2), "
            "payment_method VARCHAR, card_number VARCHAR)"
        )
        con.executemany(
            "INSERT INTO till.transactions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            transaction_rows(customer_ids, franchise_ids, scenario),
        )
    finally:
        con.close()
    return db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[2], help="mesh root (default: this repository)"
    )
    parser.add_argument(
        "--scenario",
        choices=["duplicate-key", "over-threshold", "unknown-cookie"],
        help="duplicate-key: the till repeats transaction 42; over-threshold: 200 more sales get quantity 0; "
        "unknown-cookie: 12 sales are rung up as Seoul Sesame",
    )
    args = parser.parse_args(argv)
    print(f"wrote till.transactions into {write_transactions(args.root, args.scenario)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
