"""BH-09 e2e: catalog/products on the real mesh. Run `task sample run` first (shared warehouse, not parallel-safe).

Expectations come from the spec (BH-08/BH-09) and are computed here in Python from the recipe book and the
published ingredients, not from the transform SQL.
"""

from decimal import Decimal
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
CATALOG_DB = ROOT / "warehouse" / "catalog.duckdb"
NAMES = {
    "ck-001": "Golden Gate Ginger",
    "ck-002": "Outback Oatmeal",
    "ck-003": "Austin Almond Biscotti",
    "ck-004": "Tokyo Tidbits",
    "ck-005": "Pearly Pies",
    "ck-006": "Orchard Oasis",
}


def query(sql: str, *params) -> list[tuple]:
    con = duckdb.connect(str(CATALOG_DB), read_only=True)
    try:
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


def recipe_lines() -> set[tuple[str, str]]:
    return set(query("SELECT cookie_code, ingredient_name FROM recipe_book.recipe_lines"))


def test_v2_products_holds_the_six_cookies_priced_in_integer_cents():
    rows = query("SELECT product_id, product_name, unit_price_cents FROM products_v2.products ORDER BY product_id")
    assert [(r[0], r[1]) for r in rows] == sorted(NAMES.items())
    prices = {code: price for code, price in query("SELECT code, price_usd FROM recipe_book.cookies")}
    assert {r[0]: r[2] for r in rows} == {code: int(price * Decimal(100)) for code, price in prices.items()}
    assert all(cents >= 1 for _, _, cents in rows)
    types = dict(query("SELECT column_name, column_type FROM (DESCRIBE products_v2.products)"))
    assert "unit_price" not in types and types["unit_price_cents"] in {"BIGINT", "INTEGER"}


def test_only_tokyo_tidbits_is_unavailable_derived_from_ingredients_and_recipes():
    approved = {name for (name,) in query("SELECT ingredient_name FROM ingredients.ingredient_sources WHERE is_approved")}
    expected = {code: True for code in NAMES}
    for code, ingredient in recipe_lines():
        if ingredient not in approved:
            expected[code] = False
    published = dict(query("SELECT product_id, is_available FROM products_v2.products"))
    assert published == expected
    assert [NAMES[code] for code, ok in published.items() if not ok] == ["Tokyo Tidbits"]


def test_recipe_lines_match_the_recipe_book():
    published = set(query("SELECT product_id, ingredient_name FROM products_v2.recipe_lines"))
    assert published == recipe_lines()
    assert len(query("SELECT * FROM products_v2.recipe_lines")) == len(published)  # one row per line, no duplicates


def test_the_run_published_both_v2_ports_with_nothing_quarantined():
    runs = query(
        "SELECT port, contract_version, input_rows, published_rows, quarantined_rows FROM ops.runs "
        "WHERE product = 'products' AND status = 'published' AND contract_version = '2.0.0' "
        "AND finished_at = (SELECT max(finished_at) FROM ops.runs WHERE product = 'products' AND status = 'published') "
        "ORDER BY port"
    )
    assert runs == [
        ("products_v2.products", "2.0.0", 6, 6, 0),
        ("products_v2.recipe_lines", "2.0.0", len(recipe_lines()), len(recipe_lines()), 0),
    ]
