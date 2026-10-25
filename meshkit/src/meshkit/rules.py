"""Project a schema object's ODCS constraints into row and dataset rules, and compile them to DuckDB SQL.

Row rules (a value is judged alone) quarantine the row and publish the rest (MK-07); dataset rules
(a fact about the whole table) fail the run (MK-10). The mapping is the dataproduct-sdk's, re-expressed
as SQL strings.
"""

from dataclasses import dataclass
from typing import Any

from open_data_contract_standard.model import SchemaObject

# logicalTypeOptions facet -> rule op, in the order they are evaluated within a property.
_VALUE_FACETS = (
    ("minimum", ">="),
    ("exclusiveMinimum", ">"),
    ("maximum", "<="),
    ("exclusiveMaximum", "<"),
    ("pattern", "pattern"),
)

_REASONS = {
    "not_null": "{column} must not be null",
    ">=": "{column} must be >= {value}",
    ">": "{column} must be > {value}",
    "<=": "{column} must be <= {value}",
    "<": "{column} must be < {value}",
    "pattern": "{column} must match pattern {value!r}",
}


@dataclass
class Rule:
    """``op`` is one of not_null, >=, >, <=, <, pattern (row) or unique, primary_key (dataset).

    For ``primary_key``, ``value`` holds the key columns in order and ``column`` joins them.
    """

    column: str
    op: str
    value: Any = None

    @property
    def columns(self) -> list[str]:
        return list(self.value) if self.op == "primary_key" else [self.column]


def row_rules(obj: SchemaObject) -> list[Rule]:
    """Row rules in contract property order."""
    rules: list[Rule] = []
    for prop in obj.properties or []:
        if prop.required:
            rules.append(Rule(prop.name, "not_null"))
        options = prop.logicalTypeOptions or {}
        for facet, op in _VALUE_FACETS:
            if facet in options:
                rules.append(Rule(prop.name, op, options[facet]))
    return rules


def dataset_rules(obj: SchemaObject) -> list[Rule]:
    """One ``unique`` per ``unique: true`` property, then one ``primary_key`` over all key columns."""
    props = obj.properties or []
    rules = [Rule(p.name, "unique") for p in props if p.unique]
    key = sorted(
        (p for p in props if p.primaryKey),
        key=lambda p: p.primaryKeyPosition if p.primaryKeyPosition is not None else float("inf"),
    )  # sorted() is stable, so unpositioned keys stay in property order
    if key:
        names = [p.name for p in key]
        rules.append(Rule(", ".join(names), "primary_key", names))
    return rules


def label(rule: Rule) -> str:
    """The machine label of the quarantine envelope's ``rule`` column, e.g. ``unit_price >=``."""
    return f"{rule.column} {rule.op}"


def reason(rule: Rule) -> str:
    """The sentence of the envelope's ``reason`` column, e.g. ``unit_price must be >= 0``."""
    return _REASONS[rule.op].format(column=rule.column, value=rule.value)


def _ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _literal(value: Any) -> str:
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int | float):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def predicate_sql(rule: Rule) -> str:
    """SQL that is TRUE when the row passes ``rule`` (NULL when the value is null and compared)."""
    col = _ident(rule.column)
    if rule.op == "not_null":
        return f"{col} IS NOT NULL"
    if rule.op == "pattern":
        return f"regexp_matches({col}, {_literal(rule.value)})"
    if rule.op in (">=", ">", "<=", "<"):
        return f"{col} {rule.op} {_literal(rule.value)}"
    raise ValueError(f"not a row rule: {rule.op!r}")


def _first_violated(rules: list[Rule], render) -> str:
    if not rules:
        return "CAST(NULL AS VARCHAR)"
    whens = " ".join(
        f"WHEN NOT coalesce({predicate_sql(r)}, false) THEN {_literal(render(r))}" for r in rules
    )
    return f"CASE {whens} ELSE NULL END"


def flag_sql(rules: list[Rule]) -> str:
    """The label of the first violated rule, NULL for a clean row. A null compared value is a violation (MK-09)."""
    return _first_violated(rules, label)


def reason_sql(rules: list[Rule]) -> str:
    """Like ``flag_sql`` but with the reason sentence."""
    return _first_violated(rules, reason)
