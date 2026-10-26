"""Catalog's recipe book: the system of record behind the products (BH-08).

Writes the six Bakehouse cookies and their recipes into the `recipe_book` schema of
warehouse/catalog.duckdb. The schema is internal to Catalog and uncontracted; only `catalog/products`
reads it. Rewriting it gives identical rows.

    uv run python catalog/products/generate_sample.py [--root PATH]
"""

import argparse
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


def write_recipe_book(root: Path) -> Path:
    db = root / "warehouse" / "catalog.duckdb"
    db.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS recipe_book")
        con.execute(
            "CREATE OR REPLACE TABLE recipe_book.cookies "
            "(code VARCHAR, name VARCHAR, price_usd DECIMAL(10,2))"
        )
        con.execute(
            "CREATE OR REPLACE TABLE recipe_book.recipe_lines (cookie_code VARCHAR, ingredient_name VARCHAR)"
        )
        con.executemany("INSERT INTO recipe_book.cookies VALUES (?, ?, ?)", [(c, n, p) for c, n, p, _ in COOKIES])
        con.executemany(
            "INSERT INTO recipe_book.recipe_lines VALUES (?, ?)",
            [(code, ingredient) for code, _, _, ingredients in COOKIES for ingredient in ingredients],
        )
    finally:
        con.close()
    return db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2], help="mesh root (default: this repository)")
    args = parser.parse_args(argv)
    print(f"wrote recipe_book.* into {write_recipe_book(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
