"""catalog/products on a mini-mesh in a temporary root; needs no built warehouse (AD-016).

Each test copies the product and its upstream contract into tmp_path, writes the recipe book and the published
ingredients by hand, runs the product once on good data, then breaks `recipe_book.cookie_names` in a way the
sample data never does and checks that the run stops and `products_v2.product_names` keeps its rows.
"""

import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import duckdb
import pytest

MESH = Path(__file__).resolve().parents[2]
PRODUCT = Path("catalog/products")
UPSTREAM_CONTRACT = Path("catalog/ingredients/contracts/ingredients.v1.odcs.yaml")
JAN, RENAME = date(2026, 1, 1), date(2026, 9, 15)
NAMES = [
    # name, cookie_code, valid_from, valid_to
    ("Alpha", "ck-001", JAN, None),
    ("Beta", "ck-005", RENAME, None),
    ("Old Beta", "ck-005", JAN, RENAME),
]


@pytest.fixture
def root(tmp_path: Path) -> Path:
    shutil.copytree(MESH / PRODUCT, tmp_path / PRODUCT, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / UPSTREAM_CONTRACT).parent.mkdir(parents=True)
    shutil.copy(MESH / UPSTREAM_CONTRACT, tmp_path / UPSTREAM_CONTRACT)
    (tmp_path / "warehouse").mkdir()
    with duckdb.connect(str(tmp_path / "warehouse" / "catalog.duckdb")) as con:
        con.execute("CREATE SCHEMA ingredients")
        con.execute(
            "CREATE TABLE ingredients.ingredient_sources (supplier_id INTEGER, ingredient_name VARCHAR, "
            "supplier_name VARCHAR, origin_continent VARCHAR, origin_city VARCHAR, is_approved BOOLEAN)"
        )
        con.execute(
            "INSERT INTO ingredients.ingredient_sources VALUES (1, 'flour', 'Mill One', 'Europe', 'Lyon', true)"
        )
        con.execute("CREATE SCHEMA recipe_book")
        con.execute("CREATE TABLE recipe_book.cookies (code VARCHAR, name VARCHAR, price_usd DECIMAL(10,2))")
        con.execute("INSERT INTO recipe_book.cookies VALUES ('ck-001', 'Alpha', 1.50), ('ck-005', 'Beta', 2.00)")
        con.execute("CREATE TABLE recipe_book.recipe_lines (cookie_code VARCHAR, ingredient_name VARCHAR)")
        con.execute("INSERT INTO recipe_book.recipe_lines VALUES ('ck-001', 'flour'), ('ck-005', 'flour')")
        con.execute(
            "CREATE TABLE recipe_book.cookie_names (name VARCHAR, cookie_code VARCHAR, valid_from DATE, valid_to DATE)"
        )
        con.executemany("INSERT INTO recipe_book.cookie_names VALUES (?, ?, ?, ?)", NAMES)
    return tmp_path


def _run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(root / PRODUCT / "run.py")], cwd=root, capture_output=True, text=True)


def _sql(root: Path, sql: str) -> list[tuple]:
    with duckdb.connect(str(root / "warehouse" / "catalog.duckdb"), read_only=True) as con:
        return con.sql(sql).fetchall()


def _execute(root: Path, sql: str) -> None:
    with duckdb.connect(str(root / "warehouse" / "catalog.duckdb")) as con:
        con.execute(sql)


def _product_names(root: Path) -> list[tuple]:
    return _sql(root, "SELECT product_name, product_id, valid_from, valid_to FROM products_v2.product_names ORDER BY 1")


def _published_first(root: Path) -> list[tuple]:
    first = _run(root)
    assert first.returncode == 0, first.stderr
    published = _product_names(root)
    assert published == sorted(NAMES)
    return published


def test_a_name_listed_twice_fails_the_run_naming_it_and_keeps_product_names(root):
    before = _published_first(root)
    _execute(root, "UPDATE recipe_book.cookie_names SET name = 'Old Beta' WHERE name = 'Alpha'")  # ck-001 too

    result = _run(root)

    assert result.returncode == 1
    assert "broke unique" in result.stderr
    assert "product_name" in result.stderr and "Old Beta" in result.stderr
    assert "Traceback" not in result.stderr
    assert _product_names(root) == before


def test_a_malformed_product_id_is_quarantined_and_trips_the_zero_threshold(root):
    before = _published_first(root)
    _execute(root, "INSERT INTO recipe_book.cookie_names VALUES ('Pie', 'ck-5', DATE '2026-01-01', NULL)")

    result = _run(root)

    assert result.returncode == 1
    assert "quarantine threshold" in result.stderr
    assert _product_names(root) == before  # neither `Pie` nor anything else of the failed run
    # the first run quarantined nothing, so every row is the failed run's
    quarantined = _sql(root, "SELECT rule, payload FROM ops.products_v2__product_names__quarantine")
    assert len(quarantined) == 1
    rule, payload = quarantined[0]
    assert rule == "product_id pattern"
    assert json.loads(payload) == {
        "product_name": "Pie",
        "product_id": "ck-5",
        "valid_from": "2026-01-01",
        "valid_to": None,
    }
