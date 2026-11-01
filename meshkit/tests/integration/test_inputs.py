"""inputs.bind against real DuckDB files: MK-19, MK-20, MK-24..MK-27 (and MK-33 freshness)."""

import hashlib
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
import pytest
import yaml
from meshkit.contract import InputDecl, load
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product
from meshkit.records import PortResult, RunContext

from meshkit import inputs, runlog

UPSTREAM_REL = "catalog/products/contracts/products.v2.odcs.yaml"
PROPS = [
    {"name": "sku", "logicalType": "string"},
    {"name": "unit_price", "logicalType": "number", "physicalType": "DECIMAL(10,2)"},
    {"name": "stock", "logicalType": "integer"},
]
COLUMNS = "sku VARCHAR, unit_price DECIMAL(10,2), stock INTEGER, secret VARCHAR"  # secret: not in the contract


class Mesh:
    """Mesh root = tmp_path. Upstream product catalog/products (warehouse/catalog.duckdb), consumer sales/orders."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path
        (tmp_path / "warehouse").mkdir()
        self.upstream_db = tmp_path / "warehouse" / "catalog.duckdb"
        self.consumer = Product(tmp_path / "sales" / "orders")
        self.cons = None  # the consumer's connection, opened by connect()

    def upstream_contract(self, rel=UPSTREAM_REL, props=PROPS, **top):
        doc = {
            "apiVersion": "v3.1.0", "kind": "DataContract", "id": "catalog-products", "version": "2.0.0",
            "status": "active", "domain": "catalog",
            "servers": [{"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb",
                         "schema": "products_v2"}],
            "schema": [{"name": "products", "physicalName": "products", "properties": props},
                       {"name": "stock_levels", "physicalName": "stock_levels", "properties": props}],
            **top,
        }  # fmt: skip
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(doc, sort_keys=False))

    def upstream_data(self, tables=("products",), columns=COLUMNS, rows=(("ABC", 1.5, 3, "s1"), ("DEF", 2.0, 4, "s2"))):
        con = duckdb.connect(str(self.upstream_db))
        con.execute("CREATE SCHEMA IF NOT EXISTS products_v2")
        for t in tables:
            con.execute(f"CREATE TABLE products_v2.{t} ({columns})")
            for row in rows:
                con.execute(f"INSERT INTO products_v2.{t} VALUES ({','.join('?' * len(row))})", list(row))
        con.close()  # the consumer attaches the file itself

    def connect(self, domain_file="sales.duckdb"):
        self.cons = duckdb.connect(str(self.root / "warehouse" / domain_file))
        return self.cons

    def databases(self):
        """(name, path, readonly) of every file-backed catalog the consumer's connection knows."""
        return self.cons.execute(
            "SELECT database_name, path, readonly FROM duckdb_databases() WHERE path IS NOT NULL"
        ).fetchall()


@pytest.fixture
def mesh(tmp_path):
    m = Mesh(tmp_path)
    yield m
    if m.cons:
        m.cons.close()


def decl(name="products", obj="products", rel=UPSTREAM_REL):
    return InputDecl(name, rel, obj)


def bind(mesh, *decls):
    return inputs.bind(mesh.cons, mesh.consumer, list(decls))


def broken(mesh, *decls) -> GuaranteeBroken:
    with pytest.raises(GuaranteeBroken) as exc:
        bind(mesh, *decls)
    return exc.value


# --- MK-19: the contract-bound view --------------------------------------------------------


def test_view_exposes_exactly_the_contract_columns_in_order(mesh):
    mesh.upstream_contract()
    mesh.upstream_data()
    mesh.connect()
    (bound,) = bind(mesh, decl("catalog_products"))
    cols = [r[0] for r in mesh.cons.execute('DESCRIBE "catalog_products"').fetchall()]
    assert cols == ["sku", "unit_price", "stock"]  # 'secret' is in the table, not in the contract
    assert mesh.cons.execute('SELECT * FROM "catalog_products" ORDER BY sku').fetchall() == [
        ("ABC", 1.5, 3), ("DEF", 2.0, 4),
    ]  # fmt: skip
    assert (bound.name, bound.object, bound.rows, bound.contract.id) == (
        "catalog_products", "products", 2, "catalog-products",
    )  # fmt: skip


def test_an_undeclared_upstream_column_is_unreachable(mesh):
    mesh.upstream_contract()
    mesh.upstream_data()
    mesh.connect()
    bind(mesh, decl())
    with pytest.raises(duckdb.Error):
        mesh.cons.execute("SELECT secret FROM products")


def test_the_upstream_database_is_attached_read_only(mesh):
    mesh.upstream_contract()
    mesh.upstream_data()
    mesh.connect()
    bind(mesh, decl())
    upstream = {Path(p).resolve(): ro for _, p, ro in mesh.databases()}[mesh.upstream_db.resolve()]
    assert upstream is True


# --- MK-20: conformance ---------------------------------------------------------------------


def test_a_missing_upstream_table_fails_naming_id_version_and_object(mesh):
    mesh.upstream_contract()
    mesh.upstream_data(tables=("stock_levels",))  # 'products' was never published
    mesh.connect()
    err = broken(mesh, decl())
    assert err.guarantee == "input conformance"
    assert err.product == "orders" and err.port == "products" and err.contract == mesh.root / UPSTREAM_REL
    assert "catalog-products" in err.detail and "2.0.0" in err.detail and "products" in err.detail
    assert "missing" in err.detail


def test_a_missing_upstream_column_fails_naming_the_column(mesh):
    mesh.upstream_contract()
    mesh.upstream_data(columns="sku VARCHAR, unit_price DECIMAL(10,2), qty INTEGER", rows=())  # 'stock' renamed
    mesh.connect()
    err = broken(mesh, decl())
    assert err.guarantee == "input conformance"
    assert "catalog-products" in err.detail and "2.0.0" in err.detail and "products" in err.detail
    assert "stock" in err.detail and "missing" in err.detail


def test_a_column_outside_the_type_family_fails_naming_column_family_and_type(mesh):
    mesh.upstream_contract()
    mesh.upstream_data(columns="sku VARCHAR, unit_price DECIMAL(10,2), stock VARCHAR", rows=())
    mesh.connect()
    err = broken(mesh, decl())
    assert err.guarantee == "input conformance"
    assert "catalog-products" in err.detail and "2.0.0" in err.detail
    assert "stock" in err.detail and "integer" in err.detail and "VARCHAR" in err.detail


def test_an_upstream_property_of_unknown_logical_type_fails_conformance_instead_of_crashing(mesh):
    props = [*PROPS[:2], {"name": "stock", "logicalType": "array"}]
    mesh.upstream_contract(schema=[{"name": "products", "physicalName": "products", "properties": props}])
    mesh.upstream_data(rows=())
    mesh.connect()
    err = broken(mesh, decl())
    assert err.guarantee == "input conformance"
    assert "stock" in err.detail and "array" in err.detail and "unknown to meshkit" in err.detail


def test_nonconforming_upstream_rows_are_not_quarantined(mesh):
    mesh.upstream_contract()
    mesh.upstream_data(columns="sku VARCHAR, unit_price DECIMAL(10,2), stock VARCHAR", rows=())
    mesh.connect()
    broken(mesh, decl())
    schemas = {r[0] for r in mesh.cons.execute("SELECT schema_name FROM information_schema.schemata").fetchall()}
    assert "ops" not in schemas


def test_declaring_an_object_the_upstream_contract_lacks_fails_naming_it(mesh):
    mesh.upstream_contract()
    mesh.upstream_data()
    mesh.connect()
    err = broken(mesh, decl(obj="nope"))
    assert err.guarantee == "input conformance"
    assert "catalog-products" in err.detail and "nope" in err.detail


# --- MK-25 / MK-26: upstream status ---------------------------------------------------------


def test_a_deprecated_upstream_warns_naming_it_and_its_successor_then_binds(mesh, capsys):
    successor = "catalog/products/contracts/products.v3.odcs.yaml"
    mesh.upstream_contract(status="deprecated", customProperties=[{"property": "superseded_by", "value": successor}])
    mesh.upstream_data()
    mesh.connect()
    (bound,) = bind(mesh, decl())
    err = capsys.readouterr().err
    assert err.startswith("meshkit: warning: ")
    assert "catalog-products" in err and "deprecated" in err and successor in err
    assert bound.rows == 2  # continues


def test_a_deprecated_upstream_without_successor_still_warns(mesh, capsys):
    mesh.upstream_contract(status="deprecated")
    mesh.upstream_data()
    mesh.connect()
    bind(mesh, decl())
    err = capsys.readouterr().err
    assert "catalog-products" in err and "deprecated" in err and "superseded" not in err


def test_a_retired_upstream_fails_naming_it_before_creating_any_view(mesh):
    mesh.upstream_contract(status="retired")
    mesh.upstream_data()
    mesh.connect()
    err = broken(mesh, decl())
    assert "catalog-products" in err.detail and "retired" in err.detail
    assert mesh.cons.execute("SELECT count(*) FROM duckdb_views() WHERE view_name = 'products'").fetchone() == (0,)
    assert [n for n, *_ in mesh.databases()] == ["sales"]  # not even attached


# --- MK-27: same-domain inputs and one attach per file --------------------------------------


def test_a_same_domain_input_reads_without_attaching(mesh):
    mesh.upstream_contract()
    mesh.consumer = Product(mesh.root / "catalog" / "reports")  # the consumer writes to catalog.duckdb itself
    mesh.connect("catalog.duckdb")
    mesh.cons.execute("CREATE SCHEMA products_v2")
    mesh.cons.execute(f"CREATE TABLE products_v2.products ({COLUMNS})")
    mesh.cons.execute("INSERT INTO products_v2.products VALUES ('ABC', 1.5, 3, 's1')")
    (bound,) = bind(mesh, decl())
    assert [n for n, *_ in mesh.databases()] == ["catalog"]  # no second attach
    assert bound.rows == 1
    assert mesh.cons.execute("SELECT * FROM products").fetchall() == [("ABC", 1.5, 3)]


def test_two_inputs_from_one_upstream_file_attach_it_once(mesh):
    mesh.upstream_contract()
    mesh.upstream_data(tables=("products", "stock_levels"))
    mesh.connect()
    bound = bind(mesh, decl("products", "products"), decl("levels", "stock_levels"))
    assert [b.name for b in bound] == ["products", "levels"]
    upstream = [n for n, p, _ in mesh.databases() if Path(p).resolve() == mesh.upstream_db.resolve()]
    assert len(upstream) == 1
    assert mesh.cons.execute("SELECT count(*) FROM levels").fetchone() == (2,)


# --- MK-24: restricted columns reach other domains hashed ------------------------------------

RESTRICTED_SKU = [{**PROPS[0], "classification": "restricted"}, *PROPS[1:]]


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def test_another_domain_reads_a_restricted_column_as_its_sha256_digest(mesh):
    mesh.upstream_contract(props=RESTRICTED_SKU)
    mesh.upstream_data()
    mesh.connect()
    bind(mesh, decl())
    assert mesh.cons.execute("SELECT * FROM products ORDER BY stock").fetchall() == [
        (sha256("ABC"), 1.5, 3), (sha256("DEF"), 2.0, 4),
    ]  # fmt: skip


def test_a_null_restricted_value_stays_null(mesh):
    mesh.upstream_contract(props=RESTRICTED_SKU)
    mesh.upstream_data(rows=((None, 1.5, 3, "s1"),))
    mesh.connect()
    bind(mesh, decl())
    assert mesh.cons.execute("SELECT sku FROM products").fetchall() == [(None,)]


def test_a_consumer_the_upstream_grants_reads_restricted_columns_in_clear(mesh):
    mesh.upstream_contract(props=RESTRICTED_SKU, roles=[{"role": "sales.orders", "access": "restricted"}])
    mesh.upstream_data()
    mesh.connect()
    bind(mesh, decl())
    assert mesh.cons.execute("SELECT sku FROM products ORDER BY sku").fetchall() == [("ABC",), ("DEF",)]


@pytest.mark.parametrize(
    "role",
    [{"role": "sales.invoices", "access": "restricted"}, {"role": "sales.orders", "access": "read"}],
    ids=["another product", "another access"],
)
def test_a_role_that_does_not_name_this_product_with_restricted_access_grants_nothing(mesh, role):
    mesh.upstream_contract(props=RESTRICTED_SKU, roles=[role])
    mesh.upstream_data()
    mesh.connect()
    bind(mesh, decl())
    assert mesh.cons.execute("SELECT sku FROM products ORDER BY stock").fetchone() == (sha256("ABC"),)


def test_a_same_domain_consumer_reads_restricted_columns_in_clear(mesh):
    mesh.upstream_contract(props=RESTRICTED_SKU)
    mesh.consumer = Product(mesh.root / "catalog" / "reports")
    mesh.connect("catalog.duckdb")
    mesh.cons.execute("CREATE SCHEMA products_v2")
    mesh.cons.execute(f"CREATE TABLE products_v2.products ({COLUMNS})")
    mesh.cons.execute("INSERT INTO products_v2.products VALUES ('ABC', 1.5, 3, 's1')")
    bind(mesh, decl())
    assert mesh.cons.execute("SELECT sku FROM products").fetchall() == [("ABC",)]


# --- MK-33: freshness (warn-only) -----------------------------------------------------------

DAILY = [{"property": "frequency", "value": 1, "unit": "d"}]


def publish_run(mesh, age: timedelta, status="published", db=None):
    """Record one upstream run in ops.runs of the upstream database, finished ``age`` ago."""
    c = load(mesh.root / UPSTREAM_REL)
    con = duckdb.connect(str(db or mesh.upstream_db))
    ctx = RunContext(f"{status}-{age}", datetime.now(), datetime.now())
    port = PortResult("products_v2.products", c, 2, 2, 0)
    runlog.record(con, Product(mesh.root / "catalog" / "products"), ctx, [port], status)
    con.execute("UPDATE ops.runs SET finished_at = ? WHERE run_id = ?", [datetime.now() - age, ctx.run_id])
    con.close()


def stale_setup(mesh, sla=DAILY, **top):
    mesh.upstream_contract(**({"slaProperties": sla} if sla is not None else {}), **top)
    mesh.upstream_data()


def warnings(capsys) -> list[str]:
    return [line for line in capsys.readouterr().err.splitlines() if line.startswith("meshkit: warning: ")]


def test_a_stale_upstream_warns_once_naming_it_and_its_age_and_still_binds(mesh, capsys):
    stale_setup(mesh)
    publish_run(mesh, timedelta(days=3, hours=1))  # promised daily
    mesh.connect()
    (bound,) = bind(mesh, decl())
    (warning,) = warnings(capsys)
    assert "catalog-products" in warning and "3 days" in warning
    assert bound.rows == 2


def test_a_fresh_upstream_does_not_warn(mesh, capsys):
    stale_setup(mesh)
    publish_run(mesh, timedelta(hours=2))
    mesh.connect()
    bind(mesh, decl())
    assert warnings(capsys) == []


def test_an_upstream_without_a_frequency_never_warns(mesh, capsys):
    stale_setup(mesh, sla=None)
    publish_run(mesh, timedelta(days=30))
    mesh.connect()
    bind(mesh, decl())
    assert warnings(capsys) == []


def test_an_upstream_without_ops_runs_never_warns(mesh, capsys):
    stale_setup(mesh)  # a promise, but no run was ever logged
    mesh.connect()
    (bound,) = bind(mesh, decl())
    assert warnings(capsys) == [] and bound.rows == 2


def test_only_the_latest_published_run_counts(mesh, capsys):
    stale_setup(mesh)
    publish_run(mesh, timedelta(days=3))
    publish_run(mesh, timedelta(minutes=5), status="failed")  # a recent failure is not a fresh publish
    mesh.connect()
    bind(mesh, decl())
    (warning,) = warnings(capsys)
    assert "3 days" in warning


def test_a_stale_same_domain_upstream_warns_too(mesh, capsys):
    stale_setup(mesh)
    publish_run(mesh, timedelta(days=2, hours=1))
    mesh.consumer = Product(mesh.root / "catalog" / "reports")  # writes to catalog.duckdb itself
    mesh.connect("catalog.duckdb")
    bind(mesh, decl())
    (warning,) = warnings(capsys)
    assert "catalog-products" in warning and "2 days" in warning


def promise(value, unit):
    return [{"property": "frequency", "value": value, "unit": unit}]


def test_the_stale_threshold_is_exactly_the_promised_value(mesh, capsys):
    stale_setup(mesh)
    publish_run(mesh, timedelta(hours=36))  # 1.5 days against a one-day promise
    mesh.connect()
    bind(mesh, decl())
    (warning,) = warnings(capsys)
    assert "1 days" in warning


def test_an_upstream_just_inside_its_promise_stays_silent(mesh, capsys):
    stale_setup(mesh)
    publish_run(mesh, timedelta(hours=23))
    mesh.connect()
    bind(mesh, decl())
    assert warnings(capsys) == []


UNIT_ALIASES = [
    # (alias, one unit as a timedelta): the age is 1.5 units (stale) or 0.5 units (fresh)
    ("min", timedelta(minutes=1)), ("minute", timedelta(minutes=1)), ("minutes", timedelta(minutes=1)),
    ("h", timedelta(hours=1)), ("hour", timedelta(hours=1)), ("hours", timedelta(hours=1)),
    ("d", timedelta(days=1)), ("day", timedelta(days=1)), ("days", timedelta(days=1)),
    ("w", timedelta(weeks=1)), ("week", timedelta(weeks=1)), ("weeks", timedelta(weeks=1)),
]  # fmt: skip


@pytest.mark.parametrize(("alias", "unit"), UNIT_ALIASES)
def test_each_frequency_unit_alias_means_its_unit_of_time(mesh, capsys, alias, unit):
    stale_setup(mesh, sla=promise(1, alias))
    publish_run(mesh, unit * 1.5)
    mesh.connect()
    bind(mesh, decl())
    assert len(warnings(capsys)) == 1


@pytest.mark.parametrize(("alias", "unit"), UNIT_ALIASES)
def test_an_upstream_within_a_frequency_in_any_unit_alias_stays_silent(mesh, capsys, alias, unit):
    stale_setup(mesh, sla=promise(1, alias))
    publish_run(mesh, unit * 0.5)
    mesh.connect()
    bind(mesh, decl())
    assert warnings(capsys) == []


@pytest.mark.parametrize(
    ("sla", "age", "text"),
    [
        (promise(1, "h"), timedelta(hours=2, minutes=59), "2 hours"),
        (promise(1, "hours"), timedelta(hours=23, minutes=30), "23 hours"),
        (promise(1, "min"), timedelta(minutes=7, seconds=50), "7 minutes"),
        (promise(30, "minutes"), timedelta(minutes=59), "59 minutes"),
    ],
)
def test_the_warning_states_the_age_in_whole_hours_or_minutes_rounded_down(mesh, capsys, sla, age, text):
    stale_setup(mesh, sla=sla)
    publish_run(mesh, age)
    mesh.connect()
    bind(mesh, decl())
    (warning,) = warnings(capsys)
    assert f"last published {text} ago" in warning
