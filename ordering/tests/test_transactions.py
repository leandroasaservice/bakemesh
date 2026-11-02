"""BH-04/BH-05 e2e: ordering/transactions on the real mesh. Run `task sample run` first (shared warehouse, not parallel-safe).

Expectations come from the spec (BH-01/BH-04/BH-05, MK-08) and from the till's own rows read in Python, not from the
transform SQL. The quarantine table is append-only, so every read is filtered by the latest run's id.
"""

import json
import re
from datetime import datetime
from pathlib import Path

import duckdb
import pytest
import yaml
from datacontract.data_contract import DataContract
from datacontract.model.run import ResultEnum

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "ordering" / "transactions" / "contracts" / "transactions.v1.odcs.yaml"
ORDERING_DB = ROOT / "warehouse" / "ordering.duckdb"
PLANTED = {100, 1500, 2900}
COLUMNS = [
    "transaction_id", "customer_id", "franchise_id", "transacted_at", "product_name", "quantity", "unit_price",
    "total_price", "payment_method", "card_last4",
]  # fmt: skip
QUALITY_CHECK = "total_price = quantity × unit_price"


def query(sql: str, *params) -> list[tuple]:
    con = duckdb.connect(str(ORDERING_DB), read_only=True)
    try:
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


@pytest.fixture(scope="module")
def latest_run() -> str:
    rows = query(
        "SELECT run_id FROM ops.runs WHERE product = 'transactions' AND status = 'published' ORDER BY finished_at DESC LIMIT 1"
    )
    assert rows, "no published run of ordering/transactions: run `task sample run` first"
    return rows[0][0]


@pytest.fixture(scope="module")
def till() -> dict[int, dict]:
    con = duckdb.connect(str(ORDERING_DB), read_only=True)
    try:
        cur = con.execute("SELECT * FROM till.transactions")
        names = [d[0] for d in cur.description]
        return {r[0]: dict(zip(names, r)) for r in cur.fetchall()}
    finally:
        con.close()


def test_2997_of_the_3000_transactions_are_published_without_the_planted_three(till):
    published = {i for (i,) in query("SELECT transaction_id FROM transactions.transactions")}
    assert len(till) == 3000
    assert len(published) == 2997
    assert published == set(till) - PLANTED
    assert all(q >= 1 for (q,) in query("SELECT quantity FROM transactions.transactions"))


def test_quarantine_holds_ids_100_1500_2900_on_the_quantity_minimum_rule(latest_run):
    rows = query("SELECT rule, payload FROM ops.transactions__transactions__quarantine WHERE run_id = ?", latest_run)
    assert len(rows) == 3
    assert {rule for rule, _ in rows} == {"quantity >="}
    assert {json.loads(payload)["transaction_id"] for _, payload in rows} == PLANTED


def test_no_card_number_is_published_and_card_last4_is_the_last_four_digits_of_the_till_card(till):
    columns = [r[0] for r in query("SELECT column_name FROM (DESCRIBE transactions.transactions)")]
    assert columns == COLUMNS
    assert "card_number" not in columns
    published = dict(query("SELECT transaction_id, card_last4 FROM transactions.transactions"))
    assert all(re.fullmatch(r"[0-9]{4}", v) for v in published.values())
    assert published == {i: till[i]["card_number"][-4:] for i in published}
    # the full number appears nowhere in the published table
    full = {t["card_number"] for t in till.values()}
    for column in columns:
        values = {str(v) for (v,) in query(f'SELECT "{column}" FROM transactions.transactions')}
        assert not values & full, f"{column} publishes a full card number"


def test_the_quarantined_payload_keeps_card_last4_in_clear_and_never_holds_the_card_number(latest_run, till):
    rows = query("SELECT payload FROM ops.transactions__transactions__quarantine WHERE run_id = ?", latest_run)
    for (payload,) in rows:
        row = json.loads(payload)
        original = till[row["transaction_id"]]
        assert row["card_last4"] == original["card_number"][-4:]
        assert original["card_number"] not in payload
        assert row["quantity"] == 0 and row["payment_method"] == original["payment_method"]


def test_v1_publishes_the_till_name_pecan_pies_for_ck_005_sales_before_2026_09_15(till):
    renamed_on = datetime(2026, 9, 15)
    published = dict(query("SELECT transaction_id, product_name FROM transactions.transactions"))
    ck_005 = {i: name for i, name in published.items() if name in ("Pecan Pies", "Pearly Pies")}
    assert {name for name in ck_005.values()} == {"Pecan Pies", "Pearly Pies"}
    for i, name in ck_005.items():
        assert name == till[i]["product"]
        assert (name == "Pecan Pies") == (till[i]["date_time"] < renamed_on)


def test_v1_is_deprecated_at_1_0_0_and_names_v2_as_its_successor():
    v1 = yaml.safe_load(CONTRACT.read_text())
    assert (v1["id"], v1["version"], v1["status"]) == ("ordering.transactions", "1.0.0", "deprecated")
    custom = {p["property"]: p["value"] for p in v1["customProperties"]}
    assert custom["superseded_by"] == "ordering/transactions/contracts/transactions.v2.odcs.yaml"
    assert (ROOT / custom["superseded_by"]).is_file()


def test_the_total_rule_holds_on_every_published_row_recomputed_in_python():
    rows = query("SELECT quantity, unit_price, total_price FROM transactions.transactions")
    assert len(rows) == 2997
    assert all(total == quantity * price for quantity, price, total in rows)


def test_the_contract_tags_only_card_last4_pii_and_restricted_and_carries_the_quality_check():
    contract = yaml.safe_load(CONTRACT.read_text())
    assert (contract["id"], contract["version"]) == ("ordering.transactions", "1.0.0")
    [transactions] = contract["schema"]
    pii = {p["name"] for p in transactions["properties"] if "pii" in p.get("tags", [])}
    restricted = {p["name"] for p in transactions["properties"] if p["classification"] == "restricted"}
    assert pii == restricted == {"card_last4"}
    [check] = transactions["quality"]
    assert check["type"] == "sql" and check["description"] == QUALITY_CHECK and check["mustBe"] == 0
    by_name = {p["name"]: p for p in transactions["properties"]}
    assert by_name["payment_method"]["logicalTypeOptions"]["pattern"] == "^(visa|mastercard|amex)$"
    assert by_name["card_last4"]["logicalTypeOptions"]["pattern"] == "^[0-9]{4}$"


def test_the_contract_declares_the_quarantine_threshold_of_5_percent():
    contract = yaml.safe_load(CONTRACT.read_text())
    properties = {c["property"]: c["value"] for c in contract["customProperties"]}
    assert properties["quarantine_threshold_pct"] == 5  # BH-19: the value the quarantine demo exceeds


def test_the_contract_declares_the_price_and_quantity_minimums():
    [transactions] = yaml.safe_load(CONTRACT.read_text())["schema"]
    by_name = {p["name"]: p for p in transactions["properties"]}
    minimums = {
        name: by_name[name]["logicalTypeOptions"]["minimum"] for name in ("quantity", "unit_price", "total_price")
    }
    assert minimums == {"quantity": 1, "unit_price": 0, "total_price": 0}  # BH-04


def test_datacontract_test_of_the_published_contract_passes_with_the_quality_check_passed(monkeypatch):
    monkeypatch.chdir(ROOT)  # the contract's database path is relative to the mesh root
    run = DataContract(data_contract_file=str(CONTRACT)).test()
    assert run.result == ResultEnum.passed
    quality = [c for c in run.checks if c.name == QUALITY_CHECK]
    assert [c.result for c in quality] == [ResultEnum.passed]


def test_the_run_log_counts_2997_published_and_3_quarantined(latest_run):
    rows = query(
        "SELECT contract_id, contract_version, input_rows, published_rows, quarantined_rows FROM ops.runs "
        "WHERE run_id = ? AND contract_version = '1.0.0'",
        latest_run,
    )
    assert rows == [("ordering.transactions", "1.0.0", 3000, 2997, 3)]
