"""build_and_stage in a real DuckDB file: MK-03, MK-04, MK-07, MK-09, MK-10, MK-11, MK-12 and the
empty-result and SQL-error edge cases."""

import json
from datetime import datetime
from pathlib import Path

import duckdb
import pytest
import yaml
from meshkit.contract import load
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product
from meshkit.records import RunContext

from meshkit import gate, sandbox

RUN = RunContext("run1", datetime(2026, 10, 25, 12, 0, 0), datetime(2026, 10, 25, 11, 59, 0))
PORT = "products_v2.products"

SKU = {"name": "sku", "logicalType": "string", "required": True, "primaryKey": True,
       "logicalTypeOptions": {"pattern": "^[A-Z]{3}$"}}  # fmt: skip
PRICE = {"name": "unit_price", "logicalType": "number", "physicalType": "DECIMAL(10,2)",
         "logicalTypeOptions": {"minimum": 0}}  # fmt: skip
STOCK = {"name": "stock", "logicalType": "integer"}
EMAIL = {"name": "email", "logicalType": "string", "customProperties": [{"property": "pii", "value": True}]}
SELECT_ALL = "SELECT sku, unit_price, stock FROM src"


class Mesh:
    """A one-product mesh in tmp_path with a real DuckDB file and a source table `src`."""

    def __init__(self, tmp_path: Path) -> None:
        self.product = Product(tmp_path / "catalog" / "products")
        (self.product.dir / "contracts").mkdir(parents=True)
        self.path = self.product.dir / "contracts" / "products.v2.odcs.yaml"
        self.con = duckdb.connect(str(tmp_path / "catalog.duckdb"))

    def contract(self, objects: dict[str, tuple[list[dict], str]], **top):
        """objects: name -> (properties, transform sql)."""
        schema = [{"name": n, "physicalName": n, "properties": props} for n, (props, _) in objects.items()]
        doc = {
            "apiVersion": "v3.1.0", "kind": "DataContract", "id": "catalog-products", "version": "2.0.0",
            "status": "active", "domain": "catalog",
            "servers": [{"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb",
                         "schema": "products_v2"}],
            "schema": schema, **top,
        }  # fmt: skip
        self.path.write_text(yaml.safe_dump(doc, sort_keys=False))
        for name, (_, sql) in objects.items():
            f = self.product.transform_path(self.path, name)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(sql)
        return load(self.path)

    def source(self, rows, columns="sku VARCHAR, unit_price DECIMAL(10,2), stock INTEGER"):
        self.con.execute(f"CREATE OR REPLACE TABLE src ({columns})")
        if rows:
            self.con.executemany(f"INSERT INTO src VALUES ({','.join('?' * len(rows[0]))})", rows)

    def run(self, c):
        with sandbox.prepared(self.con, self.product, []) as box:
            return gate.build_and_stage(self.con, self.product, c, RUN, box)

    def staged(self, table="products"):
        return self.con.execute(f'SELECT * FROM products_v2__staging."{table}" ORDER BY 1').fetchall()

    def quarantine(self):
        return self.con.execute(
            'SELECT rule, reason, payload::VARCHAR FROM ops."products_v2__products__quarantine" ORDER BY 1'
        ).fetchall()

    def schemas(self):
        return {r[0] for r in self.con.execute("SELECT schema_name FROM information_schema.schemata").fetchall()}


@pytest.fixture
def mesh(tmp_path):
    m = Mesh(tmp_path)
    yield m
    m.con.close()


def products(mesh, sql=SELECT_ALL, props=(SKU, PRICE, STOCK), **top):
    return mesh.contract({"products": (list(props), sql)}, **top)


def broken(mesh, c) -> GuaranteeBroken:
    with pytest.raises(GuaranteeBroken) as exc:
        mesh.run(c)
    return exc.value


# --- happy path, staging, conformance (MK-03, MK-04) ---------------------------------------


def test_clean_rows_are_staged_in_contract_column_order_and_counted(mesh):
    mesh.source([("ABC", 1.5, 3), ("DEF", 2.0, None)])
    c = products(mesh, "SELECT stock, unit_price, sku FROM src")  # transform order differs from contract
    (result,) = mesh.run(c)
    assert mesh.staged() == [("ABC", 1.5, 3), ("DEF", 2.0, None)]
    assert [col[0] for col in mesh.con.execute('DESCRIBE products_v2__staging."products"').fetchall()] == [
        "sku", "unit_price", "stock",
    ]  # fmt: skip
    assert (result.port, result.input_rows, result.published_rows, result.quarantined_rows) == (PORT, 2, 2, 0)
    assert result.contract is c


def test_staging_never_touches_the_published_schema(mesh):
    mesh.source([("ABC", 1.5, 3)])
    mesh.run(products(mesh))
    assert "products_v2" not in mesh.schemas()


def test_missing_column_fails_before_staging_naming_port_and_column(mesh):
    mesh.source([("ABC", 1.5, 3)])
    err = broken(mesh, products(mesh, "SELECT sku, unit_price FROM src"))
    assert err.guarantee == "column set"
    assert err.port == PORT and err.contract == mesh.path
    assert "missing ['stock']" in err.detail and "extra" not in err.detail
    assert "products_v2__staging" not in mesh.schemas()


def test_extra_column_fails_before_staging_naming_port_and_column(mesh):
    mesh.source([("ABC", 1.5, 3)])
    err = broken(mesh, products(mesh, "SELECT *, 1 AS surprise FROM src"))
    assert err.guarantee == "column set"
    assert "extra ['surprise']" in err.detail and "missing" not in err.detail
    assert "products_v2__staging" not in mesh.schemas()


def test_wrong_type_family_fails_before_staging_naming_column_family_and_type(mesh):
    mesh.source([("ABC", 1.5, 3)])
    err = broken(mesh, products(mesh, "SELECT sku, DATE '2026-01-01' AS unit_price, stock FROM src"))
    assert err.guarantee == "column type"
    assert err.port == PORT
    assert "unit_price" in err.detail and "number" in err.detail and "DATE" in err.detail
    assert "products_v2__staging" not in mesh.schemas()


def test_an_unknown_logical_type_fails_the_column_type_check_instead_of_crashing(mesh):
    mesh.source([("ABC", 1.5, 3)])
    err = broken(mesh, products(mesh, props=(SKU, PRICE, {"name": "stock", "logicalType": "array"})))
    assert err.guarantee == "column type"
    assert "stock" in err.detail and "array" in err.detail and "unknown to meshkit" in err.detail
    assert "products_v2__staging" not in mesh.schemas()


@pytest.mark.parametrize(
    "expr", ["CAST(unit_price AS DECIMAL(18,4))", "CAST(unit_price AS DOUBLE)", "CAST(stock AS BIGINT)"]
)
def test_number_family_accepts_decimal_double_and_integer_types(mesh, expr):
    mesh.source([("ABC", 1.5, 3)])
    mesh.run(products(mesh, f"SELECT sku, {expr} AS unit_price, stock FROM src"))
    assert mesh.staged()[0][0] == "ABC"


# --- row rules: quarantine (MK-07, MK-08, MK-09) -------------------------------------------


def test_violating_rows_are_quarantined_and_the_rest_staged(mesh):
    mesh.source([("ABC", 1.5, 3), ("DEF", -1.0, 4), ("ghi", 2.0, 5)])
    (result,) = mesh.run(products(mesh))
    assert mesh.staged() == [("ABC", 1.5, 3)]
    rows = mesh.quarantine()
    assert [(r[0], r[1]) for r in rows] == [
        ("sku pattern", "sku must match pattern '^[A-Z]{3}$'"),
        ("unit_price >=", "unit_price must be >= 0"),
    ]
    assert json.loads(rows[1][2]) == {"sku": "DEF", "unit_price": -1.0, "stock": 4}
    assert (result.input_rows, result.published_rows, result.quarantined_rows) == (3, 1, 2)


def test_null_under_a_rule_is_quarantined_never_published_or_dropped(mesh):
    mesh.source([("ABC", None, 3), (None, 1.0, 3), ("DEF", 1.0, 3)])
    (result,) = mesh.run(products(mesh))
    assert mesh.staged() == [("DEF", 1.0, 3)]
    assert [r[0] for r in mesh.quarantine()] == ["sku not_null", "unit_price >="]
    assert (result.published_rows, result.quarantined_rows) == (1, 2)


def test_quarantined_row_hashes_its_pii_column(mesh):
    mesh.source([("ABC", -1.0, 3, "ana@x.io")], "sku VARCHAR, unit_price DECIMAL(10,2), stock INTEGER, email VARCHAR")
    mesh.run(products(mesh, "SELECT * FROM src", props=(SKU, PRICE, STOCK, EMAIL)))
    ((_, _, payload),) = mesh.quarantine()
    assert len(json.loads(payload)["email"]) == 64 and "ana@x.io" not in payload


# --- breaker (MK-11) and completeness (MK-12) ----------------------------------------------


def test_over_threshold_fails_keeping_quarantine_rows_and_staging_nothing(mesh):
    mesh.source([("ABC", 1.0, 1), ("DEF", 1.0, 1), ("GHI", 1.0, 1), ("JKL", -1.0, 1)])  # 25% bad
    c = products(mesh, customProperties=[{"property": "quarantine_threshold_pct", "value": 20}])
    err = broken(mesh, c)
    assert err.guarantee == "quarantine threshold" and err.port == PORT
    assert "1 of 4" in err.detail
    assert len(mesh.quarantine()) == 1
    assert "products_v2__staging" not in mesh.schemas()


def test_a_share_just_above_the_threshold_trips_the_breaker(mesh):
    mesh.source([("ABC", 1.0, 1), ("DEF", 1.0, 1), ("GHI", 1.0, 1), ("JKL", -1.0, 1)])  # 25% bad
    c = products(mesh, customProperties=[{"property": "quarantine_threshold_pct", "value": 24}])
    err = broken(mesh, c)
    assert err.guarantee == "quarantine threshold" and err.port == PORT
    assert "1 of 4" in err.detail
    assert len(mesh.quarantine()) == 1


def test_share_equal_to_the_threshold_does_not_trip_the_breaker(mesh):
    mesh.source([("ABC", 1.0, 1), ("DEF", 1.0, 1), ("GHI", 1.0, 1), ("JKL", -1.0, 1)])  # 25% bad
    c = products(mesh, customProperties=[{"property": "quarantine_threshold_pct", "value": 25}])
    (result,) = mesh.run(c)
    assert result.quarantined_rows == 1 and len(mesh.staged()) == 3


def test_absent_threshold_defaults_to_100_so_all_rows_bad_still_passes(mesh):
    mesh.source([("ABC", -1.0, 1), ("DEF", -1.0, 1)])
    (result,) = mesh.run(products(mesh))
    assert (result.published_rows, result.quarantined_rows) == (0, 2)
    assert mesh.staged() == []


def test_counts_that_do_not_add_up_fail_naming_the_three_counts(mesh, monkeypatch):
    mesh.source([("ABC", 1.0, 1), ("DEF", -1.0, 1)])
    monkeypatch.setattr(gate.quarantine, "append", lambda *a, **k: 0)  # a quarantine that loses its row
    err = broken(mesh, products(mesh))
    assert err.guarantee == "completeness"
    assert "published 1" in err.detail and "quarantined 0" in err.detail and "input 2" in err.detail


def test_a_quarantine_that_writes_extra_rows_fails_the_completeness_check_too(mesh, monkeypatch):
    mesh.source([("ABC", 1.0, 1), ("DEF", -1.0, 1)])
    monkeypatch.setattr(gate.quarantine, "append", lambda *a, **k: 2)  # a quarantine that writes a row twice
    err = broken(mesh, products(mesh))
    assert err.guarantee == "completeness"  # published + quarantined (3) exceeds the input (2): MK-12 says != , not <
    assert "published 1" in err.detail and "quarantined 2" in err.detail and "input 2" in err.detail


# --- dataset rules (MK-10) -----------------------------------------------------------------


def test_duplicate_primary_key_fails_naming_column_and_one_value_and_stages_nothing(mesh):
    mesh.source([("ABC", 1.0, 1), ("ABC", 2.0, 2), ("DEF", 3.0, 3), ("DEF", -1.0, 4)])
    err = broken(mesh, products(mesh))
    assert err.guarantee == "primary key" and err.port == PORT
    assert "(sku)" in err.detail and "'ABC'" in err.detail
    assert "products_v2__staging" not in mesh.schemas()
    assert len(mesh.quarantine()) == 1  # quarantined before the dataset rules ran


def test_duplicate_unique_column_fails_naming_the_column_and_value(mesh):
    mesh.source([("ABC", 1.0, 7), ("DEF", 1.0, 7)])
    unique_stock = {**STOCK, "unique": True}
    err = broken(mesh, products(mesh, props=(SKU, PRICE, unique_stock)))
    assert err.guarantee == "unique"
    assert "(stock)" in err.detail and "7" in err.detail


def test_duplicate_composite_key_fails_naming_both_columns_and_the_tuple(mesh):
    mesh.source([("ABC", 1.0, 1), ("ABC", 1.0, 1), ("ABC", 1.0, 2)])
    key1 = {**SKU, "primaryKeyPosition": 1}
    key2 = {**STOCK, "primaryKey": True, "primaryKeyPosition": 2}
    err = broken(mesh, products(mesh, props=(key1, PRICE, key2)))
    assert err.guarantee == "primary key"
    assert "(sku, stock)" in err.detail and "('ABC', 1)" in err.detail


def test_same_value_in_different_composite_key_tuples_is_not_a_duplicate(mesh):
    mesh.source([("ABC", 1.0, 1), ("ABC", 1.0, 2)])
    key1 = {**SKU, "primaryKeyPosition": 1}
    key2 = {**STOCK, "primaryKey": True, "primaryKeyPosition": 2}
    (result,) = mesh.run(products(mesh, props=(key1, PRICE, key2)))
    assert result.published_rows == 2


def test_null_values_in_a_unique_column_are_not_duplicates(mesh):
    mesh.source([("ABC", 1.0, None), ("DEF", 1.0, None), ("GHI", 1.0, 7)])
    unique_stock = {**STOCK, "unique": True}
    (result,) = mesh.run(products(mesh, props=(SKU, PRICE, unique_stock)))  # MK-10: NULLs are not duplicates
    assert result.published_rows == 3
    assert mesh.staged() == [("ABC", 1.0, None), ("DEF", 1.0, None), ("GHI", 1.0, 7)]


def test_a_repeated_non_null_value_still_fails_when_nulls_are_present_too(mesh):
    mesh.source([("ABC", 1.0, None), ("DEF", 1.0, 7), ("GHI", 1.0, None), ("JKL", 1.0, 7)])
    unique_stock = {**STOCK, "unique": True}
    err = broken(mesh, products(mesh, props=(SKU, PRICE, unique_stock)))
    assert err.guarantee == "unique" and err.port == PORT
    assert "(stock)" in err.detail and "7" in err.detail and "None" not in err.detail
    assert "products_v2__staging" not in mesh.schemas()


def test_a_composite_key_tuple_with_a_null_component_is_not_a_duplicate(mesh):
    mesh.source([("ABC", 1.0, None), ("ABC", 2.0, None), ("DEF", 1.0, 1)])
    key1 = {**SKU, "primaryKeyPosition": 1}
    key2 = {**STOCK, "primaryKey": True, "primaryKeyPosition": 2}
    (result,) = mesh.run(products(mesh, props=(key1, PRICE, key2)))  # ('ABC', NULL) twice is not a duplicate key
    assert result.published_rows == 3


def test_a_composite_key_tuple_with_a_null_first_component_is_not_a_duplicate(mesh):
    mesh.source([("ABC", 1.0, None), ("ABC", 2.0, None), ("DEF", 1.0, 1)])
    key1 = {**STOCK, "primaryKey": True, "primaryKeyPosition": 1}
    key2 = {**SKU, "primaryKeyPosition": 2}
    (result,) = mesh.run(products(mesh, props=(key2, PRICE, key1)))  # (NULL, 'ABC') twice is not a duplicate key
    assert result.published_rows == 3


def test_a_composite_key_tuple_without_nulls_still_fails_next_to_null_tuples(mesh):
    mesh.source([("ABC", 1.0, None), ("ABC", 2.0, None), ("DEF", 1.0, 1), ("DEF", 2.0, 1)])
    key1 = {**SKU, "primaryKeyPosition": 1}
    key2 = {**STOCK, "primaryKey": True, "primaryKeyPosition": 2}
    err = broken(mesh, products(mesh, props=(key1, PRICE, key2)))
    assert err.guarantee == "primary key"
    assert "(sku, stock)" in err.detail and "('DEF', 1)" in err.detail


def test_a_quarantined_row_repeating_a_clean_rows_key_does_not_fail_the_run(mesh):
    mesh.source([("ABC", 1.0, 1), ("ABC", -1.0, 2)])  # the second ABC breaks unit_price >= 0, so only one ABC is clean
    (result,) = mesh.run(products(mesh))
    assert mesh.staged() == [("ABC", 1.0, 1)]
    assert (result.published_rows, result.quarantined_rows) == (1, 1)


def test_a_quarantined_row_repeating_a_clean_rows_unique_value_does_not_fail_the_run(mesh):
    mesh.source([("ABC", 1.0, 7), ("DEF", -1.0, 7)])  # DEF is quarantined, so stock 7 is unique among the clean rows
    unique_stock = {**STOCK, "unique": True}
    (result,) = mesh.run(products(mesh, props=(SKU, PRICE, unique_stock)))
    assert mesh.staged() == [("ABC", 1.0, 7)]
    assert (result.published_rows, result.quarantined_rows) == (1, 1)


# --- edge cases ----------------------------------------------------------------------------


def test_empty_result_stages_an_empty_table_without_tripping_the_breaker(mesh):
    mesh.source([])
    (result,) = mesh.run(products(mesh, customProperties=[{"property": "quarantine_threshold_pct", "value": 0}]))
    assert mesh.staged() == []
    assert (result.input_rows, result.published_rows, result.quarantined_rows) == (0, 0, 0)


def test_sql_error_quotes_the_transform_file_and_the_duckdb_error(mesh):
    mesh.source([("ABC", 1.0, 1)])
    err = broken(mesh, products(mesh, "SELECT nope FROM src"))
    sql_file = mesh.product.transform_path(mesh.path, "products")
    assert err.guarantee == "transform" and err.port == PORT
    assert str(sql_file) in err.detail and "nope" in err.detail
    assert "products_v2__staging" not in mesh.schemas()


def test_every_object_of_the_contract_is_built_and_staged(mesh):
    mesh.source([("ABC", 1.0, 1)])
    c = mesh.contract({
        "products": ([SKU, PRICE, STOCK], SELECT_ALL),
        "stock_levels": ([SKU, STOCK], "SELECT sku, stock FROM src"),
    })  # fmt: skip
    results = mesh.run(c)
    assert [r.port for r in results] == [PORT, "products_v2.stock_levels"]
    assert mesh.staged("stock_levels") == [("ABC", 1)]


def test_staged_table_uses_the_physical_name(mesh):
    mesh.source([("ABC", 1.0, 1)])
    c = products(mesh)
    c.odcs.schema_[0].physicalName = "products_tbl"
    mesh.run(c)
    assert mesh.staged("products_tbl") == [("ABC", 1.0, 1)]
