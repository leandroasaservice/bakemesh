"""MK-04 type-family table, MK-15 ACL casts, MK-20 upstream conformance."""

import pytest
from meshkit.types import cast_type, conforms, family_names, family_of
from open_data_contract_standard.model import SchemaProperty

INTEGER_TYPES = [
    "TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT",
    "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT",
]  # fmt: skip


# One passing and one failing case per MK-04 row.
@pytest.mark.parametrize(
    ("logical", "ok", "bad"),
    [
        ("string", "VARCHAR", "INTEGER"),
        ("integer", "BIGINT", "DOUBLE"),
        ("number", "DOUBLE", "VARCHAR"),
        ("boolean", "BOOLEAN", "VARCHAR"),
        ("date", "DATE", "TIMESTAMP"),
        ("timestamp", "TIMESTAMP", "DATE"),
    ],
)
def test_each_logical_type_accepts_its_family_and_rejects_another(logical, ok, bad):
    assert conforms(logical, ok) is True
    assert conforms(logical, bad) is False


@pytest.mark.parametrize("duckdb_type", INTEGER_TYPES)
def test_integer_family_is_every_integer_type(duckdb_type):
    assert conforms("integer", duckdb_type) is True


@pytest.mark.parametrize("duckdb_type", INTEGER_TYPES + ["FLOAT", "DOUBLE", "DECIMAL(10,2)"])
def test_number_family_is_integer_decimal_and_floating_types(duckdb_type):
    assert conforms("number", duckdb_type) is True


@pytest.mark.parametrize("duckdb_type", ["FLOAT", "DOUBLE", "DECIMAL(10,2)"])
def test_integer_family_rejects_floating_and_decimal(duckdb_type):
    assert conforms("integer", duckdb_type) is False


def test_timestamp_family_includes_timestamp_with_time_zone():
    assert conforms("timestamp", "TIMESTAMP WITH TIME ZONE") is True
    assert conforms("date", "TIMESTAMP WITH TIME ZONE") is False


def test_decimal_precision_is_stripped_so_it_falls_in_the_number_family():
    assert family_of("DECIMAL(10,2)") == "DECIMAL"
    assert conforms("number", "DECIMAL(10,2)") is True
    assert conforms("string", "DECIMAL(10,2)") is False


def test_an_unknown_logical_type_conforms_to_nothing():
    assert conforms("object", "VARCHAR") is False


def test_family_names_lists_a_familys_types_and_marks_an_unknown_logical_type():
    assert family_names("timestamp") == "TIMESTAMP, TIMESTAMP WITH TIME ZONE"
    assert family_names("object") == "unknown to meshkit"


@pytest.mark.parametrize(
    ("logical", "expected"),
    [
        ("string", "VARCHAR"),
        ("integer", "BIGINT"),
        ("number", "DOUBLE"),
        ("boolean", "BOOLEAN"),
        ("date", "DATE"),
        ("timestamp", "TIMESTAMP"),
    ],
)
def test_cast_type_defaults_by_logical_type(logical, expected):
    assert cast_type(SchemaProperty(name="c", logicalType=logical)) == expected


def test_physical_type_wins_in_cast_type():
    prop = SchemaProperty(name="price", logicalType="number", physicalType="DECIMAL(10,2)")
    assert cast_type(prop) == "DECIMAL(10,2)"


def test_an_untyped_property_is_cast_to_text():
    assert cast_type(SchemaProperty(name="note")) == "VARCHAR"


def test_an_unknown_logical_type_has_no_cast_target():
    assert cast_type(SchemaProperty(name="tags", logicalType="array")) is None
