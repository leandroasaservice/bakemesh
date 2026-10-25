"""MK-01: datacontract lint on every contract, failures named by file and lint check."""

import pytest
import yaml

from meshkit.errors import GuaranteeBroken
from meshkit.lint import lint_all

VALID = {
    "apiVersion": "v3.1.0",
    "kind": "DataContract",
    "id": "catalog-products",
    "version": "1.0.0",
    "status": "active",
    "servers": [
        {"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb", "schema": "products_v1"}
    ],
    "schema": [
        {
            "name": "products",
            "physicalName": "products",
            "properties": [{"name": "product_id", "logicalType": "integer", "primaryKey": True}],
        }
    ],
}


def write(tmp_path, name, doc):
    path = tmp_path / name
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    return path


def test_valid_contracts_pass(tmp_path):
    a = write(tmp_path, "a.odcs.yaml", VALID)
    b = write(tmp_path, "b.odcs.yaml", VALID)
    lint_all([a, b])


def test_contract_without_api_version_fails_naming_file_and_lint_check(tmp_path):
    bad = write(tmp_path, "products.v1.odcs.yaml", {k: v for k, v in VALID.items() if k != "apiVersion"})
    with pytest.raises(GuaranteeBroken) as exc:
        lint_all([bad])
    assert exc.value.guarantee == "contract lint"
    assert exc.value.contract == bad
    assert "products.v1.odcs.yaml: Check Data Contract:" in exc.value.detail


def test_schema_violation_names_the_file_and_the_offending_field(tmp_path):
    doc = yaml.safe_load(yaml.safe_dump(VALID))
    doc["schema"][0]["properties"][0]["logicalType"] = "bogus"
    bad = write(tmp_path, "products.v1.odcs.yaml", doc)
    with pytest.raises(GuaranteeBroken) as exc:
        lint_all([bad])
    assert "products.v1.odcs.yaml" in str(exc.value)
    assert "Check that data contract is valid against ODCS v3.1.0" in str(exc.value)
    assert "logicalType: 'bogus'" in str(exc.value)


def test_every_failing_contract_is_collected_and_valid_ones_are_not_named(tmp_path):
    ok = write(tmp_path, "ok.odcs.yaml", VALID)
    bad1 = write(tmp_path, "bad1.odcs.yaml", {k: v for k, v in VALID.items() if k != "apiVersion"})
    bad2 = write(tmp_path, "bad2.odcs.yaml", {k: v for k, v in VALID.items() if k != "apiVersion"})
    with pytest.raises(GuaranteeBroken) as exc:
        lint_all([bad1, ok, bad2])
    text = str(exc.value)
    assert "bad1.odcs.yaml" in text and "bad2.odcs.yaml" in text and "ok.odcs.yaml" not in text
