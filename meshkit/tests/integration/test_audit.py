"""audit.staged against a real DuckDB file with real datacontract-cli: MK-13."""

from pathlib import Path

import duckdb
import pytest
import yaml
from meshkit.contract import load
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product

from meshkit import audit

NO_NEGATIVE_PRICES = {
    "type": "sql",
    "description": "no negative prices",  # datacontract-cli names a sql check by its description
    "query": "SELECT count(*) FROM products WHERE unit_price < 0",
    "mustBe": 0,
}
PROPS = [
    {"name": "sku", "logicalType": "string", "primaryKey": True},
    {"name": "unit_price", "logicalType": "number", "physicalType": "DECIMAL(10,2)"},
]


class Mesh:
    def __init__(self, tmp_path: Path) -> None:
        self.product = Product(tmp_path / "catalog" / "products")
        (self.product.dir / "contracts").mkdir(parents=True)
        (tmp_path / "warehouse").mkdir()
        self.db = tmp_path / "warehouse" / "catalog.duckdb"
        self.path = self.product.dir / "contracts" / "products.v2.odcs.yaml"

    def contract(self, quality=(NO_NEGATIVE_PRICES,), props=PROPS):
        doc = {
            "apiVersion": "v3.1.0", "kind": "DataContract", "id": "catalog-products", "version": "2.0.0",
            "status": "active", "domain": "catalog",
            "servers": [{"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb",
                         "schema": "products_v2"}],
            "schema": [{"name": "products", "physicalName": "products", "quality": list(quality),
                        "properties": props}],
        }  # fmt: skip
        self.path.write_text(yaml.safe_dump(doc, sort_keys=False))
        return load(self.path)

    def tables(self, staged: list[tuple], published: list[tuple], columns="sku VARCHAR, unit_price DECIMAL(10,2)"):
        con = duckdb.connect(str(self.db))
        for schema, rows in (("products_v2__staging", staged), ("products_v2", published)):
            con.execute(f"CREATE SCHEMA {schema}")
            con.execute(f"CREATE TABLE {schema}.products ({columns})")
            for row in rows:
                con.execute(f"INSERT INTO {schema}.products VALUES ({','.join('?' * len(row))})", list(row))
        con.close()  # datacontract-cli opens the file itself, read-only


@pytest.fixture
def mesh(tmp_path):
    return Mesh(tmp_path)


def test_clean_staged_rows_pass_the_contracts_own_checks(mesh):
    mesh.tables(staged=[("ABC", 1.5), ("DEF", 0.0)], published=[])
    assert audit.staged(mesh.product, mesh.contract()) is None


def test_failing_quality_check_fails_naming_the_check_and_the_reason(mesh):
    mesh.tables(staged=[("ABC", 1.5), ("DEF", -2.0)], published=[])
    c = mesh.contract()
    with pytest.raises(GuaranteeBroken) as exc:
        audit.staged(mesh.product, c)
    err = exc.value
    assert err.guarantee == "datacontract test"
    assert "no negative prices" in err.detail
    assert "was 1, expected = 0" in err.detail
    assert (err.product, err.port, err.contract) == ("products", "products_v2.products", c.path)


def test_every_failed_check_is_named(mesh):
    small_prices = {
        **NO_NEGATIVE_PRICES,
        "description": "prices are small",
        "query": "SELECT count(*) FROM products WHERE unit_price > 100",
    }
    mesh.tables(staged=[("ABC", 500.0), ("DEF", -2.0)], published=[])
    with pytest.raises(GuaranteeBroken) as exc:
        audit.staged(mesh.product, mesh.contract(quality=[NO_NEGATIVE_PRICES, small_prices]))
    assert "no negative prices" in exc.value.detail and "prices are small" in exc.value.detail


def test_audit_reads_the_staging_schema_not_the_published_one(mesh):
    mesh.tables(staged=[("ABC", 1.5)], published=[("OLD", -9.0)])  # only the published table is bad
    c = mesh.contract()
    audit.staged(mesh.product, c)  # passes: the bad published row is not audited
    assert c.server.schema_ == "products_v2"  # the cached contract still points at the published schema
    assert c.server.database == "warehouse/catalog.duckdb"


def test_audit_fails_when_only_the_staging_schema_is_bad(mesh):
    mesh.tables(staged=[("ABC", -1.5)], published=[("OLD", 9.0)])  # only the staged table is bad
    with pytest.raises(GuaranteeBroken):
        audit.staged(mesh.product, mesh.contract())


def test_the_contracts_schema_checks_run_on_the_staged_table(mesh):
    mesh.tables(staged=[("ABC",)], published=[], columns="sku VARCHAR")  # staged table lacks unit_price
    with pytest.raises(GuaranteeBroken) as exc:
        audit.staged(mesh.product, mesh.contract(quality=[]))
    assert "unit_price" in exc.value.detail


def test_an_audit_that_cannot_run_fails_instead_of_passing_unaudited(mesh):
    c = mesh.contract()  # no database file exists, so datacontract test returns an error result, not a failed one
    assert not mesh.db.exists()
    with pytest.raises(GuaranteeBroken) as exc:
        audit.staged(mesh.product, c)
    assert exc.value.guarantee == "datacontract test"
    assert (exc.value.product, exc.value.contract) == ("products", c.path)
