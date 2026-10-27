"""acl.bind against a real CSV and DuckDB file: MK-15, MK-16, MK-17, MK-18, MK-24 (ACL path)."""

import json
from datetime import datetime
from pathlib import Path

import duckdb
import pytest
import yaml
from meshkit.contract import InputDecl
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product
from meshkit.records import RunContext

from meshkit import acl

RUN = RunContext("run1", datetime(2026, 10, 25, 12, 0, 0), datetime(2026, 10, 25, 11, 59, 0))
CONTRACT_REL = "catalog/products/contracts/supplier_feed.odcs.yaml"
CSV_REL = "external/supplier_feed.csv"
DECL = InputDecl("supplier_feed", CONTRACT_REL, "supplier_feed")
HEADER = "sku,price,qty,email"
PROPS = [
    {"name": "sku", "logicalType": "string", "required": True},
    {"name": "price", "logicalType": "number", "physicalType": "DECIMAL(10,2)", "logicalTypeOptions": {"minimum": 0}},
    {"name": "qty", "logicalType": "integer"},
    {"name": "email", "logicalType": "string", "customProperties": [{"property": "pii", "value": True}]},
]  # fmt: skip


class Mesh:
    """Mesh root = tmp_path; the consumer product is catalog/products with its domain database."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path
        self.product = Product(tmp_path / "catalog" / "products")
        self.csv = tmp_path / CSV_REL
        self.con = duckdb.connect(str(tmp_path / "catalog.duckdb"))

    def contract(self, **top):
        doc = {
            "apiVersion": "v3.1.0", "kind": "DataContract", "id": "catalog-supplier-feed", "version": "1.0.0",
            "status": "active", "domain": "catalog",
            "servers": [{"server": "feed", "type": "local", "format": "csv", "path": CSV_REL}],
            "schema": [{"name": "supplier_feed", "properties": PROPS}],
            **top,
        }  # fmt: skip
        path = self.root / CONTRACT_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(doc, sort_keys=False))

    def feed(self, *lines: str, header: str = HEADER):
        self.csv.parent.mkdir(parents=True, exist_ok=True)
        self.csv.write_text("\n".join([header, *lines]) + "\n")

    def bind(self):
        return acl.bind(self.con, self.product, DECL, RUN)

    def view(self):
        return self.con.execute('SELECT * FROM "supplier_feed" ORDER BY sku').fetchall()

    def quarantine(self):
        return self.con.execute(
            'SELECT run_id, audit_ts, rule, reason, payload::VARCHAR FROM ops."acl__supplier_feed__quarantine" '
            "ORDER BY rule, reason"
        ).fetchall()

    def views(self):
        return self.con.execute("SELECT view_name FROM duckdb_views() WHERE NOT internal").fetchall()


@pytest.fixture
def mesh(tmp_path):
    m = Mesh(tmp_path)
    m.contract()
    yield m
    m.con.close()


def broken(mesh) -> GuaranteeBroken:
    with pytest.raises(GuaranteeBroken) as exc:
        mesh.bind()
    return exc.value


# --- MK-15: typed view ----------------------------------------------------------------------


def test_the_view_holds_the_contract_columns_cast_to_their_declared_types(mesh):
    mesh.feed("ABC,1.50,3,a@x.io", "DEF,2.00,4,b@x.io")
    result = mesh.bind()
    types = dict(mesh.con.execute('SELECT column_name, column_type FROM (DESCRIBE "supplier_feed")').fetchall())
    assert list(types.items()) == [
        ("sku", "VARCHAR"), ("price", "DECIMAL(10,2)"), ("qty", "BIGINT"), ("email", "VARCHAR"),
    ]  # fmt: skip  # physicalType wins for price; qty takes the integer default
    assert mesh.view() == [("ABC", 1.5, 3, "a@x.io"), ("DEF", 2.0, 4, "b@x.io")]
    assert (result.name, result.accepted, result.quarantined) == ("supplier_feed", 2, 0)


# --- MK-18 / MK-16: fail before any transform -----------------------------------------------


def test_a_missing_file_fails_naming_the_path(mesh):
    err = broken(mesh)
    assert err.guarantee == "external feed"
    assert err.product == "products" and err.contract == mesh.root / CONTRACT_REL
    assert CSV_REL in err.detail
    assert mesh.views() == []


def test_a_missing_header_column_fails_listing_expected_and_found(mesh):
    mesh.feed("ABC,3,a@x.io", header="sku,qty,email")  # 'price' renamed away by the provider
    err = broken(mesh)
    assert err.guarantee == "external feed"
    assert "missing ['price']" in err.detail
    assert "expected ['sku', 'price', 'qty', 'email']" in err.detail
    assert "found ['sku', 'qty', 'email']" in err.detail
    assert mesh.views() == []


def test_an_extra_header_column_warns_naming_it_and_is_ignored(mesh, capsys):
    mesh.feed("ABC,1.50,3,a@x.io,surprise", header=HEADER + ",provider_note")
    mesh.bind()
    err = capsys.readouterr().err
    assert err.startswith("meshkit: warning: ") and "provider_note" in err
    assert [r[0] for r in mesh.con.execute('DESCRIBE "supplier_feed"').fetchall()] == ["sku", "price", "qty", "email"]
    assert mesh.view() == [("ABC", 1.5, 3, "a@x.io")]


def test_an_untyped_property_is_kept_as_text_and_never_quarantined(mesh):
    mesh.contract(schema=[{"name": "supplier_feed", "properties": [*PROPS[:3], {"name": "email"}]}])
    mesh.feed("ABC,1.50,3,not an email")
    result = mesh.bind()
    types = dict(mesh.con.execute('SELECT column_name, column_type FROM (DESCRIBE "supplier_feed")').fetchall())
    assert types["email"] == "VARCHAR"
    assert mesh.view() == [("ABC", 1.5, 3, "not an email")]
    assert (result.accepted, result.quarantined) == (1, 0)


def test_a_property_of_unknown_logical_type_without_a_physical_type_fails_before_any_view(mesh):
    mesh.contract(schema=[{"name": "supplier_feed", "properties": [*PROPS[:2], {"name": "qty", "logicalType": "array"}, PROPS[3]]}])  # fmt: skip
    mesh.feed("ABC,1.50,3,a@x.io")
    err = broken(mesh)
    assert err.guarantee == "column type"
    assert "qty" in err.detail and "array" in err.detail and "physicalType" in err.detail
    assert mesh.views() == []


# --- MK-17: quarantine ----------------------------------------------------------------------


def test_a_non_castable_value_is_quarantined_with_its_raw_value_and_excluded(mesh):
    mesh.feed("ABC,1.50,3,a@x.io", "DEF,2.00,many,b@x.io")
    result = mesh.bind()
    ((run_id, audit_ts, rule, reason, payload),) = mesh.quarantine()
    assert (run_id, audit_ts) == ("run1", RUN.audit_ts)
    assert rule == "qty type" and reason == "qty must be a integer"
    assert json.loads(payload)["qty"] == "many" and json.loads(payload)["sku"] == "DEF"
    assert mesh.view() == [("ABC", 1.5, 3, "a@x.io")]
    assert (result.accepted, result.quarantined) == (1, 1)


def test_rule_violations_are_quarantined_with_the_first_violated_rule(mesh):
    mesh.feed("ABC,1.50,3,a@x.io", ",2.00,4,b@x.io", "GHI,-1.00,5,c@x.io")  # null required sku; negative price
    result = mesh.bind()
    assert [(r[2], r[3]) for r in mesh.quarantine()] == [
        ("price >=", "price must be >= 0"), ("sku not_null", "sku must not be null"),
    ]  # fmt: skip
    assert mesh.view() == [("ABC", 1.5, 3, "a@x.io")]
    assert (result.accepted, result.quarantined) == (1, 2)


def test_a_cast_failure_is_reported_before_the_contracts_row_rules(mesh):
    mesh.feed("ABC,cheap,3,a@x.io")  # price cannot be cast, so it is null: 'price type', not a rule on null
    mesh.bind()
    assert [r[2] for r in mesh.quarantine()] == ["price type"]


def test_a_quarantined_pii_value_is_stored_as_its_sha256_hex(mesh):
    mesh.feed("ABC,-1.00,3,a@x.io")
    mesh.bind()
    ((*_, payload),) = mesh.quarantine()
    email = json.loads(payload)["email"]
    expected = mesh.con.execute("SELECT sha256('a@x.io')").fetchone()[0]
    assert email == expected and len(email) == 64


# --- MK-18: breaker -------------------------------------------------------------------------


def test_a_quarantine_share_over_the_threshold_fails_keeping_the_quarantined_rows(mesh):
    mesh.contract(customProperties=[{"property": "quarantine_threshold_pct", "value": 20}])
    mesh.feed("ABC,1.50,3,a@x.io", "DEF,2.00,x,b@x.io", "GHI,3.00,5,c@x.io", "JKL,4.00,y,d@x.io")  # 2 of 4 = 50%
    err = broken(mesh)
    assert err.guarantee == "quarantine threshold"
    assert "2 of 4" in err.detail
    assert len(mesh.quarantine()) == 2
    assert mesh.views() == []


def test_a_share_just_above_the_threshold_fails(mesh):
    mesh.contract(customProperties=[{"property": "quarantine_threshold_pct", "value": 24}])
    mesh.feed("ABC,1.50,3,a@x.io", "DEF,2.00,x,b@x.io", "GHI,3.00,5,c@x.io", "JKL,4.00,6,d@x.io")  # 1 of 4 = 25%
    err = broken(mesh)
    assert err.guarantee == "quarantine threshold"
    assert "1 of 4" in err.detail
    assert len(mesh.quarantine()) == 1
    assert mesh.views() == []


def test_a_share_exactly_at_the_threshold_does_not_fail(mesh):
    mesh.contract(customProperties=[{"property": "quarantine_threshold_pct", "value": 25}])
    mesh.feed("ABC,1.50,3,a@x.io", "DEF,2.00,x,b@x.io", "GHI,3.00,5,c@x.io", "JKL,4.00,6,d@x.io")  # 1 of 4 = 25%
    assert mesh.bind().quarantined == 1
