"""BH-06: the supplier's feed generator, run against a tmp_path mesh root (integration)."""

import csv
import subprocess
import sys
from pathlib import Path

import pytest

GENERATOR = Path(__file__).resolve().parents[1] / "ingredients" / "generate_sample.py"
SUPPLIER_HEADER = [
    "SUPPLIER_ID", "SUPPLIER_NAME", "INGREDIENT", "CONTINENT", "CITY", "DISTRICT", "SIZE", "LONGITUDE", "LATITUDE", "APPROVED",
]  # fmt: skip
CONTINENTS = {"Africa", "Asia", "Europe", "North America", "South America", "Oceania"}
THIRTEEN = {
    "flour", "butter", "sugar", "eggs", "ginger", "molasses", "oats", "raisins", "almonds", "matcha", "pecans", "apples", "cinnamon",
}  # fmt: skip


def generate(root: Path, *flags: str) -> Path:
    subprocess.run(
        [sys.executable, str(GENERATOR), "--root", str(root), *flags], check=True, capture_output=True, text=True
    )
    return root / "external" / "supplier" / "ingredients_feed.csv"


def read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames), list(reader)


@pytest.fixture
def feed(tmp_path) -> Path:
    return generate(tmp_path)


def test_the_feed_has_thirty_rows_in_the_suppliers_vocabulary(feed):
    header, rows = read(feed)
    assert header == SUPPLIER_HEADER
    assert len(rows) == 30


def test_exactly_three_rows_are_planted_bad_one_of_each_kind(feed):
    _, rows = read(feed)
    null_ingredient = [r for r in rows if not r["INGREDIENT"].strip()]
    bad_latitude = [r for r in rows if r["LATITUDE"] and not -90 <= float(r["LATITUDE"]) <= 90]
    bad_continent = [r for r in rows if r["CONTINENT"] not in CONTINENTS]
    assert len(null_ingredient) == 1
    assert [r["LATITUDE"] for r in bad_latitude] == ["123.4"]
    assert [r["CONTINENT"] for r in bad_continent] == ["Atlantis"]
    # three different rows, so the baseline quarantine holds exactly three
    bad = {id(r) for r in null_ingredient + bad_latitude + bad_continent}
    assert len(bad) == 3


def test_every_other_row_would_pass_the_acl_rules(feed):
    """The 27 good rows are complete: a null SIZE, LONGITUDE or LATITUDE would be quarantined too (MK-09)."""
    _, rows = read(feed)
    good = [r for r in rows if r["INGREDIENT"].strip() and r["CONTINENT"] in CONTINENTS and float(r["LATITUDE"]) <= 90]
    assert len(good) == 27
    for r in good:
        assert r["SUPPLIER_ID"].isdigit() and r["SUPPLIER_NAME"]
        assert r["SIZE"] in {"S", "M", "L", "XL"}
        assert -180 <= float(r["LONGITUDE"]) <= 180 and -90 <= float(r["LATITUDE"]) <= 90
        assert r["APPROVED"] in {"Y", "N"}
    keys = [(r["SUPPLIER_ID"], r["INGREDIENT"].strip().lower()) for r in good]
    assert len(set(keys)) == 27  # the published primary key (supplier_id, ingredient_name) stays unique


def test_thirteen_ingredients_across_twelve_suppliers(feed):
    _, rows = read(feed)
    assert {r["INGREDIENT"].strip().lower() for r in rows if r["INGREDIENT"].strip()} == THIRTEEN
    assert len({r["SUPPLIER_ID"] for r in rows}) == 12


def test_matchas_only_supplier_is_not_approved(feed):
    _, rows = read(feed)
    matcha = [r for r in rows if r["INGREDIENT"].strip().lower() == "matcha"]
    assert [r["APPROVED"] for r in matcha] == ["N"]


def test_every_other_ingredient_has_an_approved_supplier_among_the_good_rows(feed):
    _, rows = read(feed)
    approved = {
        r["INGREDIENT"].strip().lower()
        for r in rows
        if r["INGREDIENT"].strip()
        and r["CONTINENT"] in CONTINENTS
        and float(r["LATITUDE"]) <= 90
        and r["APPROVED"] == "Y"
    }
    assert approved == THIRTEEN - {"matcha"}


def test_a_rerun_writes_identical_bytes(tmp_path):
    first = generate(tmp_path).read_bytes()
    assert generate(tmp_path).read_bytes() == first
    assert generate(tmp_path / "elsewhere").read_bytes() == first


def test_the_rename_column_scenario_renames_ingredient_and_changes_nothing_else(tmp_path):
    baseline_header, baseline_rows = read(generate(tmp_path / "base"))
    header, rows = read(generate(tmp_path / "renamed", "--scenario", "rename-column"))
    assert "INGREDIENT_NAME" in header and "INGREDIENT" not in header
    assert [c for c in header if c != "INGREDIENT_NAME"] == [c for c in baseline_header if c != "INGREDIENT"]
    assert [r["INGREDIENT_NAME"] for r in rows] == [r["INGREDIENT"] for r in baseline_rows]
