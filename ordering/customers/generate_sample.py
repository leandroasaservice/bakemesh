"""Ordering's tills: write till.customers, the 300 customers who bought at a till (BH-01).

Two customers are planted with a malformed email (ids 17 and 211); about 60% have opted in to marketing.
The till keeps its own vocabulary (`email_address`, `phone_number`, `postal_zip_code`). Rewriting the table
gives identical rows.

    uv run python ordering/customers/generate_sample.py [--root PATH]
"""

import argparse
import random
from pathlib import Path

import duckdb

SEED = 20261025
COUNT = 300
OPT_IN_SHARE = 0.6
MALFORMED = {17: "dana.whitfield.example.com", 211: "omar@@mail.example.org"}  # no "@" at all / two of them

FIRST_NAMES = [
    "Ana", "Ben", "Chloe", "Dana", "Elias", "Fatima", "Gabriel", "Hana", "Ivan", "Julia", "Kenji", "Lena", "Mateo", "Nia",
    "Omar", "Priya", "Quentin", "Rosa", "Sven", "Tara", "Uma", "Victor", "Wen", "Ximena", "Yusuf", "Zoe",
]  # fmt: skip
LAST_NAMES = [
    "Alvarez", "Brandt", "Chen", "Dubois", "Eriksen", "Fischer", "Garcia", "Haddad", "Ito", "Jensen", "Kowalski", "Lopez",
    "Moreau", "Nakamura", "Okafor", "Petrov", "Quinn", "Rossi", "Silva", "Tanaka", "Usman", "Varga", "Weber", "Yilmaz",
]  # fmt: skip
EMAIL_DOMAINS = ["example.com", "example.org", "mail.example.net", "post.example.com"]
# (city, country, postal code prefix)
CITIES = [
    ("San Francisco", "USA", "941"), ("Austin", "USA", "787"), ("New York", "USA", "100"), ("Toronto", "Canada", "M5V"),
    ("London", "United Kingdom", "EC1"), ("Paris", "France", "750"), ("Berlin", "Germany", "101"), ("Madrid", "Spain", "280"),
    ("Tokyo", "Japan", "100"), ("Sydney", "Australia", "200"), ("Sao Paulo", "Brazil", "013"), ("Cape Town", "South Africa", "800"),
]  # fmt: skip


def customer_rows() -> list[tuple]:
    rng = random.Random(SEED)
    rows = []
    for customer_id in range(1, COUNT + 1):
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        city, country, postal_prefix = rng.choice(CITIES)
        email = MALFORMED.get(customer_id) or f"{first}.{last}{customer_id}@{rng.choice(EMAIL_DOMAINS)}".lower()
        # Phone and postal code are optional in the till: some customers never gave them.
        phone = (
            f"+{rng.randint(10, 99)}-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}" if rng.random() < 0.85 else None
        )
        postal = f"{postal_prefix}{rng.randint(10, 99)}" if rng.random() < 0.9 else None
        rows.append((customer_id, first, last, email, phone, postal, city, country, rng.random() < OPT_IN_SHARE))
    return rows


def write_customers(root: Path) -> Path:
    db = root / "warehouse" / "ordering.duckdb"
    db.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS till")
        con.execute(
            "CREATE OR REPLACE TABLE till.customers (customer_id INTEGER, first_name VARCHAR, last_name VARCHAR, "
            "email_address VARCHAR, phone_number VARCHAR, postal_zip_code VARCHAR, city VARCHAR, country VARCHAR, "
            "marketing_opt_in BOOLEAN)"
        )
        con.executemany("INSERT INTO till.customers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", customer_rows())
    finally:
        con.close()
    return db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[2], help="mesh root (default: this repository)"
    )
    args = parser.parse_args(argv)
    print(f"wrote till.customers into {write_customers(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
