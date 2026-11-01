"""run_product end to end on a fixture mini-mesh: MK-01..MK-30 through the one entry point, MK-14 on each failure kind.

Mesh root = tmp_path. Domain ``catalog`` has product ``products``: an ACL contract over an external supplier
CSV and an output contract ``products.v2`` (optionally also ``products.v1``). Domain ``sales`` has product
``orders``, which consumes catalog's published ``products`` through catalog's contract.
"""

import hashlib
import subprocess
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
import yaml
from meshkit.contract import load

import meshkit

ACL_REL = "catalog/products/contracts/supplier_feed.odcs.yaml"
CATALOG_V2_REL = "catalog/products/contracts/products.v2.odcs.yaml"
FEED_HEADER = "sku,price,email"
FEED = ["A1,1.50,a@x.io", "A2,2.00,b@x.io", "A3,not-a-number,c@x.io", "A4,-1.00,d@x.io"]
# A3 dies at the ACL (not a number), A4 at the output gate (unit_price >= 0): 3 rows reach the gate, 2 are published.
GOOD_PRODUCTS = [("A1", Decimal("1.50"), "a@x.io"), ("A2", Decimal("2.00"), "b@x.io")]
V2_SQL = "SELECT sku, price AS unit_price, email AS supplier_email FROM supplier_feed"
V1_SQL = "SELECT sku, price AS unit_price FROM supplier_feed"
NO_A5 = {
    "type": "sql",
    "description": "no sku A5",
    "query": "SELECT count(*) FROM products WHERE sku = 'A5'",
    "mustBe": 0,
}


def team(domain):
    return {"name": domain, "members": [{"username": "ana", "role": "owner"}]}


def prop(name, logical, classification, **extra):
    return {
        "name": name,
        "logicalType": logical,
        "classification": classification,
        "description": f"The {name}.",
        **extra,
    }


PRODUCT_PROPS = [
    prop("sku", "string", "public", primaryKey=True, required=True),
    prop("unit_price", "number", "internal", physicalType="DECIMAL(10,2)", logicalTypeOptions={"minimum": 0}),
    prop("supplier_email", "string", "restricted", tags=["pii"]),
]  # fmt: skip


def acl_doc():
    return {
        "apiVersion": "v3.1.0", "kind": "DataContract", "id": "catalog-supplier-feed", "version": "1.0.0",
        "status": "active", "domain": "catalog", "team": team("catalog"),
        "servers": [{"server": "feed", "type": "local", "format": "csv", "path": "external/supplier_feed.csv"}],
        "schema": [{"name": "supplier_feed", "properties": [
            {"name": "sku", "logicalType": "string", "required": True},
            {"name": "price", "logicalType": "number", "physicalType": "DECIMAL(10,2)"},
            {"name": "email", "logicalType": "string", "classification": "restricted", "tags": ["pii"]},
        ]}],
    }  # fmt: skip


def catalog_doc(major=2, props=PRODUCT_PROPS, quality=(), threshold=None, roles=None):
    """products.v<major>; v2 owns the declaration of the product's one input (the ACL feed)."""
    custom = []
    if major == 2:
        custom.append(
            {"property": "inputs", "value": [{"name": "supplier_feed", "contract": ACL_REL, "object": "supplier_feed"}]}
        )
    if threshold is not None:
        custom.append({"property": "quarantine_threshold_pct", "value": threshold})
    doc = {
        "apiVersion": "v3.1.0", "kind": "DataContract", "id": f"catalog-products-v{major}", "version": f"{major}.0.0",
        "status": "active", "domain": "catalog", "description": {"purpose": "One row per cookie."}, "team": team("catalog"),
        "servers": [{"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb", "schema": f"products_v{major}"}],
        "schema": [{"name": "products", "physicalName": "products", "quality": list(quality), "properties": props}],
    }  # fmt: skip
    if custom:
        doc["customProperties"] = custom
    if roles:
        doc["roles"] = roles
    return doc


ORDER_PROPS = [
    prop("sku", "string", "public", primaryKey=True, required=True),
    prop("unit_price", "number", "internal", physicalType="DECIMAL(10,2)"),
]


def orders_doc(props=ORDER_PROPS, inputs=None):
    inputs = inputs if inputs is not None else [{"name": "products", "contract": CATALOG_V2_REL, "object": "products"}]
    return {
        "apiVersion": "v3.1.0", "kind": "DataContract", "id": "sales-orders-v1", "version": "1.0.0",
        "status": "active", "domain": "sales", "description": {"purpose": "One row per ordered cookie."}, "team": team("sales"),
        "servers": [{"server": "local", "type": "duckdb", "database": "warehouse/sales.duckdb", "schema": "orders_v1"}],
        "customProperties": [{"property": "inputs", "value": inputs}],
        "schema": [{"name": "orders", "physicalName": "orders", "properties": props}],
    }  # fmt: skip


@dataclass
class Run:
    code: int
    out: str
    err: str


class Mesh:
    def __init__(self, root: Path, capsys) -> None:
        self.root = root
        self.capsys = capsys
        self.catalog = root / "catalog" / "products"
        self.sales = root / "sales" / "orders"

    # -- building the mesh
    def write(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def contract(self, product_dir: Path, name: str, doc: dict) -> None:
        self.write(product_dir / "contracts" / name, yaml.safe_dump(doc, sort_keys=False))

    def sql(self, product_dir: Path, stem: str, obj: str, sql: str) -> None:
        self.write(product_dir / "transform" / stem / f"{obj}.sql", sql)

    def feed(self, *rows: str, header: str = FEED_HEADER) -> None:
        self.write(self.root / "external" / "supplier_feed.csv", "\n".join([header, *rows]) + "\n")

    def catalog_product(self, *, v1=False, v2_sql=V2_SQL, **v2) -> None:
        self.contract(self.catalog, "supplier_feed.odcs.yaml", acl_doc())
        self.contract(self.catalog, "products.v2.odcs.yaml", catalog_doc(2, **v2))
        self.sql(self.catalog, "products.v2", "products", v2_sql)
        if v1:
            self.contract(self.catalog, "products.v1.odcs.yaml", catalog_doc(1, props=PRODUCT_PROPS[:2]))
            self.sql(self.catalog, "products.v1", "products", V1_SQL)
        self.feed(*FEED)

    def sales_product(self, **orders) -> None:
        self.contract(self.sales, "orders.v1.odcs.yaml", orders_doc(**orders))
        self.sql(self.sales, "orders.v1", "orders", "SELECT sku, unit_price FROM products")

    # -- running and looking
    def run(self, product_dir: Path) -> Run:
        load.cache_clear()  # every run_product call is a fresh process in real life; contracts are rewritten here
        code = meshkit.run_product(product_dir)
        captured = self.capsys.readouterr()
        return Run(code, captured.out, captured.err)

    def run_catalog(self) -> Run:
        return self.run(self.catalog)

    def run_sales(self) -> Run:
        return self.run(self.sales)

    def sql_rows(self, domain: str, sql: str) -> list[tuple]:
        con = duckdb.connect(str(self.root / "warehouse" / f"{domain}.duckdb"))
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()

    def published(self, domain: str, schema: str) -> list[tuple]:
        return self.sql_rows(domain, f"SELECT * FROM {schema}.{schema.split('_')[0]} ORDER BY 1")

    def failed(self, domain: str) -> list[tuple]:
        return self.sql_rows(
            domain,
            "SELECT port, input_rows, published_rows, quarantined_rows, error FROM ops.runs "
            "WHERE status = 'failed' ORDER BY port",
        )

    def staging_schemas(self, domain: str) -> list[tuple]:
        return self.sql_rows(domain, "SELECT schema_name FROM duckdb_schemas() WHERE schema_name LIKE '%__staging'")


@pytest.fixture
def mesh(tmp_path, capsys):
    return Mesh(tmp_path, capsys)


@pytest.fixture
def catalog(mesh):
    """The catalog product after one clean run."""
    mesh.catalog_product()
    assert mesh.run_catalog().code == 0
    return mesh


def assert_one_line_failure(run: Run, *parts: str) -> str:
    """MK-14: exit 1 and exactly one message line on stderr, containing every part."""
    assert run.code == 1
    lines = run.err.strip().splitlines()
    assert len(lines) == 1 and lines[0].startswith("meshkit: ")
    for part in parts:
        assert part in lines[0]
    return lines[0]


# --- the happy path ---------------------------------------------------------------------------


def test_a_clean_run_publishes_gates_and_logs_every_port(mesh):
    mesh.catalog_product()
    run = mesh.run_catalog()
    assert run.code == 0 and run.err == ""
    assert (
        mesh.sql_rows("catalog", "SELECT sku, unit_price, supplier_email FROM products_v2.products ORDER BY sku")
        == GOOD_PRODUCTS
    )
    # MK-30: one summary line per port.
    assert run.out.strip().splitlines() == ["products.products_v2.products v2.0.0: published 2, quarantined 1"]
    # MK-29: one ops.runs row per port.
    ((run_id, product, port, cid, version, started, finished, in_rows, pub, quar, status, error),) = mesh.sql_rows(
        "catalog", "SELECT * FROM ops.runs"
    )
    assert (product, port, cid, version) == ("products", "products_v2.products", "catalog-products-v2", "2.0.0")
    assert (in_rows, pub, quar, status, error) == (3, 2, 1, "published", None)
    assert started <= finished
    # The bad rows sit in quarantine, once per stage, under this run's id (MK-08, MK-17).
    assert mesh.sql_rows("catalog", 'SELECT run_id, rule FROM ops."products_v2__products__quarantine"') == [
        (run_id, "unit_price >=")
    ]
    assert mesh.sql_rows("catalog", 'SELECT run_id, rule FROM ops."acl__supplier_feed__quarantine"') == [
        (run_id, "price type")
    ]
    assert mesh.staging_schemas("catalog") == []


def test_a_consumer_reads_the_producer_only_through_its_contract(catalog):
    catalog.sales_product()
    run = catalog.run_sales()
    assert run.code == 0 and run.err == ""
    assert catalog.sql_rows("sales", "SELECT sku, unit_price FROM orders_v1.orders ORDER BY sku") == [
        ("A1", Decimal("1.50")), ("A2", Decimal("2.00")),
    ]  # fmt: skip
    assert run.out.strip() == "orders.orders_v1.orders v1.0.0: published 2, quarantined 0"


@pytest.mark.parametrize(
    "sql, named",
    [
        ("SELECT sku, unit_price FROM up_catalog.products_v2.products", "up_catalog"),  # the upstream's file
        ("SELECT 'A1' AS sku, count(*)::DECIMAL(10,2) AS unit_price FROM up_catalog.ops.runs", "up_catalog"),
        ("SELECT sku, price AS unit_price FROM read_csv('{root}/external/supplier_feed.csv')", "Permission"),
    ],
)
def test_a_transform_that_bypasses_its_input_ports_fails_and_publishes_nothing(catalog, sql, named):
    catalog.sales_product()
    assert catalog.run_sales().code == 0
    before = catalog.published("sales", "orders_v1")
    catalog.sql(catalog.sales, "orders.v1", "orders", sql.format(root=catalog.root))
    run = catalog.run_sales()
    assert_one_line_failure(run, "orders.orders_v1.orders", "orders.v1.odcs.yaml", "broke transform", named)  # MK-34
    assert catalog.published("sales", "orders_v1") == before
    assert catalog.staging_schemas("sales") == []


def test_an_empty_transform_result_publishes_an_empty_table(mesh):
    mesh.catalog_product()
    mesh.feed()  # header only
    run = mesh.run_catalog()
    assert run.code == 0
    assert mesh.sql_rows("catalog", "SELECT count(*) FROM products_v2.products") == [(0,)]
    assert mesh.sql_rows("catalog", "SELECT input_rows, published_rows, quarantined_rows, status FROM ops.runs") == [
        (0, 0, 0, "published")
    ]


# --- MK-14 on each failure kind: exit 1, one line, published unchanged, a failed ops.runs row ----


def test_a_lint_failure_stops_before_any_data_is_read(catalog):
    before = catalog.published("catalog", "products_v2")
    bad = PRODUCT_PROPS[:1] + [{**PRODUCT_PROPS[1], "logicalType": "bogus"}] + PRODUCT_PROPS[2:]
    catalog.contract(catalog.catalog, "products.v2.odcs.yaml", catalog_doc(2, props=bad))
    catalog.feed("A1,1.50,a@x.io", "A9,not-a-number,x@x.io")  # the ACL would quarantine A9 if it read this feed
    run = catalog.run_catalog()
    assert_one_line_failure(run, "products", "contract lint", "products.v2.odcs.yaml")  # MK-01: file and lint error
    assert catalog.published("catalog", "products_v2") == before
    assert catalog.sql_rows("catalog", 'SELECT count(*) FROM ops."acl__supplier_feed__quarantine"') == [
        (1,)
    ]  # feed unread
    ((port, *_),) = catalog.failed("catalog")
    assert port == "products_v2.products"


def test_a_policy_violation_is_refused_naming_the_contract_and_property(catalog):
    before = catalog.published("catalog", "products_v2")
    unclassified = [
        PRODUCT_PROPS[0],
        {k: v for k, v in PRODUCT_PROPS[1].items() if k != "classification"},
        PRODUCT_PROPS[2],
    ]
    catalog.contract(catalog.catalog, "products.v2.odcs.yaml", catalog_doc(2, props=unclassified))
    catalog.feed("A1,1.50,a@x.io", "A9,not-a-number,x@x.io")  # the ACL would quarantine A9 if it read this feed
    run = catalog.run_catalog()
    assert_one_line_failure(
        run, "products", "governance policy", "products.v2.odcs.yaml", "unit_price", "classification"
    )
    assert catalog.published("catalog", "products_v2") == before
    assert catalog.sql_rows("catalog", 'SELECT count(*) FROM ops."acl__supplier_feed__quarantine"') == [
        (1,)
    ]  # feed unread
    assert [r[0] for r in catalog.failed("catalog")] == ["products_v2.products"]


def test_a_contract_without_a_purpose_is_refused_before_any_data_is_read(catalog):
    before = catalog.published("catalog", "products_v2")
    catalog.contract(
        catalog.catalog, "products.v2.odcs.yaml", {**catalog_doc(2), "description": {"usage": "Join on sku."}}
    )
    catalog.feed("A1,1.50,a@x.io", "A9,not-a-number,x@x.io")  # the ACL would quarantine A9 if it read this feed
    run = catalog.run_catalog()
    assert_one_line_failure(
        run, "products", "governance policy", "products.v2.odcs.yaml", "description.purpose"
    )  # MK-37
    assert catalog.published("catalog", "products_v2") == before
    assert catalog.sql_rows("catalog", 'SELECT count(*) FROM ops."acl__supplier_feed__quarantine"') == [
        (1,)
    ]  # feed unread
    assert [r[0] for r in catalog.failed("catalog")] == ["products_v2.products"]


def test_a_missing_transform_file_is_refused_before_any_data_is_read(catalog):
    before = catalog.published("catalog", "products_v2")
    (catalog.catalog / "transform" / "products.v2" / "products.sql").unlink()
    catalog.feed("A1,1.50,a@x.io", "A9,not-a-number,x@x.io")  # the ACL would quarantine A9 if it read this feed
    run = catalog.run_catalog()
    assert_one_line_failure(
        run, "products", "governance policy", "products.v2.odcs.yaml", "transform/products.v2/products.sql"
    )  # MK-02
    assert catalog.published("catalog", "products_v2") == before
    assert catalog.sql_rows("catalog", 'SELECT count(*) FROM ops."acl__supplier_feed__quarantine"') == [
        (1,)
    ]  # feed unread


def test_a_broken_external_feed_fails_before_any_transform(catalog):
    before = catalog.published("catalog", "products_v2")
    catalog.feed("A1,1.50,a@x.io", header="sku,cost,email")  # the provider renamed 'price'
    run = catalog.run_catalog()
    assert_one_line_failure(
        run, "products", "supplier_feed", "supplier_feed.odcs.yaml", "external feed", "missing ['price']"
    )
    assert catalog.published("catalog", "products_v2") == before
    assert catalog.failed("catalog") == [("products_v2.products", 0, 0, 0, run.err.strip().removeprefix("meshkit: "))]


def test_a_transform_sql_error_quotes_the_file(catalog):
    before = catalog.published("catalog", "products_v2")
    catalog.sql(catalog.catalog, "products.v2", "products", "SELECT no_such_column FROM supplier_feed")
    run = catalog.run_catalog()
    assert_one_line_failure(
        run, "products.products_v2.products", "products.v2.odcs.yaml", "transform", "no_such_column", "products.sql"
    )
    assert catalog.published("catalog", "products_v2") == before
    assert [r[0] for r in catalog.failed("catalog")] == ["products_v2.products"]
    assert catalog.staging_schemas("catalog") == []


def test_a_transform_with_an_undeclared_column_fails_before_staging(catalog):
    before = catalog.published("catalog", "products_v2")
    catalog.sql(
        catalog.catalog,
        "products.v2",
        "products",
        "SELECT sku, price AS unit_price, email AS supplier_email, 1 AS extra FROM supplier_feed",
    )
    run = catalog.run_catalog()
    assert_one_line_failure(run, "products.products_v2.products", "column set", "extra ['extra']")  # MK-03
    assert catalog.published("catalog", "products_v2") == before
    assert catalog.staging_schemas("catalog") == []


def test_a_duplicate_primary_key_publishes_nothing(catalog):
    before = catalog.published("catalog", "products_v2")
    catalog.feed("A1,1.50,a@x.io", "A1,9.00,z@x.io")
    run = catalog.run_catalog()
    assert_one_line_failure(run, "products.products_v2.products", "primary key", "(sku)", "'A1'")  # MK-10
    assert catalog.published("catalog", "products_v2") == before
    assert [r[0] for r in catalog.failed("catalog")] == ["products_v2.products"]


def test_over_the_quarantine_threshold_fails_and_keeps_the_quarantined_rows(mesh):
    mesh.catalog_product()
    assert mesh.run_catalog().code == 0
    before = mesh.published("catalog", "products_v2")
    mesh.contract(mesh.catalog, "products.v2.odcs.yaml", catalog_doc(2, threshold=10))  # 1 of 3 rows is 33%
    run = mesh.run_catalog()
    assert_one_line_failure(run, "products.products_v2.products", "quarantine threshold", "1 of 3")  # MK-11
    assert mesh.published("catalog", "products_v2") == before
    (failed_run_id,) = mesh.sql_rows("catalog", "SELECT run_id FROM ops.runs WHERE status = 'failed'")[0]
    assert mesh.sql_rows(
        "catalog", f"""SELECT count(*) FROM ops."products_v2__products__quarantine" WHERE run_id = '{failed_run_id}'"""
    ) == [(1,)]  # the rows stay appended


def test_a_failing_contract_check_in_the_audit_publishes_nothing(mesh):
    mesh.catalog_product(quality=[NO_A5])
    assert mesh.run_catalog().code == 0
    before = mesh.published("catalog", "products_v2")
    mesh.feed(*FEED, "A5,5.00,e@x.io")
    run = mesh.run_catalog()
    assert_one_line_failure(
        run, "products.products_v2.products", "products.v2.odcs.yaml", "datacontract test", "no sku A5"
    )  # MK-13
    assert mesh.published("catalog", "products_v2") == before
    assert mesh.staging_schemas("catalog") == []
    assert [r[0] for r in mesh.failed("catalog")] == ["products_v2.products"]


def test_a_failed_audit_logs_zero_published_rows_and_the_counts_it_reached(mesh):
    mesh.catalog_product(quality=[NO_A5])
    mesh.feed(
        *FEED, "A5,5.00,e@x.io"
    )  # A3 dies at the ACL; A1, A2, A4, A5 reach the gate, A4 is quarantined, A5 trips the audit
    run = mesh.run_catalog()
    err = assert_one_line_failure(run, "datacontract test", "no sku A5")
    assert mesh.failed("catalog") == [("products_v2.products", 4, 0, 1, err.removeprefix("meshkit: "))]  # MK-29


def test_a_gate_failure_logs_zero_counts_even_though_its_quarantined_rows_stay(mesh):
    mesh.catalog_product(threshold=10)  # 1 of 3 rows is 33%
    run = mesh.run_catalog()
    err = assert_one_line_failure(run, "quarantine threshold", "1 of 3")
    assert mesh.failed("catalog") == [
        ("products_v2.products", 0, 0, 0, err.removeprefix("meshkit: "))
    ]  # MK-29: staging never finished
    assert mesh.sql_rows("catalog", 'SELECT count(*) FROM ops."products_v2__products__quarantine"') == [(1,)]


def test_a_staged_contract_that_is_never_published_logs_its_counts_with_zero_published(mesh):
    mesh.catalog_product(v1=True)
    mesh.feed(*FEED, "A5,5.00,e@x.io")
    mesh.sql(
        mesh.catalog, "products.v2", "products", "SELECT no_such_column FROM supplier_feed"
    )  # v1 is staged, v2 cannot be built
    assert mesh.run_catalog().code == 1
    assert [r[:4] for r in mesh.failed("catalog")] == [
        ("products_v1.products", 4, 0, 1),  # staged (4 rows in, A4 quarantined), never published
        ("products_v2.products", 0, 0, 0),  # failed in the build, before any row was counted
    ]  # MK-29


def test_an_upstream_that_breaks_its_contract_fails_the_consumer_before_its_transform(catalog):
    catalog.sales_product()
    assert catalog.run_sales().code == 0
    before = catalog.published("sales", "orders_v1")
    con = duckdb.connect(str(catalog.root / "warehouse" / "catalog.duckdb"))
    con.execute(
        "ALTER TABLE products_v2.products DROP COLUMN unit_price"
    )  # the producer's table drifts from its contract
    con.close()
    run = catalog.run_sales()
    assert_one_line_failure(
        run,
        "orders.products",
        "products.v2.odcs.yaml",
        "input conformance",
        "catalog-products-v2",
        "2.0.0",
        "unit_price",
    )
    assert catalog.published("sales", "orders_v1") == before
    assert [r[0] for r in catalog.failed("sales")] == ["orders_v1.orders"]


def test_a_missing_upstream_contract_file_fails_the_run_with_one_message(catalog):
    catalog.sales_product(
        inputs=[{"name": "products", "contract": "catalog/products/contracts/gone.odcs.yaml", "object": "products"}]
    )
    run = catalog.run_sales()
    assert_one_line_failure(run, "orders.products", "input conformance", "gone.odcs.yaml")
    assert [r[0] for r in catalog.failed("sales")] == ["orders_v1.orders"]


def test_republishing_an_upstream_restricted_column_less_restricted_is_refused(catalog):
    leaked = ORDER_PROPS + [prop("supplier_email", "string", "internal")]
    catalog.sales_product(props=leaked)
    catalog.sql(catalog.sales, "orders.v1", "orders", "SELECT sku, unit_price, supplier_email FROM products")
    run = catalog.run_sales()
    assert_one_line_failure(
        run, "orders", "restricted propagation", "supplier_email", "orders.v1.odcs.yaml", "products.v2.odcs.yaml"
    )  # MK-28
    assert catalog.sql_rows("sales", "SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'orders_v1'") == [(0,)]
    assert [r[0] for r in catalog.failed("sales")] == ["orders_v1.orders"]


def sales_republishing_supplier_email(catalog) -> None:
    catalog.sales_product(props=ORDER_PROPS + [prop("supplier_email", "string", "restricted", tags=["pii"])])
    catalog.sql(catalog.sales, "orders.v1", "orders", "SELECT sku, unit_price, supplier_email FROM products")


def test_another_domain_reads_a_restricted_column_as_its_sha256_digest(catalog):
    sales_republishing_supplier_email(catalog)
    assert catalog.run_sales().code == 0  # MK-24
    assert catalog.sql_rows("sales", "SELECT sku, supplier_email FROM orders_v1.orders ORDER BY sku") == [
        (sku, hashlib.sha256(email.encode()).hexdigest()) for sku, _, email in GOOD_PRODUCTS
    ]


def test_a_consumer_granted_in_the_upstream_roles_reads_the_restricted_column_in_clear(catalog):
    catalog.contract(
        catalog.catalog,
        "products.v2.odcs.yaml",
        catalog_doc(2, roles=[{"role": "sales.orders", "access": "restricted"}]),
    )
    sales_republishing_supplier_email(catalog)
    assert catalog.run_sales().code == 0
    assert catalog.sql_rows("sales", "SELECT sku, supplier_email FROM orders_v1.orders ORDER BY sku") == [
        (sku, email) for sku, _, email in GOOD_PRODUCTS
    ]


def test_the_same_input_name_declared_twice_is_refused(catalog):
    same = {"name": "products", "contract": CATALOG_V2_REL, "object": "products"}
    catalog.sales_product(inputs=[same, same])
    run = catalog.run_sales()
    assert_one_line_failure(run, "orders", "governance policy", "input 'products'")
    assert [r[0] for r in catalog.failed("sales")] == ["orders_v1.orders"]


def test_a_domain_database_locked_by_another_process_fails_with_a_storage_message(catalog):
    before = catalog.published("catalog", "products_v2")
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import duckdb, sys, time\n"
         f"con = duckdb.connect({str(catalog.root / 'warehouse' / 'catalog.duckdb')!r})\n"
         "print('ready', flush=True)\n"
         "time.sleep(60)"],
        stdout=subprocess.PIPE, text=True,
    )  # fmt: skip
    try:
        assert holder.stdout.readline().strip() == "ready"
        run = catalog.run_catalog()
    finally:
        holder.kill()
        holder.wait()
    assert_one_line_failure(run, "products", "storage", "catalog.duckdb")
    assert catalog.published("catalog", "products_v2") == before


# --- a product that writes two contracts -------------------------------------------------------


def test_contracts_publish_in_file_name_order_and_an_earlier_one_stays_published_when_a_later_one_fails(mesh):
    mesh.catalog_product(v1=True, quality=[NO_A5])
    assert mesh.run_catalog().code == 0
    assert mesh.published("catalog", "products_v1") == [("A1", Decimal("1.50")), ("A2", Decimal("2.00"))]
    v2_before = mesh.published("catalog", "products_v2")
    mesh.feed(*FEED, "A5,5.00,e@x.io")  # v1 takes it; v2's own check refuses it
    run = mesh.run_catalog()
    assert_one_line_failure(run, "products.products_v2.products", "products.v2.odcs.yaml", "datacontract test")
    assert mesh.published("catalog", "products_v1") == [
        ("A1", Decimal("1.50")),
        ("A2", Decimal("2.00")),
        ("A5", Decimal("5.00")),
    ]
    assert mesh.published("catalog", "products_v2") == v2_before
    published_line, failed_line = run.out.strip().splitlines()  # MK-30: one summary line per port
    assert published_line == "products.products_v1.products v1.0.0: published 3, quarantined 1"
    assert failed_line.startswith("products.products_v2.products v2.0.0: FAILED: ") and "no sku A5" in failed_line
    assert mesh.sql_rows("catalog", "SELECT port, status FROM ops.runs WHERE run_id = (SELECT run_id FROM ops.runs WHERE status = 'failed') ORDER BY port") == [
        ("products_v1.products", "published"), ("products_v2.products", "failed"),
    ]  # fmt: skip
    assert mesh.staging_schemas("catalog") == []


def test_every_contract_is_built_before_any_is_published(mesh):
    mesh.catalog_product(v1=True)
    assert mesh.run_catalog().code == 0
    before_v1, before_v2 = mesh.published("catalog", "products_v1"), mesh.published("catalog", "products_v2")
    mesh.feed(*FEED, "A5,5.00,e@x.io")  # v1 alone would publish A5 ...
    mesh.sql(
        mesh.catalog, "products.v2", "products", "SELECT no_such_column FROM supplier_feed"
    )  # ... but v2 cannot be built
    run = mesh.run_catalog()
    assert_one_line_failure(run, "products.products_v2.products", "transform")
    assert mesh.published("catalog", "products_v1") == before_v1  # the earlier contract was staged, never published
    assert mesh.published("catalog", "products_v2") == before_v2
    assert [r[0] for r in mesh.failed("catalog")] == ["products_v1.products", "products_v2.products"]
    assert mesh.staging_schemas("catalog") == []


# --- anything else is a meshkit bug: recorded, then re-raised ---------------------------------


def test_an_unexpected_exception_is_recorded_as_failed_and_re_raised(catalog, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("meshkit.gate.build_and_stage", boom)
    with pytest.raises(RuntimeError, match="boom"):
        catalog.run_catalog()
    ((port, *_, error),) = catalog.failed("catalog")
    assert port == "products_v2.products" and "boom" in error
