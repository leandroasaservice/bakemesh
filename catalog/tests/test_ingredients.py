"""BH-07 e2e: catalog/ingredients on the real mesh. Run `task sample run` first (shared warehouse, not parallel-safe).

Expectations come from the spec (BH-06/BH-07) and from the feed CSV read in Python, not from the transform SQL.
"""

import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = ROOT / "catalog" / "ingredients"
FEED = ROOT / "external" / "supplier" / "ingredients_feed.csv"
CATALOG_DB = ROOT / "warehouse" / "catalog.duckdb"
CONTINENTS = {"Africa", "Asia", "Europe", "North America", "South America", "Oceania"}
# The supplier's literal column names (BH-06). BH-07 also publishes `supplier_id` and `supplier_name`, so the
# comparison is exact: it is the supplier's spelling that must not survive (spec-precision gap).
SUPPLIER_VOCABULARY = {
    "SUPPLIER_ID", "SUPPLIER_NAME", "INGREDIENT", "CONTINENT", "CITY", "DISTRICT", "SIZE", "LONGITUDE", "LATITUDE", "APPROVED",
}  # fmt: skip


def query(sql: str, *params) -> list[tuple]:
    con = duckdb.connect(str(CATALOG_DB), read_only=True)
    try:
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


def feed_rows() -> list[dict[str, str]]:
    with FEED.open(newline="") as f:
        return list(csv.DictReader(f))


def is_bad(row: dict[str, str]) -> bool:
    """The three ways BH-06 plants a bad row, stated from the spec."""
    return (
        not row["INGREDIENT"].strip() or not -90 <= float(row["LATITUDE"]) <= 90 or row["CONTINENT"] not in CONTINENTS
    )


@pytest.fixture(scope="module")
def latest_run() -> str:
    rows = query(
        "SELECT run_id FROM ops.runs WHERE product = 'ingredients' AND status = 'published' ORDER BY finished_at DESC LIMIT 1"
    )
    assert rows, "no published run of catalog/ingredients: run `task sample run` first"
    return rows[0][0]


def test_twenty_seven_of_the_thirty_feed_rows_are_published(latest_run):
    rows = query("SELECT supplier_id, ingredient_name FROM ingredients.ingredient_sources")
    assert len(feed_rows()) == 30
    assert len(rows) == 27
    expected = {(int(r["SUPPLIER_ID"]), r["INGREDIENT"].strip().lower()) for r in feed_rows() if not is_bad(r)}
    assert set(rows) == expected


def test_the_acl_quarantine_holds_the_three_planted_rows_with_their_rules(latest_run):
    rows = query("SELECT rule, payload FROM ops.acl__supplier_feed__quarantine WHERE run_id = ?", latest_run)
    assert len(rows) == 3
    by_rule = {rule: json.loads(payload) for rule, payload in rows}
    assert set(by_rule) == {"INGREDIENT not_null", "LATITUDE <=", "CONTINENT pattern"}
    # the payload keeps the supplier's own values, so the bad value stays inspectable
    assert by_rule["INGREDIENT not_null"]["INGREDIENT"] is None
    assert by_rule["LATITUDE <="]["LATITUDE"] == "123.4"
    assert by_rule["CONTINENT pattern"]["CONTINENT"] == "Atlantis"


def test_no_supplier_column_or_yn_code_is_published():
    columns = [r[0] for r in query("SELECT column_name FROM (DESCRIBE ingredients.ingredient_sources)")]
    assert columns == [
        "supplier_id",
        "ingredient_name",
        "supplier_name",
        "origin_continent",
        "origin_city",
        "is_approved",
    ]
    assert not set(columns) & SUPPLIER_VOCABULARY
    types = dict(query("SELECT column_name, column_type FROM (DESCRIBE ingredients.ingredient_sources)"))
    assert types["is_approved"] == "BOOLEAN"
    for column in columns:
        values = {r[0] for r in query(f'SELECT DISTINCT "{column}" FROM ingredients.ingredient_sources')}
        assert not values & {"Y", "N"}, f"{column} publishes a supplier Y/N code"


def test_is_approved_translates_the_supplier_codes_and_names_are_normalised():
    published = {
        (supplier_id, name): approved
        for supplier_id, name, approved in query(
            "SELECT supplier_id, ingredient_name, is_approved FROM ingredients.ingredient_sources"
        )
    }
    expected = {
        (int(r["SUPPLIER_ID"]), r["INGREDIENT"].strip().lower()): r["APPROVED"] == "Y"
        for r in feed_rows()
        if not is_bad(r)
    }
    assert published == expected
    assert all(name == name.strip() and name == name.lower() for _, name in published)
    assert [a for (_, n), a in published.items() if n == "matcha"] == [False]


def test_the_run_is_logged_as_published_with_27_rows(latest_run):
    rows = query(
        "SELECT contract_id, contract_version, input_rows, published_rows, quarantined_rows FROM ops.runs WHERE run_id = ?",
        latest_run,
    )
    assert rows == [("catalog.ingredients", "1.0.0", 27, 27, 0)]


def test_a_missing_feed_fails_naming_the_csv_not_with_a_stack_trace(tmp_path):
    """Edge case: `run` before `sample`. Runs the product from a copy in an empty mesh so the real warehouse is untouched."""
    product = tmp_path / "catalog" / "ingredients"
    shutil.copytree(PRODUCT, product, ignore=shutil.ignore_patterns("__pycache__", "generate_sample.py"))
    proc = subprocess.run([sys.executable, str(product / "run.py")], capture_output=True, text=True)
    assert proc.returncode == 1
    assert "ingredients_feed.csv" in proc.stderr
    assert "Traceback" not in proc.stderr
