"""BH-01 (franchises): the till franchise generator, run against a tmp_path mesh root (integration)."""

import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

GENERATOR = Path(__file__).resolve().parents[1] / "franchises" / "generate_sample.py"


def generate(root: Path) -> Path:
    subprocess.run([sys.executable, str(GENERATOR), "--root", str(root)], check=True, capture_output=True, text=True)
    return root / "warehouse" / "ordering.duckdb"


def rows(db: Path, sql: str) -> list[tuple]:
    con = duckdb.connect(str(db), read_only=True)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


@pytest.fixture
def db(tmp_path) -> Path:
    return generate(tmp_path)


def test_there_are_48_franchises_with_distinct_ids_and_names(db):
    ids = [i for (i,) in rows(db, "SELECT franchise_id FROM till.franchises")]
    names = [n for (n,) in rows(db, "SELECT name FROM till.franchises")]
    assert len(ids) == 48 and len(set(ids)) == 48
    assert len(set(names)) == 48 and all(names)


def test_every_size_is_one_of_s_m_l_xl_and_all_four_are_used(db):
    sizes = {s for (s,) in rows(db, "SELECT size FROM till.franchises")}
    assert sizes == {"S", "M", "L", "XL"}


def test_coordinates_are_on_the_globe(db):
    bad = rows(
        db,
        "SELECT franchise_id FROM till.franchises WHERE longitude NOT BETWEEN -180 AND 180 OR latitude NOT BETWEEN -90 AND 90",
    )
    assert bad == []


def test_a_rerun_over_an_existing_till_yields_identical_rows(tmp_path):
    query = "SELECT * FROM till.franchises ORDER BY ALL"
    first = rows(generate(tmp_path), query)
    second = rows(generate(tmp_path), query)
    assert first == second
    assert len(second) == 48


def test_it_leaves_the_other_tables_of_the_till_alone(tmp_path):
    db = tmp_path / "warehouse" / "ordering.duckdb"
    db.parent.mkdir(parents=True)
    con = duckdb.connect(str(db))
    con.execute("CREATE SCHEMA till; CREATE TABLE till.customers AS SELECT 1 AS customer_id")
    con.close()
    generate(tmp_path)
    assert rows(db, "SELECT customer_id FROM till.customers") == [(1,)]
