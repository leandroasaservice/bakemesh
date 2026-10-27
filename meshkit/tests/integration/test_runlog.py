"""ops.runs, summary lines and warnings: MK-29, MK-30."""

from datetime import datetime

import duckdb
import pytest
import yaml
from meshkit.contract import load
from meshkit.layout import Product
from meshkit.records import PortResult, RunContext

from meshkit import runlog

STARTED = datetime(2026, 10, 25, 11, 59, 0)
RUN = RunContext("run1", datetime(2026, 10, 25, 12, 0, 0), STARTED)
COLUMNS = [
    "run_id", "product", "port", "contract_id", "contract_version", "started_at", "finished_at",
    "input_rows", "published_rows", "quarantined_rows", "status", "error",
]  # fmt: skip


@pytest.fixture
def con(tmp_path):
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    yield con
    con.close()


@pytest.fixture
def product(tmp_path):
    return Product(tmp_path / "catalog" / "products")


@pytest.fixture
def results(tmp_path):
    def contract(name, version):
        doc = {
            "apiVersion": "v3.1.0", "kind": "DataContract", "id": f"catalog-{name}", "version": version,
            "status": "active",
            "servers": [{"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb",
                         "schema": f"{name}_v2"}],
        }  # fmt: skip
        path = tmp_path / f"{name}.v2.odcs.yaml"
        path.write_text(yaml.safe_dump(doc, sort_keys=False))
        return load(path)

    return [
        PortResult("products_v2.products", contract("products", "2.1.0"), 10, 8, 2),
        PortResult("sales_v1.sales", contract("sales", "1.0.0"), 5, 5, 0),
    ]


def fetch(con):
    return con.execute("SELECT * FROM ops.runs ORDER BY port").fetchall()


def test_table_is_created_on_first_use_with_the_twelve_columns(con, product, results):
    runlog.record(con, product, RUN, results, "published")
    assert [c[0] for c in con.execute("DESCRIBE ops.runs").fetchall()] == COLUMNS


def test_success_writes_one_complete_row_per_port(con, product, results):
    before = datetime.now()
    runlog.record(con, product, RUN, results, "published")
    after = datetime.now()
    first, second = fetch(con)
    assert first[:6] == ("run1", "products", "products_v2.products", "catalog-products", "2.1.0", STARTED)
    assert before <= first[6] <= after
    assert first[7:] == (10, 8, 2, "published", None)
    assert second[:6] == ("run1", "products", "sales_v1.sales", "catalog-sales", "1.0.0", STARTED)
    assert second[7:] == (5, 5, 0, "published", None)


def test_failure_writes_the_failed_status_and_the_error(con, product, results):
    runlog.record(con, product, RUN, results[:1], "failed", "products broke unique: (sku) has duplicate value 'ABC'")
    (row,) = fetch(con)
    assert row[10:] == ("failed", "products broke unique: (sku) has duplicate value 'ABC'")
    assert row[7:10] == (10, 8, 2)


def test_each_run_appends_to_the_log(con, product, results):
    runlog.record(con, product, RUN, results, "published")
    runlog.record(con, product, RunContext("run2", RUN.audit_ts, STARTED), results, "published")
    assert sorted({r[0] for r in fetch(con)}) == ["run1", "run2"]
    assert len(fetch(con)) == 4


def test_success_summary_has_one_line_per_port(product, results):
    assert runlog.summary(product, results) == [
        "products.products_v2.products v2.1.0: published 8, quarantined 2",
        "products.sales_v1.sales v1.0.0: published 5, quarantined 0",
    ]


def test_failure_summary_names_the_reason_on_each_port(product, results):
    assert runlog.summary(product, results[:1], "boom") == ["products.products_v2.products v2.1.0: FAILED: boom"]


def test_warn_goes_to_stderr_with_the_prefix(capsys):
    runlog.warn("input is stale")
    out = capsys.readouterr()
    assert out.err == "meshkit: warning: input is stale\n"
    assert out.out == ""
