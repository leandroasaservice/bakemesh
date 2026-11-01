"""Governance policies: MK-02, MK-05, MK-21, MK-22, MK-23, MK-28, MK-35 (placement), MK-36 (input names), MK-37
(purpose) and MK-38 (column descriptions)."""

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
    "description": {"purpose": "One row per cookie on the menu."},
    "team": {"name": "catalog", "members": [{"username": "ana", "role": "owner"}]},
    "servers": [{"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb", "schema": "products_v1"}],
    "schema": [
        {
            "name": "products",
            "physicalName": "products",
            "properties": [
                {
                    "name": "product_id",
                    "logicalType": "integer",
                    "primaryKey": True,
                    "classification": "public",
                    "description": "The cookie's id.",
                },
                {
                    "name": "email",
                    "logicalType": "string",
                    "classification": "restricted",
                    "tags": ["pii"],
                    "description": "The baker's contact address.",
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
    assert policies.purpose(c) == []
    assert policies.described(c) == []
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


@pytest.mark.parametrize("tags", [["pii"], ["PII"]])
def test_pii_property_that_is_not_restricted_is_refused(product, tags):
    c = make(product, **with_props(classification="internal", tags=tags))
    (msg,) = policies.pii_restricted(c)
    assert "products.v1.odcs.yaml" in msg and "products.email" in msg and "restricted" in msg


def test_non_pii_property_may_use_any_classification(product):
    c = make(product, **with_props(classification="internal", tags=[]))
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
                    "tags": ["pii"],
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


# --- purpose (MK-37) and column descriptions (MK-38) -----------------------------------------


def refused(product, contracts) -> str:
    with pytest.raises(GuaranteeBroken) as exc:
        policies.enforce(product, contracts)
    assert exc.value.guarantee == "governance policy"
    return str(exc.value)


@pytest.mark.parametrize(
    "description",
    [None, {"usage": "Join on product_id."}, {"purpose": "   "}],
    ids=["no-description", "usage-only", "blank-purpose"],
)
def test_mk37_refuses_an_output_contract_without_a_non_blank_purpose(product, description):
    c = make(product, description=description)
    assert "broke governance policy" in (text := refused(product, [c]))
    assert "products.v1.odcs.yaml" in text and "description.purpose" in text


def test_mk37_accepts_a_one_sentence_purpose(product):
    c = make(product, description={"purpose": "One row per sale."})
    assert policies.purpose(c) == []
    policies.enforce(product, [c])


def test_enforce_reports_mk37_with_an_earlier_policy_in_one_message(product):
    c = make(product, description=None, **with_props(classification=None))
    text = refused(product, [c])
    assert "description.purpose" in text  # MK-37
    assert "'products.email' has no classification" in text  # MK-22, in the same message


def test_enforce_does_not_apply_mk37_or_mk38_to_acl_contracts(product):
    schema = [{"name": "feed", "physicalName": "feed", "properties": [{"name": "sku", "logicalType": "string"}]}]
    acl = make(product, name="feed.odcs.yaml", servers=[CSV_SERVER], schema=schema, description=None)
    policies.enforce(product, [acl])


@pytest.mark.parametrize("change", [{}, {"description": ""}, {"description": "  "}], ids=["missing", "empty", "blank"])
def test_mk38_refuses_an_undescribed_property_naming_it(product, change):
    schema = copy.deepcopy(VALID["schema"])
    schema[0]["name"] = schema[0]["physicalName"] = "customers"
    schema[0]["properties"][0] = {"name": "customer_id", "logicalType": "integer", "primaryKey": True,
                                  "classification": "public", **change}  # fmt: skip
    c = make(product, schema=schema)
    text = refused(product, [c])
    assert "broke governance policy" in text
    assert "products.v1.odcs.yaml" in text and "customers.customer_id" in text


def test_mk38_names_every_undescribed_property_in_one_message(product):
    schema = copy.deepcopy(VALID["schema"])
    for prop in schema[0]["properties"]:
        del prop["description"]
    schema[0]["properties"].append({"name": "name", "logicalType": "string", "classification": "public"})
    text = refused(product, [make(product, schema=schema)])
    for name in ("products.product_id", "products.email", "products.name"):
        assert name in text


def test_mk38_accepts_a_contract_whose_properties_are_all_described(product):
    c = make(product)
    assert policies.described(c) == []
    policies.enforce(product, [c])


# --- restricted_propagation (MK-28) ------------------------------------------------------------


def upstream_with(tmp_path, **email_changes):
    """An ordering contract whose 'customers.email' is VALID's (restricted, tagged pii) plus `email_changes`."""
    d = Product(tmp_path / "ordering" / "customers")
    (d.dir / "contracts").mkdir(parents=True, exist_ok=True)
    doc = copy.deepcopy(VALID)
    doc.update(id="ordering-customers", domain="ordering")
    doc["schema"][0].update(name="customers", physicalName="customers")
    doc["schema"][0]["properties"][1].update(email_changes)
    path = d.dir / "contracts" / "customers.v1.odcs.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    return {"customers": (load(path), "customers")}


@pytest.fixture
def upstream(tmp_path):
    return upstream_with(tmp_path)


def test_republishing_a_restricted_column_less_restricted_names_both_contracts_and_the_column(product, upstream):
    own = make(product, **with_props(classification="internal", tags=[]))
    (msg,) = policies.restricted_propagation([own], upstream)
    assert "products.v1.odcs.yaml" in msg
    assert "customers.v1.odcs.yaml" in msg and "ordering-customers" in msg
    assert "email" in msg and "'internal'" in msg and "'restricted'" in msg


def test_republishing_a_restricted_column_as_restricted_passes(product, upstream):
    assert policies.restricted_propagation([make(product)], upstream) == []


def test_renamed_restricted_column_is_not_tracked(product, upstream):
    own = make(product, **with_props(name="contact", classification="internal", tags=[]))
    assert policies.restricted_propagation([own], upstream) == []


def test_an_internal_upstream_column_may_be_republished_as_public(product, tmp_path):
    """Only restricted sets a floor: the same name may mean different things (a customer's city, a franchise's)."""
    upstream = upstream_with(tmp_path, classification="internal", tags=[])
    own = make(product, **with_props(classification="public", tags=[]))
    assert policies.restricted_propagation([own], upstream) == []


def test_the_floor_comes_from_the_restricted_classification_not_from_the_pii_tag(product, tmp_path):
    """A restricted upstream column that is not tagged pii still cannot be republished less restricted."""
    upstream = upstream_with(tmp_path, tags=[])
    own = make(product, **with_props(classification="internal", tags=[]))
    (msg,) = policies.restricted_propagation([own], upstream)
    assert "email" in msg
