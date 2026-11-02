"""BH-08: the recipe book generator, run against a tmp_path mesh root (integration)."""

import csv
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

PRODUCTS = Path(__file__).resolve().parents[1] / "products" / "generate_sample.py"
INGREDIENTS = Path(__file__).resolve().parents[1] / "ingredients" / "generate_sample.py"
COOKIES = {
    "ck-001": "Golden Gate Ginger",
    "ck-002": "Outback Oatmeal",
    "ck-003": "Austin Almond Biscotti",
    "ck-004": "Tokyo Tidbits",
    "ck-005": "Pearly Pies",
    "ck-006": "Orchard Oasis",
}


def generate(root: Path) -> Path:
    subprocess.run([sys.executable, str(PRODUCTS), "--root", str(root)], check=True, capture_output=True, text=True)
    return root / "warehouse" / "catalog.duckdb"


def rows(db: Path, sql: str) -> list[tuple]:
    con = duckdb.connect(str(db), read_only=True)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


@pytest.fixture
def db(tmp_path) -> Path:
    return generate(tmp_path)


def test_the_six_bakehouse_cookies_are_in_the_recipe_book(db):
    cookies = rows(db, "SELECT code, name FROM recipe_book.cookies ORDER BY code")
    assert cookies == sorted(COOKIES.items())


def test_every_cookie_has_a_positive_usd_price_and_a_recipe(db):
    prices = rows(db, "SELECT code, price_usd FROM recipe_book.cookies")
    assert len(prices) == 6 and all(p > 0 and p == p.quantize(Decimal("0.01")) for _, p in prices)
    with_lines = {c for (c,) in rows(db, "SELECT DISTINCT cookie_code FROM recipe_book.recipe_lines")}
    assert with_lines == set(COOKIES)  # no line for an unknown cookie, no cookie without a recipe
    lines = rows(db, "SELECT cookie_code, ingredient_name FROM recipe_book.recipe_lines")
    assert len(set(lines)) == len(lines)


def test_tokyo_tidbits_recipe_includes_matcha(db):
    tokyo = [
        i for (i,) in rows(db, "SELECT ingredient_name FROM recipe_book.recipe_lines WHERE cookie_code = 'ck-004'")
    ]
    assert "matcha" in tokyo


def test_every_recipe_ingredient_exists_in_the_supplier_feed(tmp_path, db):
    subprocess.run(
        [sys.executable, str(INGREDIENTS), "--root", str(tmp_path)], check=True, capture_output=True, text=True
    )
    with (tmp_path / "external" / "supplier" / "ingredients_feed.csv").open(newline="") as f:
        offered = {r["INGREDIENT"].strip().lower() for r in csv.DictReader(f) if r["INGREDIENT"].strip()}
    used = {i for (i,) in rows(db, "SELECT DISTINCT ingredient_name FROM recipe_book.recipe_lines")}
    assert used <= offered


def test_a_rerun_over_an_existing_recipe_book_yields_identical_rows(tmp_path):
    query = "SELECT * FROM recipe_book.{} ORDER BY ALL"
    first = [rows(generate(tmp_path), query.format(t)) for t in ("cookies", "recipe_lines", "cookie_names")]
    second = [rows(generate(tmp_path), query.format(t)) for t in ("cookies", "recipe_lines", "cookie_names")]
    assert first == second
    assert len(second[0]) == 6


def test_it_leaves_the_other_schemas_of_the_domain_database_alone(tmp_path):
    db = tmp_path / "warehouse" / "catalog.duckdb"
    db.parent.mkdir(parents=True)
    con = duckdb.connect(str(db))
    con.execute("CREATE SCHEMA ingredients; CREATE TABLE ingredients.ingredient_sources AS SELECT 1 AS supplier_id")
    con.close()
    generate(tmp_path)
    assert rows(db, "SELECT supplier_id FROM ingredients.ingredient_sources") == [(1,)]


def test_the_recipe_book_lists_seven_cookie_names_with_pecan_pies_retired_on_2026_09_15(db):
    jan, rename = date(2026, 1, 1), date(2026, 9, 15)
    names = rows(db, "SELECT name, cookie_code, valid_from, valid_to FROM recipe_book.cookie_names ORDER BY name")
    expected = sorted([(name, code, jan, None) for code, name in COOKIES.items() if code != "ck-005"])
    expected += [("Pearly Pies", "ck-005", rename, None), ("Pecan Pies", "ck-005", jan, rename)]
    assert names == sorted(expected)
