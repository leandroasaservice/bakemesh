"""BH-02 e2e: ordering/franchises on the real mesh. Run `task sample run` first (shared warehouse, not parallel-safe).

Expectations come from the spec (BH-01/BH-02) and from the till's own rows read in Python, not from the transform SQL.
"""

import re
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "ordering" / "franchises" / "contracts" / "franchises.v1.odcs.yaml"
ORDERING_DB = ROOT / "warehouse" / "ordering.duckdb"
COLUMNS = ["franchise_id", "franchise_name", "city", "district", "country", "size", "longitude", "latitude"]


def query(sql: str, *params) -> list[tuple]:
    con = duckdb.connect(str(ORDERING_DB), read_only=True)
    try:
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


def test_the_48_franchises_of_the_till_are_published_with_their_values():
    published = query(f"SELECT {', '.join(COLUMNS)} FROM franchises.franchises ORDER BY franchise_id")
    till = query(
        "SELECT franchise_id, name, city, district, country, size, longitude, latitude FROM till.franchises ORDER BY franchise_id"
    )
    assert len(published) == 48
    assert published == till  # same rows; only `name` is renamed to `franchise_name`


def test_published_columns_are_exactly_the_contracts_and_no_property_is_pii():
    contract = yaml.safe_load(CONTRACT.read_text())
    assert (contract["id"], contract["version"], contract["status"], contract["domain"]) == (
        "ordering.franchises", "1.0.0", "active", "ordering",
    )  # fmt: skip
    [franchises] = contract["schema"]
    assert [p["name"] for p in franchises["properties"]] == COLUMNS
    for prop in franchises["properties"]:
        flags = {c["property"]: c["value"] for c in prop.get("customProperties", [])}
        assert flags.get("pii", False) is False, f"{prop['name']} is declared pii"
        assert prop["classification"] != "restricted"
    published = [r[0] for r in query("SELECT column_name FROM (DESCRIBE franchises.franchises)")]
    assert published == COLUMNS


def test_every_size_is_s_m_l_or_xl_and_coordinates_are_on_the_globe():
    rows = query("SELECT size, longitude, latitude FROM franchises.franchises")
    assert {size for size, _, _ in rows} <= {"S", "M", "L", "XL"}
    assert all(-180 <= lon <= 180 and -90 <= lat <= 90 for _, lon, lat in rows)


def test_the_contract_declares_the_size_set_and_the_coordinate_ranges_the_spec_states():
    contract = yaml.safe_load(CONTRACT.read_text())
    [franchises] = contract["schema"]
    options = {p["name"]: p.get("logicalTypeOptions", {}) for p in franchises["properties"]}
    pattern = re.compile(options["size"]["pattern"])
    assert {s for s in ("S", "M", "L", "XL", "XS", "XXL", "s", "", "SM", "S ") if pattern.search(s)} == {
        "S",
        "M",
        "L",
        "XL",
    }
    assert (options["longitude"]["minimum"], options["longitude"]["maximum"]) == (-180, 180)
    assert (options["latitude"]["minimum"], options["latitude"]["maximum"]) == (-90, 90)


def test_the_primary_key_is_unique_and_the_run_is_logged_with_nothing_quarantined():
    ids = [i for (i,) in query("SELECT franchise_id FROM franchises.franchises")]
    assert len(ids) == len(set(ids)) == 48
    latest = query(
        "SELECT run_id FROM ops.runs WHERE product = 'franchises' AND status = 'published' ORDER BY finished_at DESC LIMIT 1"
    )[0][0]
    rows = query(
        "SELECT contract_id, contract_version, input_rows, published_rows, quarantined_rows FROM ops.runs WHERE run_id = ?",
        latest,
    )
    assert rows == [("ordering.franchises", "1.0.0", 48, 48, 0)]
