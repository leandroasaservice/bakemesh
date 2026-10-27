"""publish.swap and publish.discard in a real DuckDB file: MK-06, and MK-14 (published unchanged on failure)."""

import duckdb
import pytest
import yaml
from meshkit.contract import load
from meshkit.errors import GuaranteeBroken

from meshkit import publish

PROPS = [{"name": "id", "logicalType": "integer"}, {"name": "label", "logicalType": "string"}]


@pytest.fixture
def con(tmp_path):
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    yield con
    con.close()


@pytest.fixture
def contract(tmp_path):
    doc = {
        "apiVersion": "v3.1.0", "kind": "DataContract", "id": "catalog-products", "version": "2.0.0",
        "status": "active",
        "servers": [{"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb",
                     "schema": "products_v2"}],
        "schema": [
            {"name": "products", "physicalName": "products", "properties": PROPS},
            {"name": "stock_levels", "physicalName": "stock", "properties": PROPS},
        ],
    }  # fmt: skip
    path = tmp_path / "products.v2.odcs.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    return load(path)


def fill(con, schema, table, label):
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    con.execute(f"CREATE OR REPLACE TABLE {schema}.{table} AS SELECT 1 AS id, '{label}' AS label")


def rows(con, schema, table):
    return con.execute(f"SELECT label FROM {schema}.{table}").fetchall()


def schemas(con):
    return {r[0] for r in con.execute("SELECT schema_name FROM information_schema.schemata").fetchall()}


def test_every_table_of_the_contract_is_replaced_by_its_staged_copy(con, contract):
    fill(con, "products_v2", "products", "old")
    fill(con, "products_v2", "stock", "old")
    fill(con, "products_v2__staging", "products", "new")
    fill(con, "products_v2__staging", "stock", "new")
    publish.swap(con, contract)
    assert rows(con, "products_v2", "products") == [("new",)]
    assert rows(con, "products_v2", "stock") == [("new",)]  # physicalName, not object name


def test_first_publish_creates_the_schema_and_staging_is_dropped_after_the_swap(con, contract):
    fill(con, "products_v2__staging", "products", "new")
    fill(con, "products_v2__staging", "stock", "new")
    publish.swap(con, contract)
    assert rows(con, "products_v2", "products") == [("new",)]
    assert "products_v2__staging" not in schemas(con)


def test_failure_mid_swap_leaves_every_old_table_intact(con, contract):
    fill(con, "products_v2", "products", "old")
    fill(con, "products_v2", "stock", "old")
    fill(
        con, "products_v2__staging", "products", "new"
    )  # the second table was never staged: swap fails after the first
    with pytest.raises(GuaranteeBroken) as exc:
        publish.swap(con, contract)
    assert exc.value.guarantee == "publish" and exc.value.contract == contract.path
    assert rows(con, "products_v2", "products") == [("old",)]
    assert rows(con, "products_v2", "stock") == [("old",)]
    assert "products_v2__staging" in schemas(con)  # left for the caller to discard


def test_failure_in_a_first_publish_leaves_no_published_schema(con, contract):
    fill(con, "products_v2__staging", "products", "new")  # second table missing
    with pytest.raises(GuaranteeBroken):
        publish.swap(con, contract)
    assert "products_v2" not in schemas(con)


def test_discard_drops_staging_and_leaves_published_tables_alone(con, contract):
    fill(con, "products_v2", "products", "old")
    fill(con, "products_v2__staging", "products", "new")
    publish.discard(con, contract)
    assert "products_v2__staging" not in schemas(con)
    assert rows(con, "products_v2", "products") == [("old",)]


def test_discard_without_staging_is_a_no_op(con, contract):
    publish.discard(con, contract)
