"""logicalType <-> DuckDB type families, for conformance checks and ACL casts."""

import re

from open_data_contract_standard.model import SchemaProperty

_INTEGERS = {
    "TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT",
    "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT",
}  # fmt: skip

FAMILIES: dict[str, set[str]] = {
    "string": {"VARCHAR"},
    "integer": _INTEGERS,
    "number": _INTEGERS | {"FLOAT", "DOUBLE", "DECIMAL"},
    "boolean": {"BOOLEAN"},
    "date": {"DATE"},
    "timestamp": {"TIMESTAMP", "TIMESTAMP WITH TIME ZONE"},
}

_DEFAULT_CAST = {
    "string": "VARCHAR",
    "integer": "BIGINT",
    "number": "DOUBLE",
    "boolean": "BOOLEAN",
    "date": "DATE",
    "timestamp": "TIMESTAMP",
}


def family_of(duckdb_type: str) -> str:
    """Normalise a DuckDB type name: upper case, ``(p,s)`` precision removed."""
    return " ".join(re.sub(r"\([^)]*\)", "", duckdb_type).upper().split())


def conforms(logical: str, duckdb_type: str) -> bool:
    return family_of(duckdb_type) in FAMILIES.get(logical, set())


def family_names(logical: str) -> str:
    """The DuckDB types of ``logical``'s family, for error messages; an unknown ``logicalType`` has none."""
    return ", ".join(sorted(FAMILIES[logical])) if logical in FAMILIES else "unknown to meshkit"


def cast_type(prop: SchemaProperty) -> str | None:
    """The DuckDB type an ACL column is cast to: ``physicalType`` if declared.

    Without either type the CSV text is kept as ``VARCHAR``; an unknown ``logicalType`` has no target (None).
    """
    if prop.physicalType:
        return prop.physicalType
    if prop.logicalType is None:
        return "VARCHAR"
    return _DEFAULT_CAST.get(prop.logicalType)
