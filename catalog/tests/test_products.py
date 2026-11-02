"""BH-09 e2e: catalog/products on the real mesh. Run `task sample run` first (shared warehouse, not parallel-safe).

Expectations come from the spec (BH-08/BH-09, AD-007) and are computed here in Python from the recipe book and the
published ingredients, not from the transform SQL.
"""

import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "catalog" / "products" / "contracts"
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
    approved = {
        name for (name,) in query("SELECT ingredient_name FROM ingredients.ingredient_sources WHERE is_approved")
    }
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


def test_the_run_published_the_three_v2_ports_with_nothing_quarantined():
    runs = query(
        "SELECT port, contract_version, input_rows, published_rows, quarantined_rows FROM ops.runs "
        "WHERE product = 'products' AND status = 'published' AND contract_version = '2.1.0' "
        "AND finished_at = (SELECT max(finished_at) FROM ops.runs WHERE product = 'products' AND status = 'published') "
        "ORDER BY port"
    )
    assert runs == [
        ("products_v2.product_names", "2.1.0", 7, 7, 0),
        ("products_v2.products", "2.1.0", 6, 6, 0),
        ("products_v2.recipe_lines", "2.1.0", len(recipe_lines()), len(recipe_lines()), 0),
    ]


# --- product_names: every name a cookie has been sold under (AD-016) ------------------------------


def test_product_names_holds_the_six_menu_names_and_pecan_pies_retired_on_2026_09_15():
    jan, rename = date(2026, 1, 1), date(2026, 9, 15)
    expected = [
        ("Austin Almond Biscotti", "ck-003", jan, None),
        ("Golden Gate Ginger", "ck-001", jan, None),
        ("Orchard Oasis", "ck-006", jan, None),
        ("Outback Oatmeal", "ck-002", jan, None),
        ("Pearly Pies", "ck-005", rename, None),
        ("Pecan Pies", "ck-005", jan, rename),
        ("Tokyo Tidbits", "ck-004", jan, None),
    ]
    published = query("SELECT product_name, product_id, valid_from, valid_to FROM products_v2.product_names ORDER BY 1")
    assert published == expected
    # every current menu name is a name in use, and the menu's ids are the ones named
    in_use = {name: code for name, code, _, valid_to in published if valid_to is None}
    assert in_use == {name: code for code, name in NAMES.items()}


# --- v1, deprecated and kept published beside v2 (BH-09, AD-007) ---------------------------------


def test_v1_and_v2_hold_the_same_six_product_ids():
    v1 = [r[0] for r in query("SELECT product_id FROM products.products ORDER BY product_id")]
    v2 = [r[0] for r in query("SELECT product_id FROM products_v2.products ORDER BY product_id")]
    assert v1 == v2 == sorted(NAMES)


def test_v1_unit_price_times_one_hundred_is_v2_unit_price_cents():
    rows = query(
        "SELECT v1.product_id, v1.unit_price, v2.unit_price_cents FROM products.products v1 "
        "JOIN products_v2.products v2 USING (product_id) ORDER BY 1"
    )
    assert len(rows) == 6
    for _, price, cents in rows:
        assert price * 100 == cents
    types = dict(query("SELECT column_name, column_type FROM (DESCRIBE products.products)"))
    assert types["unit_price"].startswith("DECIMAL") and "unit_price_cents" not in types


def test_v1_objects_otherwise_equal_v2s():
    assert query("SELECT product_id, product_name, is_available FROM products.products ORDER BY 1") == query(
        "SELECT product_id, product_name, is_available FROM products_v2.products ORDER BY 1"
    )
    assert set(query("SELECT product_id, ingredient_name FROM products.recipe_lines")) == recipe_lines()
    assert set(query("SELECT product_id, ingredient_name FROM products_v2.recipe_lines")) == recipe_lines()


def test_one_run_published_both_contracts():
    latest = query(
        "SELECT run_id FROM ops.runs WHERE product = 'products' AND status = 'published' ORDER BY finished_at DESC LIMIT 1"
    )[0][0]
    ports = query("SELECT port, contract_version FROM ops.runs WHERE run_id = ? ORDER BY port", latest)
    assert ports == [
        ("products.products", "1.0.0"),
        ("products.recipe_lines", "1.0.0"),
        ("products_v2.product_names", "2.1.0"),
        ("products_v2.products", "2.1.0"),
        ("products_v2.recipe_lines", "2.1.0"),
    ]


def test_the_v2_contract_declares_the_product_id_pattern_and_the_price_minimum_the_spec_states():
    v2 = yaml.safe_load((CONTRACTS / "products.v2.odcs.yaml").read_text())
    products = next(o for o in v2["schema"] if o["name"] == "products")
    options = {p["name"]: p.get("logicalTypeOptions", {}) for p in products["properties"]}
    assert options["product_id"]["pattern"] == "^ck-[0-9]{3}$"
    pattern = re.compile(options["product_id"]["pattern"])
    assert [bool(pattern.search(s)) for s in ("ck-001", "ck-999", "ck-1", "ck-0001", "xck-001", "ck-abc", "")] == [
        True,
        True,
        False,
        False,
        False,
        False,
        False,
    ]
    assert options["unit_price_cents"]["minimum"] == 1


def test_v1_is_deprecated_and_names_v2_as_its_successor():
    v1 = yaml.safe_load((CONTRACTS / "products.v1.odcs.yaml").read_text())
    v2 = yaml.safe_load((CONTRACTS / "products.v2.odcs.yaml").read_text())
    assert (v1["id"], v1["version"], v1["status"]) == ("catalog.products", "1.0.0", "deprecated")
    assert (v2["id"], v2["version"], v2["status"]) == ("catalog.products", "2.1.0", "active")
    custom = {p["property"]: p["value"] for p in v1["customProperties"]}
    assert (ROOT / custom["superseded_by"]).resolve() == (CONTRACTS / "products.v2.odcs.yaml").resolve()


def test_the_v2_contract_is_2_1_0_and_declares_product_names_as_door_1():
    v2 = yaml.safe_load((CONTRACTS / "products.v2.odcs.yaml").read_text())
    assert v2["version"] == "2.1.0"
    assert [o["name"] for o in v2["schema"]] == ["products", "recipe_lines", "product_names"]
    names = next(o for o in v2["schema"] if o["name"] == "product_names")
    assert names["physicalName"] == "product_names"
    props = {p["name"]: p for p in names["properties"]}
    assert list(props) == ["product_name", "product_id", "valid_from", "valid_to"]
    shape = {
        name: (
            p["logicalType"],
            p.get("primaryKey", False),
            p.get("required", False),
            p.get("unique", False),
            p["classification"],
            p.get("logicalTypeOptions", {}).get("pattern"),
        )
        for name, p in props.items()
    }
    assert shape == {
        "product_name": ("string", True, True, True, "public", None),
        "product_id": ("string", False, True, False, "public", "^ck-[0-9]{3}$"),
        "valid_from": ("date", False, True, False, "public", None),
        "valid_to": ("date", False, False, False, "public", None),
    }
    assert all(p["description"].strip() for p in props.values())
