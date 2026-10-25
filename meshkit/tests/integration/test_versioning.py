"""versioning.check and ``python -m meshkit.versioning --before/--after`` against real datacontract-cli: MK-31."""

import copy
import subprocess
import sys

import pytest
import yaml

from meshkit import versioning

BASE = {
    "apiVersion": "v3.1.0",
    "kind": "DataContract",
    "id": "catalog-products",
    "version": "1.0.0",
    "status": "active",
    "domain": "catalog",
    "servers": [
        {"server": "local", "type": "duckdb", "database": "warehouse/catalog.duckdb", "schema": "products_v1"}
    ],
    "schema": [
        {
            "name": "products",
            "physicalName": "products",
            "properties": [
                {"name": "sku", "logicalType": "string", "primaryKey": True},
                {"name": "unit_price", "logicalType": "number"},
            ],
        }
    ],
}
PRICE = "schema.products.properties.unit_price"


def write(tmp_path, name, doc):
    path = tmp_path / name
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    return path


def edited(version, change):
    doc = copy.deepcopy(BASE)
    doc["version"] = version
    change(doc["schema"][0]["properties"])
    return doc


def remove_price(props):
    props.pop()  # a consumer reading unit_price breaks


def add_column(props):
    props.append({"name": "currency", "logicalType": "string"})


@pytest.fixture
def before(tmp_path):
    return write(tmp_path, "before.odcs.yaml", BASE)


def test_a_removed_property_with_the_same_major_fails_and_lists_it(tmp_path, before, capsys):
    after = write(tmp_path, "after.odcs.yaml", edited("1.1.0", remove_price))
    assert versioning.main(["--before", str(before), "--after", str(after)]) == 1
    out = capsys.readouterr().out
    assert PRICE in out
    assert "NOT allowed (major stays 1)" in out
    report = versioning.check(before, after)
    assert not report.ok and not report.major_bumped
    assert len(report.breaking) == 1 and PRICE in report.breaking[0]


def test_the_same_change_with_a_major_bump_passes_and_marks_the_entry_allowed(tmp_path, before, capsys):
    after = write(tmp_path, "after.odcs.yaml", edited("2.0.0", remove_price))
    assert versioning.main(["--before", str(before), "--after", str(after)]) == 0
    (line,) = [line for line in capsys.readouterr().out.splitlines() if PRICE in line]
    assert "allowed (major 1 → 2)" in line
    report = versioning.check(before, after)
    assert report.ok and report.major_bumped and len(report.breaking) == 1


def test_an_additive_change_with_the_same_major_passes(tmp_path, before, capsys):
    after = write(tmp_path, "after.odcs.yaml", edited("1.1.0", add_column))
    assert versioning.main(["--before", str(before), "--after", str(after)]) == 0
    assert versioning.check(before, after).breaking == []
    assert "no breaking changes" in capsys.readouterr().out


def test_python_dash_m_exits_non_zero_on_a_breaking_change_that_keeps_its_major(tmp_path, before):
    after = write(tmp_path, "after.odcs.yaml", edited("1.1.0", remove_price))
    run = subprocess.run(
        [sys.executable, "-m", "meshkit.versioning", "--before", str(before), "--after", str(after)],
        capture_output=True, text=True,
    )  # fmt: skip
    assert run.returncode == 1 and PRICE in run.stdout
