"""Governance policies: MK-02, MK-05, MK-21, MK-22, MK-23 and the duplicate-input-name edge case."""

import copy

import pytest
import yaml
from meshkit.contract import load
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product

from meshkit import policies

CSV_SERVER = {"server": "feed", "type": "local", "format": "csv", "path": "external/feed.csv"}

VALID = {
    "apiVersion": "v3.1.0",
    "kind": "DataContract",
    "id": "catalog-products",
    "version": "1.0.0",
    "status": "active",
    "domain": "catalog",
    "team": {"name": "catalog", "members": [{"username": "ana", "role": "owner"}]},
    "servers": [{"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb", "schema": "products_v1"}],
    "schema": [
        {
            "name": "products",
            "physicalName": "products",
            "properties": [
                {"name": "product_id", "logicalType": "integer", "primaryKey": True, "classification": "public"},
                {
                    "name": "email",
                    "logicalType": "string",
                    "classification": "restricted",
                    "customProperties": [{"property": "pii", "value": True}],
                },
            ],
        }
    ],
}


@pytest.fixture
def product(tmp_path) -> Product:
    d = tmp_path / "catalog" / "products"
    (d / "contracts").mkdir(parents=True)
    return Product(d)


def make(product: Product, name="products.v1.odcs.yaml", with_transform=True, **overrides):
    """Write a contract (VALID plus overrides) into the product and return it loaded."""
    doc = {**copy.deepcopy(VALID), **overrides}
    path = product.dir / "contracts" / name
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    if with_transform:
        for obj in doc["schema"]:
            t = product.transform_path(path, obj["name"])
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_text("SELECT 1")
    return load(path)


def with_props(**changes):
    """VALID's schema with `changes` applied to the 'email' property."""
    schema = copy.deepcopy(VALID["schema"])
    schema[0]["properties"][1].update(changes)
    return {"schema": schema}


def test_valid_contract_has_no_violations_and_enforce_passes(product):
    c = make(product)
    assert policies.ownership(product, c) == []
    assert policies.placement(product, c) == []
    assert policies.classification(c) == []
    assert policies.pii_restricted(c) == []
    assert policies.primary_key(c) == []
    assert policies.transforms_exist(product, c) == []
    assert policies.unique_input_names([c]) == []
    policies.enforce(product, [c])


@pytest.mark.parametrize("team", [None, {"name": "t", "members": [{"username": "bo", "role": "contributor"}]}])
def test_ownership_requires_a_team_member_with_role_owner(product, team):
    c = make(product, team=team)
    (msg,) = policies.ownership(product, c)
    assert "products.v1.odcs.yaml" in msg and "owner" in msg


def test_ownership_accepts_a_bare_member_list(product):
    c = make(product, team=[{"username": "ana", "role": "owner"}])
    assert policies.ownership(product, c) == []


def test_ownership_rejects_a_domain_that_differs_from_the_product_folder(product):
    c = make(product, domain="ordering")
    (msg,) = policies.ownership(product, c)
    assert "products.v1.odcs.yaml" in msg and "'ordering'" in msg and "'catalog'" in msg


def test_placement_requires_the_domains_duckdb_file(product):
    server = {**VALID["servers"][0], "database": "warehouse/ordering.duckdb"}
    c = make(product, servers=[server])
    (msg,) = policies.placement(product, c)
    assert "products.v1.odcs.yaml" in msg and "warehouse/catalog.duckdb" in msg


def test_placement_requires_a_duckdb_server(product):
    c = make(product, servers=[CSV_SERVER])
    (msg,) = policies.placement(product, c)
    assert "products.v1.odcs.yaml" in msg and "duckdb" in msg


def test_classification_missing_names_contract_and_property(product):
    c = make(product, **with_props(classification=None))
    (msg,) = policies.classification(c)
    assert "products.v1.odcs.yaml" in msg and "products.email" in msg


def test_classification_outside_the_allowed_set_names_the_property(product):
    c = make(product, **with_props(classification="secret-sauce"))
    (msg,) = policies.classification(c)
    assert "products.v1.odcs.yaml" in msg and "products.email" in msg and "secret-sauce" in msg


def test_pii_property_that_is_not_restricted_is_refused(product):
    c = make(product, **with_props(classification="internal"))
    (msg,) = policies.pii_restricted(c)
    assert "products.v1.odcs.yaml" in msg and "products.email" in msg and "restricted" in msg


def test_non_pii_property_may_use_any_classification(product):
    c = make(product, **with_props(classification="internal", customProperties=[]))
    assert policies.pii_restricted(c) == []


def test_port_without_a_primary_key_is_refused_naming_the_port(product):
    schema = copy.deepcopy(VALID["schema"])
    schema[0]["properties"][0]["primaryKey"] = False
    c = make(product, schema=schema)
    (msg,) = policies.primary_key(c)
    assert "products.v1.odcs.yaml" in msg and "'products'" in msg


def test_missing_transform_file_is_named(product):
    c = make(product, with_transform=False)
    (msg,) = policies.transforms_exist(product, c)
    assert "transform/products.v1/products.sql" in msg and "products.v1.odcs.yaml" in msg


def test_input_name_declared_twice_is_named_with_both_contracts(product):
    decl = lambda: [  # noqa: E731
        {"property": "inputs", "value": [{"name": "feed", "contract": "x/y/contracts/z.odcs.yaml", "object": "z"}]}
    ]
    a = make(product, name="products.v1.odcs.yaml", customProperties=decl())
    b = make(product, name="products.v2.odcs.yaml", customProperties=decl())
    (msg,) = policies.unique_input_names([a, b])
    assert "'feed'" in msg and "products.v1.odcs.yaml" in msg and "products.v2.odcs.yaml" in msg


def test_enforce_reports_every_violation_in_one_guarantee_broken(product):
    schema = copy.deepcopy(VALID["schema"])
    schema[0]["properties"][0]["primaryKey"] = False
    schema[0]["properties"][1]["classification"] = "internal"
    c = make(product, team=None, schema=schema, with_transform=False)
    with pytest.raises(GuaranteeBroken) as exc:
        policies.enforce(product, [c])
    text = str(exc.value)
    assert exc.value.product == "products"
    for part in ("owner", "primaryKey", "restricted", "transform/products.v1/products.sql"):
        assert part in text


def test_enforce_checks_acl_contracts_for_owner_and_pii_only(product):
    schema = [
        {
            "name": "feed",
            "physicalName": "feed",
            "properties": [
                {
                    "name": "contact",
                    "logicalType": "string",
                    "classification": "internal",
                    "customProperties": [{"property": "pii", "value": True}],
                },
            ],
        }
    ]
    acl = make(product, name="feed.odcs.yaml", servers=[CSV_SERVER], schema=schema, with_transform=False)
    with pytest.raises(GuaranteeBroken) as exc:
        policies.enforce(product, [acl])
    text = str(exc.value)
    assert "feed.contact" in text and "restricted" in text
    for output_only in ("primaryKey", "transform", "database"):
        assert output_only not in text  # no PK, no transform and a CSV server are fine for an ACL


def test_enforce_reports_two_servers_as_a_violation_not_a_crash(product):
    c = make(product, servers=[*VALID["servers"], CSV_SERVER])
    with pytest.raises(GuaranteeBroken) as exc:
        policies.enforce(product, [c])
    assert "products.v1.odcs.yaml" in str(exc.value) and "exactly one server" in str(exc.value)


# --- pii_propagation (MK-28) -------------------------------------------------------------------


@pytest.fixture
def upstream(tmp_path):
    """An ordering contract whose 'customers.email' is pii."""
    d = Product(tmp_path / "ordering" / "customers")
    (d.dir / "contracts").mkdir(parents=True)
    doc = copy.deepcopy(VALID)
    doc.update(id="ordering-customers", domain="ordering")
    doc["schema"][0].update(name="customers", physicalName="customers")
    path = d.dir / "contracts" / "customers.v1.odcs.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    return {"customers": (load(path), "customers")}


def test_republishing_a_pii_column_without_the_flag_names_both_contracts_and_the_column(product, upstream):
    own = make(product, **with_props(customProperties=[]))
    (msg,) = policies.pii_propagation([own], upstream)
    assert "products.v1.odcs.yaml" in msg
    assert "customers.v1.odcs.yaml" in msg and "ordering-customers" in msg
    assert "email" in msg


def test_republishing_a_pii_column_declared_pii_passes(product, upstream):
    assert policies.pii_propagation([make(product)], upstream) == []


def test_renamed_pii_column_is_not_tracked(product, upstream):
    own = make(product, **with_props(name="contact", customProperties=[]))
    assert policies.pii_propagation([own], upstream) == []


def test_non_pii_upstream_column_may_be_republished_freely(product, upstream):
    own = make(product, **with_props(name="product_id", customProperties=[]))
    assert policies.pii_propagation([own], upstream) == []


def test_pii_names_come_from_the_pii_flag_not_from_the_restricted_classification(product, tmp_path):
    """A restricted upstream column that is not pii does not force the consumer to declare pii."""
    d = Product(tmp_path / "ordering" / "customers")
    (d.dir / "contracts").mkdir(parents=True)
    doc = copy.deepcopy(VALID)
    doc.update(id="ordering-customers", domain="ordering")
    doc["schema"][0].update(name="customers", physicalName="customers")
    del doc["schema"][0]["properties"][1]["customProperties"]  # email: restricted, not pii
    path = d.dir / "contracts" / "customers.v1.odcs.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    upstream = {"customers": (load(path), "customers")}
    own = make(product, **with_props(customProperties=[]))  # republished 'email' without the pii flag
    assert policies.pii_propagation([own], upstream) == []
