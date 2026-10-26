"""Compiled rule SQL evaluated in a real DuckDB file: MK-07, MK-08 (earliest rule), MK-09 (null is flagged)."""

import duckdb
import pytest
from open_data_contract_standard.model import SchemaObject

from meshkit.rules import Rule, flag_sql, predicate_sql, reason_sql, row_rules


@pytest.fixture
def con(tmp_path):
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    yield con
    con.close()


def obj(*props: dict) -> SchemaObject:
    return SchemaObject.model_validate({"name": "t", "properties": list(props)})


def verdicts(con, rules, rows, columns="id INTEGER, unit_price DOUBLE, sku VARCHAR"):
    """(id, flag, reason) for each row, in id order."""
    con.execute(f"CREATE OR REPLACE TABLE t ({columns})")
    con.executemany(f"INSERT INTO t VALUES ({','.join('?' * len(rows[0]))})", rows)
    return con.execute(
        f"SELECT id, {flag_sql(rules)}, {reason_sql(rules)} FROM t ORDER BY id"
    ).fetchall()


PRICE = {"name": "unit_price", "logicalType": "number", "logicalTypeOptions": {"minimum": 0, "maximum": 100}}
SKU = {"name": "sku", "logicalType": "string", "required": True, "logicalTypeOptions": {"pattern": "^[A-Z]{3}$"}}


def test_clean_row_has_a_null_flag_and_reason(con):
    rules = row_rules(obj(PRICE, SKU))
    assert verdicts(con, rules, [(1, 10.0, "ABC")]) == [(1, None, None)]


def test_violating_row_reports_label_and_reason(con):
    rules = row_rules(obj(PRICE))
    assert verdicts(con, rules, [(1, -1.0, "ABC")]) == [(1, "unit_price >=", "unit_price must be >= 0")]


def test_first_violated_rule_in_property_order_wins(con):
    rules = row_rules(obj(PRICE, SKU))  # unit_price rules come before sku rules
    (row,) = verdicts(con, rules, [(1, 500.0, "bad")])  # breaks unit_price <= and sku pattern
    assert row == (1, "unit_price <=", "unit_price must be <= 100")


def test_later_rule_is_reported_when_earlier_ones_pass(con):
    rules = row_rules(obj(PRICE, SKU))
    (row,) = verdicts(con, rules, [(1, 5.0, "bad")])
    assert row == (1, "sku pattern", "sku must match pattern '^[A-Z]{3}$'")


@pytest.mark.parametrize(
    ("facet", "op"),
    [("minimum", ">="), ("maximum", "<="), ("exclusiveMinimum", ">"), ("exclusiveMaximum", "<")],
)
def test_null_under_a_bound_is_flagged_not_dropped(con, facet, op):
    prop = {"name": "unit_price", "logicalType": "number", "logicalTypeOptions": {facet: 9}}
    rules = row_rules(obj(prop))
    assert verdicts(con, rules, [(1, None, "ABC")]) == [
        (1, f"unit_price {op}", f"unit_price must be {op} 9")
    ]


def test_null_under_a_pattern_is_flagged(con):
    rules = row_rules(obj({"name": "sku", "logicalType": "string", "logicalTypeOptions": {"pattern": "^A"}}))
    (row,) = verdicts(con, rules, [(1, 1.0, None)])
    assert row[1] == "sku pattern"


def pattern_rules(pattern):
    return row_rules(obj({"name": "sku", "logicalType": "string", "logicalTypeOptions": {"pattern": pattern}}))


def test_an_unanchored_pattern_must_match_the_whole_value(con):  # MK-07: full match, not a search
    rules = pattern_rules("[0-9]{4}")
    out = verdicts(con, rules, [(1, 1.0, "1234"), (2, 1.0, "abc1234x"), (3, 1.0, "x1234"), (4, 1.0, "1234x")])
    assert [(i, flag) for i, flag, _ in out] == [(1, None), (2, "sku pattern"), (3, "sku pattern"), (4, "sku pattern")]
    assert out[1][2] == "sku must match pattern '[0-9]{4}'"  # label and reason are unchanged


def test_an_alternation_pattern_matches_the_whole_value_not_one_branch(con):
    rules = pattern_rules("a|b")
    out = verdicts(con, rules, [(1, 1.0, "a"), (2, 1.0, "b"), (3, 1.0, "ab"), (4, 1.0, "ca")])
    assert [flag for _, flag, _ in out] == [None, None, "sku pattern", "sku pattern"]


def test_an_anchored_pattern_still_matches_the_whole_value(con):
    rules = pattern_rules("^[A-Z]{3}$")
    out = verdicts(con, rules, [(1, 1.0, "ABC"), (2, 1.0, "ABCD"), (3, 1.0, "abc"), (4, 1.0, " ABC")])
    assert [flag for _, flag, _ in out] == [None, "sku pattern", "sku pattern", "sku pattern"]


def test_a_pattern_anchored_only_at_the_start_still_needs_a_full_match(con):
    rules = pattern_rules("^A")  # an author who meant "starts with A" must write ^A.*
    out = verdicts(con, rules, [(1, 1.0, "A"), (2, 1.0, "AB"), (3, 1.0, "A.*")])
    assert [flag for _, flag, _ in out] == [None, "sku pattern", "sku pattern"]
    assert verdicts(con, pattern_rules("^A.*"), [(1, 1.0, "AB")])[0][1] is None


def test_null_in_a_required_column_is_flagged_not_null(con):
    rules = row_rules(obj({"name": "sku", "logicalType": "string", "required": True}))
    assert verdicts(con, rules, [(1, 1.0, None)]) == [(1, "sku not_null", "sku must not be null")]


def test_bounds_inclusive_and_exclusive_at_the_edge(con):
    inclusive = row_rules(obj({"name": "unit_price", "logicalType": "number", "logicalTypeOptions": {"minimum": 5}}))
    exclusive = row_rules(
        obj({"name": "unit_price", "logicalType": "number", "logicalTypeOptions": {"exclusiveMinimum": 5}})
    )
    assert verdicts(con, inclusive, [(1, 5.0, "x")])[0][1] is None
    assert verdicts(con, exclusive, [(1, 5.0, "x")])[0][1] == "unit_price >"


def test_upper_bounds_inclusive_and_exclusive_at_the_edge(con):
    inclusive = row_rules(obj({"name": "unit_price", "logicalType": "number", "logicalTypeOptions": {"maximum": 5}}))
    exclusive = row_rules(
        obj({"name": "unit_price", "logicalType": "number", "logicalTypeOptions": {"exclusiveMaximum": 5}})
    )
    assert verdicts(con, inclusive, [(1, 5.0, "x")])[0][1] is None  # maximum: equal to the bound passes
    assert verdicts(con, inclusive, [(1, 5.5, "x")])[0][1] == "unit_price <="
    assert verdicts(con, exclusive, [(1, 5.0, "x")])[0][1] == "unit_price <"  # exclusiveMaximum: equal is flagged
    assert verdicts(con, exclusive, [(1, 4.5, "x")])[0][1] is None


def test_every_row_is_either_clean_or_flagged_so_none_is_lost(con):
    rules = row_rules(obj(PRICE, SKU))
    rows = [(1, 1.0, "ABC"), (2, None, "ABC"), (3, 1.0, None), (4, 200.0, "ABC"), (5, 1.0, "zz")]
    out = verdicts(con, rules, rows)
    assert [flag for _, flag, _ in out] == [None, "unit_price >=", "sku not_null", "unit_price <=", "sku pattern"]


def test_no_rules_flag_every_row_clean(con):
    assert verdicts(con, [], [(1, 1.0, "a"), (2, None, None)]) == [(1, None, None), (2, None, None)]


def test_quotes_in_pattern_and_identifiers_are_escaped(con):
    rules = [Rule("odd col", "pattern", "^it's$")]
    con.execute('CREATE TABLE q ("odd col" VARCHAR, id INTEGER)')
    con.execute("INSERT INTO q VALUES ('it''s', 1), ('no', 2)")
    out = con.execute(f"SELECT id, {flag_sql(rules)} FROM q ORDER BY id").fetchall()
    assert out == [(1, None), (2, "odd col pattern")]


def test_predicate_sql_is_true_for_passing_and_not_true_for_failing(con):
    con.execute("CREATE TABLE p (x DOUBLE)")
    con.execute("INSERT INTO p VALUES (1), (NULL)")
    rule = Rule("x", ">=", 1)
    out = con.execute(f"SELECT {predicate_sql(rule)} FROM p ORDER BY x NULLS LAST").fetchall()
    assert out == [(True,), (None,)]
