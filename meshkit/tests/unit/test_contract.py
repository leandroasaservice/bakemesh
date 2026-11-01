"""Contract loading with datacontract-cli's ODCS model: MK-11 (threshold), MK-15 (is_acl),
MK-19 (inputs), MK-23 (pii tag), MK-24 (restricted, grants), MK-25 (superseded_by), MK-33 (frequency),
MK-35 (one server)."""

from datetime import timedelta
from pathlib import Path

import pytest
import yaml
from meshkit.contract import InputDecl, is_pii, is_restricted, load
from meshkit.errors import GuaranteeBroken

DUCKDB_SERVER = {
    "server": "local",
    "type": "duckdb",
    "database": "warehouse/catalog.duckdb",
    "schema": "products_v1",
}
CSV_SERVER = {"server": "feed", "type": "local", "format": "csv", "path": "external/feed.csv"}


def write_contract(tmp_path: Path, name="products.v1.odcs.yaml", **overrides) -> Path:
    doc = {
        "apiVersion": "v3.1.0",
        "kind": "DataContract",
        "id": "catalog-products",
        "name": "products",
        "version": "1.4.2",
        "status": "active",
        "domain": "catalog",
        "servers": [DUCKDB_SERVER],
        "schema": [
            {
                "name": "products",
                "physicalName": "products",
                "properties": [
                    {"name": "product_id", "logicalType": "integer", "primaryKey": True},
                    {
                        "name": "email",
                        "logicalType": "string",
                        "classification": "restricted",
                        "tags": ["pii"],
                    },
                    {"name": "name", "logicalType": "string", "classification": "public"},
                ],
            }
        ],
    }
    doc.update(overrides)
    path = tmp_path / name
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    return path


def test_exposes_id_version_major_status_and_domain(tmp_path):
    c = load(write_contract(tmp_path))
    assert (c.id, c.version, c.major, c.status, c.domain) == (
        "catalog-products",
        "1.4.2",
        1,
        "active",
        "catalog",
    )
    assert c.path == tmp_path / "products.v1.odcs.yaml"


def test_major_is_the_first_semver_component(tmp_path):
    assert load(write_contract(tmp_path, version="12.0.1")).major == 12


def test_duckdb_server_is_not_an_acl_contract(tmp_path):
    c = load(write_contract(tmp_path))
    assert c.is_acl is False
    assert (c.server.type, c.server.database, c.server.schema_) == (
        "duckdb",
        "warehouse/catalog.duckdb",
        "products_v1",
    )


def test_local_csv_server_is_an_acl_contract(tmp_path):
    c = load(write_contract(tmp_path, servers=[CSV_SERVER]))
    assert c.is_acl is True
    assert c.server.path == "external/feed.csv"


def test_absent_threshold_defaults_to_100(tmp_path):
    assert load(write_contract(tmp_path)).threshold_pct == 100


def test_declared_threshold_is_read_as_a_float(tmp_path):
    custom = [{"property": "quarantine_threshold_pct", "value": 5}]
    c = load(write_contract(tmp_path, customProperties=custom))
    assert c.threshold_pct == 5.0
    assert isinstance(c.threshold_pct, float)


def test_inputs_list_is_parsed_into_declarations(tmp_path):
    inputs = [
        {"name": "transactions", "contract": "ordering/t/contracts/t.v1.odcs.yaml", "object": "transactions"},
        {"name": "feed", "contract": "catalog/p/contracts/feed.odcs.yaml", "object": "feed"},
    ]
    c = load(write_contract(tmp_path, customProperties=[{"property": "inputs", "value": inputs}]))
    assert c.inputs() == [
        InputDecl("transactions", "ordering/t/contracts/t.v1.odcs.yaml", "transactions"),
        InputDecl("feed", "catalog/p/contracts/feed.odcs.yaml", "feed"),
    ]


def test_no_inputs_property_means_no_declarations(tmp_path):
    assert load(write_contract(tmp_path)).inputs() == []


def test_pii_is_read_per_property_from_its_tags(tmp_path):
    obj = load(write_contract(tmp_path)).object("products")
    by_name = {p.name: p for p in obj.properties}
    assert [is_pii(by_name[n]) for n in ("product_id", "email", "name")] == [False, True, False]


@pytest.mark.parametrize("tags", [["PII"], ["Pii"], ["finance", "pii"]])
def test_pii_tag_is_matched_case_insensitively_among_other_tags(tmp_path, tags):
    doc = yaml.safe_load(write_contract(tmp_path).read_text())
    doc["schema"][0]["properties"][1]["tags"] = tags
    (tmp_path / "products.v1.odcs.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    assert is_pii(load(tmp_path / "products.v1.odcs.yaml").object("products").properties[1])


def test_restricted_is_read_per_property_from_its_classification(tmp_path):
    obj = load(write_contract(tmp_path)).object("products")
    assert [is_restricted(p) for p in obj.properties] == [False, True, False]


def test_a_role_with_restricted_access_grants_that_consumer_only(tmp_path):
    roles = [
        {"role": "marketing.campaign_audience", "access": "restricted"},
        {"role": "procurement.supply_risk", "access": "read"},
    ]
    c = load(write_contract(tmp_path, roles=roles))
    assert c.grants_restricted("marketing.campaign_audience")
    assert not c.grants_restricted("procurement.supply_risk")
    assert not c.grants_restricted("recommendations.next_cookie")


def test_no_roles_grants_no_one(tmp_path):
    assert not load(write_contract(tmp_path)).grants_restricted("marketing.campaign_audience")


def test_two_servers_break_placement_naming_the_contract(tmp_path):
    path = write_contract(tmp_path, servers=[DUCKDB_SERVER, CSV_SERVER])
    c = load(path)
    with pytest.raises(GuaranteeBroken) as exc:
        c.server
    assert exc.value.guarantee == "placement"
    assert exc.value.contract == path


def test_custom_and_superseded_by_read_top_level_custom_properties(tmp_path):
    custom = [{"property": "superseded_by", "value": "catalog/p/contracts/products.v2.odcs.yaml"}]
    c = load(write_contract(tmp_path, customProperties=custom))
    assert c.custom("superseded_by") == "catalog/p/contracts/products.v2.odcs.yaml"
    assert c.superseded_by == "catalog/p/contracts/products.v2.odcs.yaml"
    assert c.custom("missing", 7) == 7


def test_objects_and_object_lookup_by_name(tmp_path):
    c = load(write_contract(tmp_path))
    assert [o.name for o in c.objects()] == ["products"]
    assert c.object("products").physicalName == "products"
    with pytest.raises(KeyError):
        c.object("nope")


def sla(value, unit):
    return {"slaProperties": [{"property": "frequency", "value": value, "unit": unit}]}


@pytest.mark.parametrize(
    "value, unit, expected",
    [(1, "day", timedelta(days=1)), (2, "h", timedelta(hours=2))],
    ids=["1-day", "2-h"],
)
def test_frequency_reads_the_sla_frequency_as_a_timedelta(tmp_path, value, unit, expected):
    assert load(write_contract(tmp_path, **sla(value, unit))).frequency == expected


def test_frequency_is_none_for_a_unit_mk33_does_not_know(tmp_path):
    assert load(write_contract(tmp_path, **sla(1, "fortnight"))).frequency is None


def test_frequency_is_none_without_an_sla_frequency(tmp_path):
    assert load(write_contract(tmp_path)).frequency is None
    other = {"slaProperties": [{"property": "retention", "value": 3, "unit": "y"}]}
    assert load(write_contract(tmp_path, name="other.odcs.yaml", **other)).frequency is None


SPELLINGS = {
    "minutes": ["min", "minute", "minutes"],
    "hours": ["h", "hour", "hours"],
    "days": ["d", "day", "days"],
    "weeks": ["w", "week", "weeks"],
}


def test_frequency_maps_every_mk33_unit_spelling_in_any_case(tmp_path):
    for unit, spellings in SPELLINGS.items():
        for spelling in spellings:
            for written in (spelling, spelling.upper()):
                path = write_contract(tmp_path, name=f"{written}.odcs.yaml", **sla(3, written))
                assert load(path).frequency == timedelta(**{unit: 3}), written


def test_frequency_is_none_for_a_value_that_is_not_a_number(tmp_path):
    assert load(write_contract(tmp_path, name="daily.odcs.yaml", **sla("daily", "day"))).frequency is None
    no_value = {"slaProperties": [{"property": "frequency", "unit": "day"}]}
    assert load(write_contract(tmp_path, name="none.odcs.yaml", **no_value)).frequency is None
    assert load(write_contract(tmp_path, name="half.odcs.yaml", **sla(0.5, "day"))).frequency == timedelta(hours=12)
