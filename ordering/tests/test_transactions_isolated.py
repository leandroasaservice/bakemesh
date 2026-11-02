"""ordering/transactions on a mini-mesh in a temporary root; needs no built warehouse (AD-016).

Each test copies the product and Catalog's products v2 contract into tmp_path, writes the till and Catalog's
`product_names` by hand, with what the sample data never produces: a sale of a name Catalog has never listed, and
Catalog's table missing altogether. 20 known sales and 1 unknown keep the unknown one under v2's 5% threshold
(1 of 21 is 4.8%).
"""

import json
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import pytest

MESH = Path(__file__).resolve().parents[2]
PRODUCT = Path("ordering/transactions")
UPSTREAM_CONTRACT = Path("catalog/products/contracts/products.v2.odcs.yaml")
NAMES = [
    # product_name, product_id, valid_from, valid_to
    ("Alpha", "ck-001", date(2026, 1, 1), None),
    ("Beta", "ck-005", date(2026, 9, 15), None),
    ("Pecan Pies", "ck-005", date(2026, 1, 1), date(2026, 9, 15)),
]
KNOWN = ["Alpha"] * 10 + ["Beta"] * 5 + ["Pecan Pies"] * 5
UNKNOWN_ID = 21  # the one sale of Seoul Sesame


@pytest.fixture
def root(tmp_path: Path) -> Path:
    shutil.copytree(MESH / PRODUCT, tmp_path / PRODUCT, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / UPSTREAM_CONTRACT).parent.mkdir(parents=True)
    shutil.copy(MESH / UPSTREAM_CONTRACT, tmp_path / UPSTREAM_CONTRACT)
    (tmp_path / "warehouse").mkdir()
    with duckdb.connect(str(tmp_path / "warehouse" / "catalog.duckdb")) as con:
        con.execute("CREATE SCHEMA products_v2")
        con.execute(
            "CREATE TABLE products_v2.product_names (product_name VARCHAR, product_id VARCHAR, valid_from DATE, "
            "valid_to DATE)"
        )
        con.executemany("INSERT INTO products_v2.product_names VALUES (?, ?, ?, ?)", NAMES)
    with duckdb.connect(str(tmp_path / "warehouse" / "ordering.duckdb")) as con:
        con.execute("CREATE SCHEMA till")
        con.execute(
            "CREATE TABLE till.transactions (transaction_id INTEGER, customer_id INTEGER, franchise_id INTEGER, "
            "date_time TIMESTAMP, product VARCHAR, quantity INTEGER, unit_price DECIMAL(10,2), "
            "total_price DECIMAL(10,2), payment_method VARCHAR, card_number VARCHAR)"
        )
        first = datetime(2026, 9, 1, 8, 0, 0)
        sales = [*KNOWN, "Seoul Sesame"]
        con.executemany(
            "INSERT INTO till.transactions VALUES (?, 1, 1, ?, ?, 1, 2.00, 2.00, 'visa', '4111111111111111')",
            [(i, first + timedelta(hours=i), name) for i, name in enumerate(sales, start=1)],
        )
    return tmp_path


def _run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(root / PRODUCT / "run.py")], cwd=root, capture_output=True, text=True)


def _sql(root: Path, sql: str) -> list[tuple]:
    with duckdb.connect(str(root / "warehouse" / "ordering.duckdb"), read_only=True) as con:
        return con.sql(sql).fetchall()


def _published(root: Path) -> tuple[list[tuple], list[tuple]]:
    v1 = _sql(root, "SELECT transaction_id, product_name FROM transactions.transactions ORDER BY 1")
    v2 = _sql(root, "SELECT transaction_id, product_name, product_id FROM transactions_v2.transactions ORDER BY 1")
    return v1, v2


def test_an_unknown_name_is_quarantined_in_v2_on_product_id_and_published_in_v1(root):
    result = _run(root)

    assert result.returncode == 0, result.stderr
    v1, v2 = _published(root)
    assert v1 == [(i, name) for i, name in enumerate([*KNOWN, "Seoul Sesame"], start=1)]
    ids = {"Alpha": "ck-001", "Beta": "ck-005", "Pecan Pies": "ck-005"}
    assert v2 == [(i, name, ids[name]) for i, name in enumerate(KNOWN, start=1)]
    quarantined = _sql(root, "SELECT rule, payload FROM ops.transactions_v2__transactions__quarantine")
    assert [(rule, json.loads(payload)["transaction_id"]) for rule, payload in quarantined] == [
        ("product_id not_null", UNKNOWN_ID)
    ]
    assert json.loads(quarantined[0][1])["product_name"] == "Seoul Sesame"
    assert _sql(root, "SELECT count(*) FROM ops.transactions__transactions__quarantine") == [(0,)]


def test_a_missing_product_names_table_fails_the_run_before_any_transform_and_publishes_neither(root):
    first = _run(root)
    assert first.returncode == 0, first.stderr
    before = _published(root)
    with duckdb.connect(str(root / "warehouse" / "catalog.duckdb")) as con:
        con.execute("DROP TABLE products_v2.product_names")

    result = _run(root)

    assert result.returncode == 1
    assert "broke input conformance" in result.stderr
    assert "product_names" in result.stderr
    assert "Traceback" not in result.stderr
    assert _published(root) == before


def test_unknown_names_over_v2s_threshold_fail_the_run_and_keep_both_versions(root):
    # meshkit publishes a product's contracts together or not at all, so v2's breaker holds v1 back too
    first = _run(root)
    assert first.returncode == 0, first.stderr
    before = _published(root)
    with duckdb.connect(str(root / "warehouse" / "ordering.duckdb")) as con:
        con.execute("UPDATE till.transactions SET product = 'Seoul Sesame' WHERE transaction_id IN (1, 2)")  # 3 of 21

    result = _run(root)

    assert result.returncode == 1
    assert "quarantine threshold" in result.stderr and "3 of 21" in result.stderr
    assert _published(root) == before
    statuses = _sql(
        root,
        "SELECT contract_version, status FROM ops.runs "
        "WHERE run_id = (SELECT run_id FROM ops.runs ORDER BY started_at DESC LIMIT 1) ORDER BY 1",
    )
    assert statuses == [("1.0.0", "failed"), ("2.0.0", "failed")]
