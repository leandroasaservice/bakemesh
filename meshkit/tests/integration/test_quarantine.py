"""Quarantine envelope in a real DuckDB file: MK-08 (envelope, one audit_ts per run), MK-24 (PII hashed)."""

import hashlib
import json
from datetime import datetime

import duckdb
import pytest
from meshkit.quarantine import append
from meshkit.records import RunContext
from open_data_contract_standard.model import SchemaObject

TABLE = "products_v2__products__quarantine"
RUN = RunContext(
    run_id="abc123", audit_ts=datetime(2026, 10, 25, 12, 0, 0), started_at=datetime(2026, 10, 25, 11, 59, 0)
)

COLUMNS = SchemaObject.model_validate(
    {
        "name": "products",
        "properties": [
            {"name": "product_id", "logicalType": "integer"},
            {"name": "unit_price", "logicalType": "number"},
            {
                "name": "email",
                "logicalType": "string",
                "customProperties": [{"property": "pii", "value": True}],
            },
        ],
    }
).properties


@pytest.fixture
def con(tmp_path):
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    con.execute(
        "CREATE TEMP TABLE flagged (product_id INTEGER, unit_price DOUBLE, email VARCHAR, _rule VARCHAR, _reason VARCHAR)"
    )
    yield con
    con.close()


def flag(con, *rows):
    con.executemany("INSERT INTO flagged VALUES (?, ?, ?, ?, ?)", list(rows))


def test_table_is_created_on_first_use_with_the_five_envelope_columns(con):
    flag(con, (1, -1.0, "a@x.io", "unit_price >=", "unit_price must be >= 0"))
    append(con, TABLE, "flagged", COLUMNS, RUN)
    cols = con.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'ops' AND table_name = ? ORDER BY ordinal_position",
        [TABLE],
    ).fetchall()
    assert cols == [
        ("run_id", "VARCHAR"),
        ("audit_ts", "TIMESTAMP"),
        ("rule", "VARCHAR"),
        ("reason", "VARCHAR"),
        ("payload", "JSON"),
    ]


def test_envelope_holds_run_id_audit_ts_first_violated_rule_and_reason(con):
    flag(con, (1, -1.0, "a@x.io", "unit_price >=", "unit_price must be >= 0"))
    append(con, TABLE, "flagged", COLUMNS, RUN)
    assert con.execute(f'SELECT run_id, audit_ts, rule, reason FROM ops."{TABLE}"').fetchall() == [
        ("abc123", datetime(2026, 10, 25, 12, 0, 0), "unit_price >=", "unit_price must be >= 0")
    ]


def test_every_row_of_a_run_carries_the_same_audit_ts_across_appends(con):
    flag(con, (1, -1.0, "a@x.io", "unit_price >=", "r"), (2, None, "b@x.io", "unit_price >=", "r"))
    append(con, TABLE, "flagged", COLUMNS, RUN)
    append(con, TABLE, "flagged", COLUMNS, RUN)
    stamps = con.execute(f'SELECT DISTINCT audit_ts FROM ops."{TABLE}"').fetchall()
    assert stamps == [(datetime(2026, 10, 25, 12, 0, 0),)]
    assert con.execute(f'SELECT count(*) FROM ops."{TABLE}"').fetchone() == (4,)  # append-only ledger


def test_only_flagged_rows_are_appended_and_their_count_returned(con):
    flag(
        con,
        (1, 5.0, "a@x.io", None, None),
        (2, -1.0, "b@x.io", "unit_price >=", "r"),
        (3, -2.0, "c@x.io", "unit_price >=", "r"),
    )
    assert append(con, TABLE, "flagged", COLUMNS, RUN) == 2
    ids = con.execute(f"SELECT payload->>'$.product_id' FROM ops.\"{TABLE}\" ORDER BY 1").fetchall()
    assert ids == [("2",), ("3",)]


def test_payload_is_json_with_every_contract_column_and_no_envelope_columns(con):
    flag(con, (7, -1.5, "a@x.io", "unit_price >=", "r"))
    append(con, TABLE, "flagged", COLUMNS, RUN)
    (raw,) = con.execute(f'SELECT payload::VARCHAR FROM ops."{TABLE}"').fetchone()
    payload = json.loads(raw)
    assert set(payload) == {"product_id", "unit_price", "email"}
    assert (payload["product_id"], payload["unit_price"]) == (7, -1.5)


def test_pii_value_is_replaced_by_its_sha256_hex_digest(con):
    flag(con, (1, -1.0, "ana@x.io", "unit_price >=", "r"))
    append(con, TABLE, "flagged", COLUMNS, RUN)
    (digest,) = con.execute(f"SELECT payload->>'$.email' FROM ops.\"{TABLE}\"").fetchone()
    assert len(digest) == 64
    assert digest == hashlib.sha256(b"ana@x.io").hexdigest()
    assert "ana@x.io" not in con.execute(f'SELECT payload::VARCHAR FROM ops."{TABLE}"').fetchone()[0]


def test_null_pii_value_stays_null(con):
    flag(con, (1, -1.0, None, "unit_price >=", "r"))
    append(con, TABLE, "flagged", COLUMNS, RUN)
    assert con.execute(f"SELECT payload->>'$.email' FROM ops.\"{TABLE}\"").fetchone() == (None,)
    (raw,) = con.execute(f'SELECT payload::VARCHAR FROM ops."{TABLE}"').fetchone()
    assert json.loads(raw)["email"] is None


def test_no_flagged_rows_appends_nothing_but_still_creates_the_table(con):
    flag(con, (1, 5.0, "a@x.io", None, None))
    assert append(con, TABLE, "flagged", COLUMNS, RUN) == 0
    assert con.execute(f'SELECT count(*) FROM ops."{TABLE}"').fetchone() == (0,)
