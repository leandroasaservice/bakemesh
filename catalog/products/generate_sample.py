"""Catalog's recipe book: the system of record behind the products (BH-08).

Writes the six Bakehouse cookies, their recipes and every name each has been sold under (AD-016) into the `recipe_book` schema of
warehouse/catalog.duckdb. The schema is internal to Catalog and uncontracted; only `catalog/products`
reads it. Rewriting it gives identical rows.

    uv run python catalog/products/generate_sample.py [--root PATH]
"""

import argparse
from datetime import date
from pathlib import Path

import duckdb

# (code, name, price in USD, ingredients). Every ingredient is one the supplier feed offers (BH-06).
COOKIES = [
    ("ck-001", "Golden Gate Ginger", "3.50", ["ginger", "molasses", "flour", "butter", "sugar", "eggs"]),
    ("ck-002", "Outback Oatmeal", "3.25", ["oats", "raisins", "cinnamon", "flour", "butter", "sugar"]),
    ("ck-003", "Austin Almond Biscotti", "4.00", ["almonds", "flour", "butter", "sugar", "eggs"]),
    ("ck-004", "Tokyo Tidbits", "4.50", ["matcha", "flour", "butter", "sugar", "eggs"]),
    ("ck-005", "Pearly Pies", "3.75", ["pecans", "flour", "butter", "sugar", "eggs"]),
    ("ck-006", "Orchard Oasis", "3.95", ["apples", "cinnamon", "oats", "flour", "butter", "sugar"]),
]  # fmt: skip
MENU_START = date(2026, 1, 1)
# (name, code, valid from, valid to): every name a cookie has been sold under; valid to is exclusive, None while in use.
# The tills sold ck-005 as Pecan Pies until it was renamed Pearly Pies (AD-016).
RENAMED_ON = date(2026, 9, 15)
COOKIE_NAMES = [(n, c, RENAMED_ON if c == "ck-005" else MENU_START, None) for c, n, _, _ in COOKIES] + [
    ("Pecan Pies", "ck-005", MENU_START, RENAMED_ON)
]


def write_recipe_book(root: Path) -> Path:
    db = root / "warehouse" / "catalog.duckdb"
    db.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS recipe_book")
        con.execute("CREATE OR REPLACE TABLE recipe_book.cookies (code VARCHAR, name VARCHAR, price_usd DECIMAL(10,2))")
        con.execute("CREATE OR REPLACE TABLE recipe_book.recipe_lines (cookie_code VARCHAR, ingredient_name VARCHAR)")
        con.executemany("INSERT INTO recipe_book.cookies VALUES (?, ?, ?)", [(c, n, p) for c, n, p, _ in COOKIES])
        con.executemany(
            "INSERT INTO recipe_book.recipe_lines VALUES (?, ?)",
            [(code, ingredient) for code, _, _, ingredients in COOKIES for ingredient in ingredients],
        )
        con.execute(
            "CREATE OR REPLACE TABLE recipe_book.cookie_names "
            "(name VARCHAR, cookie_code VARCHAR, valid_from DATE, valid_to DATE)"
        )
        con.executemany("INSERT INTO recipe_book.cookie_names VALUES (?, ?, ?, ?)", COOKIE_NAMES)
    finally:
        con.close()
    return db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[2], help="mesh root (default: this repository)"
    )
    args = parser.parse_args(argv)
    print(f"wrote recipe_book.* into {write_recipe_book(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
