"""AD-016 e2e: ordering/transactions v2 on the real mesh. Run `task sample run` first (shared warehouse, not parallel-safe).

v2 is v1 plus Catalog's `product_id` for each sale, looked up by the till's name in `products_v2.product_names`.
Expectations come from the plan (`.specs/features/cookie-identity/plan.md`) and are recomputed here in Python from the
till, from v1 and from Catalog's published names, not from the transform SQL.
"""

import json
import re
from datetime import datetime
from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "ordering" / "transactions" / "contracts"
ORDERING_DB = ROOT / "warehouse" / "ordering.duckdb"
CATALOG_DB = ROOT / "warehouse" / "catalog.duckdb"
PLANTED = {100, 1500, 2900}
V1_COLUMNS = [
    "transaction_id", "customer_id", "franchise_id", "transacted_at", "product_name", "quantity", "unit_price",
    "total_price", "payment_method", "card_last4",
]  # fmt: skip
ID = re.compile(r"^ck-[0-9]{3}$")


def query(db: Path, sql: str, *params) -> list[tuple]:
    con = duckdb.connect(str(db), read_only=True)
    try:
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


@pytest.fixture(scope="module")
def latest_run() -> str:
    rows = query(
        ORDERING_DB,
        "SELECT run_id FROM ops.runs WHERE product = 'transactions' AND status = 'published' "
        "ORDER BY finished_at DESC LIMIT 1",
    )
    assert rows, "no published run of ordering/transactions: run `task sample run` first"
    return rows[0][0]


@pytest.fixture(scope="module")
def v2() -> dict[int, dict]:
    con = duckdb.connect(str(ORDERING_DB), read_only=True)
    try:
        cur = con.execute("SELECT * FROM transactions_v2.transactions")
        names = [d[0] for d in cur.description]
        return {r[0]: dict(zip(names, r)) for r in cur.fetchall()}
    finally:
        con.close()


def test_v2_publishes_2997_sales_each_with_a_product_id_and_quarantines_the_planted_three(v2, latest_run):
    till = {i for (i,) in query(ORDERING_DB, "SELECT transaction_id FROM till.transactions")}
    assert len(till) == 3000
    assert set(v2) == till - PLANTED
    assert len(v2) == 2997
    assert all(ID.match(row["product_id"]) for row in v2.values())
    quarantined = query(
        ORDERING_DB,
        "SELECT rule, payload FROM ops.transactions_v2__transactions__quarantine WHERE run_id = ?",
        latest_run,
    )
    assert {rule for rule, _ in quarantined} == {"quantity >="}
    assert {json.loads(payload)["transaction_id"] for _, payload in quarantined} == PLANTED


def test_the_run_log_counts_v2_3000_in_2997_published_and_3_quarantined(latest_run):
    rows = query(
        ORDERING_DB,
        "SELECT contract_id, contract_version, port, input_rows, published_rows, quarantined_rows FROM ops.runs "
        "WHERE run_id = ? AND contract_version = '2.0.0'",
        latest_run,
    )
    assert rows == [("ordering.transactions", "2.0.0", "transactions_v2.transactions", 3000, 2997, 3)]


def test_each_v2_product_id_is_the_product_names_id_of_the_sale_name(v2):
    names = dict(query(CATALOG_DB, "SELECT product_name, product_id FROM products_v2.product_names"))
    assert {i: row["product_id"] for i, row in v2.items()} == {i: names[row["product_name"]] for i, row in v2.items()}
    by_name = {row["product_name"]: row["product_id"] for row in v2.values()}
    assert by_name["Pecan Pies"] == "ck-005"
    assert by_name["Pearly Pies"] == "ck-005"
    assert by_name["Tokyo Tidbits"] == "ck-004"


def test_v2_keeps_the_till_name_pecan_pies_for_ck_005_sales_before_2026_09_15(v2):
    renamed_on = datetime(2026, 9, 15)
    ck_005 = [row for row in v2.values() if row["product_id"] == "ck-005"]
    assert {row["product_name"] for row in ck_005} == {"Pecan Pies", "Pearly Pies"}
    for row in ck_005:
        assert row["product_name"] == ("Pecan Pies" if row["transacted_at"] < renamed_on else "Pearly Pies")


def test_v2_columns_are_v1_plus_product_id_and_shared_values_equal_v1(v2):
    columns = [c for (c,) in query(ORDERING_DB, "SELECT column_name FROM (DESCRIBE transactions_v2.transactions)")]
    after_name = V1_COLUMNS.index("product_name") + 1
    assert columns == V1_COLUMNS[:after_name] + ["product_id"] + V1_COLUMNS[after_name:]
    v1 = {r[0]: r for r in query(ORDERING_DB, f"SELECT {', '.join(V1_COLUMNS)} FROM transactions.transactions")}
    assert set(v1) == set(v2)
    for i, row in v2.items():
        assert tuple(row[c] for c in V1_COLUMNS) == v1[i]


def test_the_v2_contract_is_door_2_with_one_input_product_names():
    v1 = yaml.safe_load((CONTRACTS / "transactions.v1.odcs.yaml").read_text())
    v2 = yaml.safe_load((CONTRACTS / "transactions.v2.odcs.yaml").read_text())
    assert (v2["id"], v2["version"], v2["status"]) == ("ordering.transactions", "2.0.0", "active")
    assert [s["schema"] for s in v2["servers"]] == ["transactions_v2"]
    [v1_object], [v2_object] = v1["schema"], v2["schema"]
    assert (v2_object["name"], v2_object["physicalName"]) == ("transactions", "transactions")
    assert v2_object["quality"] == v1_object["quality"]
    v1_props, v2_props = v1_object["properties"], v2_object["properties"]
    after_name = [p["name"] for p in v1_props].index("product_name") + 1
    product_id = v2_props[after_name]
    assert v2_props[:after_name] + v2_props[after_name + 1 :] == v1_props
    assert product_id["name"] == "product_id"
    assert (product_id["logicalType"], product_id["required"], product_id["classification"]) == (
        "string",
        True,
        "internal",
    )
    assert product_id["logicalTypeOptions"] == {"pattern": "^ck-[0-9]{3}$"}
    assert product_id["description"].strip()
    custom = {p["property"]: p["value"] for p in v2["customProperties"]}
    assert custom["quarantine_threshold_pct"] == 5
    assert custom["inputs"] == [
        {
            "name": "product_names",
            "contract": "catalog/products/contracts/products.v2.odcs.yaml",
            "object": "product_names",
        }
    ]
    assert (ROOT / "ordering/transactions/transform/transactions.v2/transactions.sql").is_file()
