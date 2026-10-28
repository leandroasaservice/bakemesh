"""The transform sandbox in real DuckDB files: MK-34, a transform reads only its declared inputs and
its domain's operational schemas."""

from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
import yaml
from meshkit.contract import load
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product

from meshkit import sandbox


def contract(product_dir: Path, name: str, server: dict) -> None:
    doc = {
        "apiVersion": "v3.1.0", "kind": "DataContract", "id": f"catalog.{name}", "version": "1.0.0",
        "status": "active", "domain": "catalog", "servers": [{"server": "s", **server}],
        "schema": [{"name": name, "properties": [{"name": "id", "logicalType": "integer"}]}],
    }  # fmt: skip
    (product_dir / "contracts").mkdir(parents=True, exist_ok=True)
    (product_dir / "contracts" / f"{name}.v1.odcs.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))


def duckdb_server(schema: str) -> dict:
    return {"type": "duckdb", "database": "warehouse/catalog.duckdb", "schema": schema}


class Domain:
    """Domain ``catalog``: product ``products`` (publishes ``products_v2``) beside ``ingredients``
    (publishes ``ingredients``, and owns an ACL contract), with one database file holding every kind
    of schema a domain file can have."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.product = Product(root / "catalog" / "products")
        contract(self.product.dir, "products", duckdb_server("products_v2"))
        sibling = root / "catalog" / "ingredients"
        contract(sibling, "ingredients", duckdb_server("ingredients"))
        contract(sibling, "feed", {"type": "local", "format": "csv", "path": "external/feed.csv"})
        self.con = duckdb.connect(str(root / "catalog.duckdb"))
        for sql in [
            "CREATE SCHEMA recipe_book",  # operational
            "CREATE TABLE recipe_book.cookies AS SELECT 'chip' AS cookie, 1.50::DECIMAL(10,2) AS price",
            "CREATE VIEW recipe_book.names AS SELECT cookie FROM recipe_book.cookies",
            "CREATE SCHEMA ingredients",  # published by the sibling
            "CREATE TABLE ingredients.ingredients AS SELECT 'flour' AS name, 'secret' AS supplier",
            "CREATE SCHEMA products_v2",  # published by the product itself
            "CREATE TABLE products_v2.products AS SELECT 1 AS id",
            "CREATE SCHEMA products_v2__staging",
            "CREATE TABLE products_v2__staging.products AS SELECT 1 AS id",
            "CREATE SCHEMA ops",
            "CREATE TABLE ops.runs AS SELECT 'r1' AS run_id",
            # The declared input, as inputs.bind leaves it: a temp view of the contract's columns only.
            "CREATE TEMP VIEW flour AS SELECT name FROM ingredients.ingredients",
        ]:
            self.con.execute(sql)

    def build(self, sql: str, inputs=("flour",)) -> list[tuple]:
        with sandbox.prepared(self.con, self.product, list(inputs)) as box:
            box.build(self.con, sql)
        return self.con.execute("SELECT * FROM _built ORDER BY ALL").fetchall()


@pytest.fixture
def domain(tmp_path):
    d = Domain(tmp_path)
    yield d
    d.con.close()


def test_a_transform_reads_its_inputs_and_its_domains_operational_schemas(domain):
    rows = domain.build(
        "SELECT f.name, c.cookie, n.cookie AS named FROM flour f, recipe_book.cookies c, recipe_book.names n"
    )
    assert rows == [("flour", "chip", "chip")]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM ingredients.ingredients",  # a sibling's published table, not declared
        "SELECT * FROM products_v2.products",  # the product's own published table
        "SELECT * FROM products_v2__staging.products",
        "SELECT * FROM ops.runs",
        "SELECT supplier FROM flour",  # a column the input's contract does not publish
        "SELECT * FROM catalog.recipe_book.cookies",  # the domain file by its catalog name
    ],
)
def test_anything_else_in_the_domain_database_is_out_of_reach(domain, sql):
    with pytest.raises(duckdb.Error, match="does not exist|not found"):
        domain.build(sql)


def test_another_domains_attached_database_is_out_of_reach(domain, tmp_path):
    other = duckdb.connect(str(tmp_path / "ordering.duckdb"))
    other.execute("CREATE SCHEMA till; CREATE TABLE till.transactions AS SELECT 42 AS card")
    other.close()
    domain.con.execute(f"ATTACH '{tmp_path / 'ordering.duckdb'}' AS up_ordering (READ_ONLY)")  # as inputs.bind does
    assert domain.con.execute("SELECT card FROM up_ordering.till.transactions").fetchall() == [(42,)]
    with pytest.raises(duckdb.Error, match="does not exist"):
        domain.build("SELECT card FROM up_ordering.till.transactions")


@pytest.mark.parametrize(
    "template",
    [
        "SELECT * FROM read_csv('{csv}')",
        "SELECT * FROM '{csv}'",
        "SELECT 1 AS x; ATTACH '{db}' AS o",
        "SELECT * FROM glob('{folder}/*')",
    ],
)
def test_files_and_other_databases_are_out_of_reach(domain, tmp_path, template):
    (tmp_path / "feed.csv").write_text("a\n1\n")
    duckdb.connect(str(tmp_path / "other.duckdb")).close()
    sql = template.format(csv=tmp_path / "feed.csv", db=tmp_path / "other.duckdb", folder=tmp_path)
    with pytest.raises(duckdb.PermissionException):
        domain.build(sql)


def test_an_input_shadows_an_operational_table_of_the_same_name(domain):
    domain.con.execute("CREATE TABLE main.src AS SELECT 'operational' AS v")
    domain.con.execute("CREATE TEMP VIEW src AS SELECT 'input' AS v")
    assert domain.build("SELECT v FROM src", inputs=["src"]) == [("input",)]


def test_column_types_survive_the_round_trip(domain):
    domain.build("SELECT price, TIMESTAMP '2026-10-28 09:00' AS at, [1, 2] AS ids FROM recipe_book.cookies")
    types = domain.con.execute("SELECT column_name, column_type FROM (DESCRIBE _built)").fetchall()
    assert types == [("price", "DECIMAL(10,2)"), ("at", "TIMESTAMP"), ("ids", "INTEGER[]")]
    assert domain.con.execute("SELECT price FROM _built").fetchone() == (Decimal("1.50"),)


def test_the_sandbox_file_is_deleted_on_exit_and_when_the_build_fails(domain):
    with sandbox.prepared(domain.con, domain.product, ["flour"]) as box:
        kept = box.path
        assert kept.is_file()
    assert not kept.parent.exists()
    with pytest.raises(duckdb.Error):
        with sandbox.prepared(domain.con, domain.product, ["flour"]) as box:
            failed = box.path
            box.build(domain.con, "SELECT * FROM ops.runs")
    assert not failed.parent.exists()
    assert domain.con.execute(
        "SELECT count(*) FROM duckdb_databases() WHERE database_name = '_sandbox'"
    ).fetchone() == (0,)


def test_an_unreadable_sibling_contract_fails_closed_naming_the_file(domain):
    broken = domain.root / "catalog" / "ingredients" / "contracts" / "ingredients.v1.odcs.yaml"
    broken.write_text("servers: [unclosed")
    load.cache_clear()
    with pytest.raises(GuaranteeBroken) as exc:
        domain.build("SELECT * FROM flour")
    assert exc.value.guarantee == "transform isolation"
    assert exc.value.product == "products"
    assert "catalog/ingredients/contracts/ingredients.v1.odcs.yaml cannot be read" in exc.value.detail
    load.cache_clear()
