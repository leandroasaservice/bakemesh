"""Rule extraction and labels: MK-07 (row rules), MK-08 (earliest-rule label, reason), MK-10 (dataset rules)."""

import pytest
from open_data_contract_standard.model import SchemaObject

from meshkit.rules import Rule, dataset_rules, label, reason, row_rules


def obj(*props: dict) -> SchemaObject:
    return SchemaObject.model_validate({"name": "t", "properties": list(props)})


@pytest.mark.parametrize(
    ("facet", "op"),
    [
        ("minimum", ">="),
        ("exclusiveMinimum", ">"),
        ("maximum", "<="),
        ("exclusiveMaximum", "<"),
        ("pattern", "pattern"),
    ],
)
def test_each_value_facet_is_a_row_rule_with_its_op(facet, op):
    o = obj({"name": "x", "logicalType": "number", "logicalTypeOptions": {facet: 7}})
    assert row_rules(o) == [Rule("x", op, 7)]
    assert dataset_rules(o) == []


def test_required_is_a_not_null_row_rule():
    o = obj({"name": "x", "logicalType": "string", "required": True})
    assert row_rules(o) == [Rule("x", "not_null")]
    assert dataset_rules(o) == []


def test_unique_is_a_dataset_rule_not_a_row_rule():
    o = obj({"name": "x", "logicalType": "string", "unique": True})
    assert dataset_rules(o) == [Rule("x", "unique")]
    assert row_rules(o) == []


def test_property_without_constraints_yields_no_rules():
    o = obj({"name": "x", "logicalType": "string"})
    assert row_rules(o) == []
    assert dataset_rules(o) == []


def test_row_rules_follow_property_order_then_facet_order():
    o = obj(
        {"name": "a", "logicalType": "number", "logicalTypeOptions": {"maximum": 9, "minimum": 1}},
        {"name": "b", "logicalType": "string", "required": True},
    )
    assert [(r.column, r.op) for r in row_rules(o)] == [("a", ">="), ("a", "<="), ("b", "not_null")]


def test_required_rule_comes_before_the_same_propertys_bounds():
    o = obj({"name": "a", "logicalType": "number", "required": True, "logicalTypeOptions": {"minimum": 0}})
    assert [r.op for r in row_rules(o)] == ["not_null", ">="]


def test_single_primary_key_is_one_dataset_rule():
    o = obj({"name": "id", "logicalType": "integer", "primaryKey": True})
    (rule,) = dataset_rules(o)
    assert (rule.op, rule.columns) == ("primary_key", ["id"])


def test_composite_primary_key_is_ordered_by_primary_key_position():
    o = obj(
        {"name": "c", "logicalType": "integer", "primaryKey": True, "primaryKeyPosition": 2},
        {"name": "other", "logicalType": "integer"},
        {"name": "a", "logicalType": "integer", "primaryKey": True, "primaryKeyPosition": 1},
    )
    (rule,) = dataset_rules(o)
    assert rule.columns == ["a", "c"]


def test_primary_key_without_positions_follows_property_order():
    o = obj(
        {"name": "b", "logicalType": "integer", "primaryKey": True},
        {"name": "a", "logicalType": "integer", "primaryKey": True},
    )
    assert dataset_rules(o)[0].columns == ["b", "a"]


def test_dataset_rules_list_unique_properties_before_the_primary_key():
    o = obj(
        {"name": "id", "logicalType": "integer", "primaryKey": True},
        {"name": "sku", "logicalType": "string", "unique": True},
    )
    assert [r.op for r in dataset_rules(o)] == ["unique", "primary_key"]


@pytest.mark.parametrize(
    ("rule", "expected_label", "expected_reason"),
    [
        (Rule("unit_price", ">=", 0), "unit_price >=", "unit_price must be >= 0"),
        (Rule("qty", ">", 0), "qty >", "qty must be > 0"),
        (Rule("qty", "<=", 100), "qty <=", "qty must be <= 100"),
        (Rule("qty", "<", 100), "qty <", "qty must be < 100"),
        (Rule("email", "not_null"), "email not_null", "email must not be null"),
        (Rule("sku", "pattern", "^[A-Z]+$"), "sku pattern", "sku must match pattern '^[A-Z]+$'"),
    ],
)
def test_label_and_reason_follow_the_spec_examples(rule, expected_label, expected_reason):
    assert label(rule) == expected_label
    assert reason(rule) == expected_reason
