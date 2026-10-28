"""Build, check and stage one contract's objects (MK-03/04/07-12).

Per object: run the transform, check the result against the contract, quarantine the row-rule
violators, apply the breaker and the dataset rules, then stage the clean rows. Nothing here touches
the published schema.
"""

import duckdb
from open_data_contract_standard.model import SchemaObject

from meshkit import quarantine
from meshkit.contract import Contract
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product
from meshkit.records import PortResult, RunContext
from meshkit.rules import dataset_rules, flag_sql, ident, reason_sql, row_rules
from meshkit.sandbox import Sandbox
from meshkit.types import conforms, family_names, family_of


def staging_schema(c: Contract) -> str:
    return f"{c.server.schema_}__staging"


def table_name(obj: SchemaObject) -> str:
    return obj.physicalName or obj.name


def build_and_stage(
    con: duckdb.DuckDBPyConnection, product: Product, c: Contract, run_ctx: RunContext, sandbox: Sandbox
) -> list[PortResult]:
    return [_stage_object(con, product, c, obj, run_ctx, sandbox) for obj in c.objects()]


def _count(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    return con.execute(sql).fetchone()[0]


def _stage_object(
    con: duckdb.DuckDBPyConnection,
    product: Product,
    c: Contract,
    obj: SchemaObject,
    run_ctx: RunContext,
    sandbox: Sandbox,
) -> PortResult:
    schema = c.server.schema_
    port = f"{schema}.{obj.name}"

    def broken(guarantee: str, detail: str) -> GuaranteeBroken:
        return GuaranteeBroken(guarantee, detail, product=product.name, port=port, contract=c.path)

    # 1. Build, in the sandbox: the SQL reads only the declared inputs and operational schemas (MK-34).
    sql_file = product.transform_path(c.path, obj.name)
    try:
        sandbox.build(con, sql_file.read_text().strip().rstrip(";"))
    except duckdb.Error as e:
        raise broken("transform", f"{sql_file}: {' '.join(str(e).split())}") from e

    # 2. Conformance: the exact column set (MK-03), then each column's type family (MK-04).
    props = obj.properties or []
    built = dict(con.execute("SELECT column_name, column_type FROM (DESCRIBE _built)").fetchall())
    declared = [p.name for p in props]
    missing = [n for n in declared if n not in built]
    extra = [n for n in built if n not in declared]
    if missing or extra:
        found = [f"missing {missing}"] if missing else []
        found += [f"extra {extra}"] if extra else []
        raise broken("column set", "; ".join(found))
    for p in props:
        if p.logicalType and not conforms(p.logicalType, built[p.name]):
            allowed = family_names(p.logicalType)
            raise broken(
                "column type",
                f"{p.name} is {family_of(built[p.name])}, expected the {p.logicalType} family ({allowed})",
            )

    # 3-4. Flag, quarantine first, then breaker and completeness.
    rules = row_rules(obj)
    con.execute(
        "CREATE OR REPLACE TEMP TABLE _flagged AS "
        f"SELECT *, {flag_sql(rules)} AS _rule, {reason_sql(rules)} AS _reason FROM _built"
    )
    input_rows = _count(con, "SELECT count(*) FROM _built")
    clean_rows = _count(con, "SELECT count(*) FROM _flagged WHERE _rule IS NULL")
    quarantined = quarantine.append(con, f"{schema}__{obj.name}__quarantine", "_flagged", props, run_ctx)
    if input_rows and quarantined * 100 / input_rows > c.threshold_pct:
        raise broken(
            "quarantine threshold",
            f"{quarantined} of {input_rows} rows quarantined "
            f"({quarantined * 100 / input_rows:.1f}% > {c.threshold_pct:g}%); "
            "quarantined rows kept, last good snapshot still serving",
        )
    if clean_rows + quarantined != input_rows:
        raise broken(
            "completeness",
            f"published {clean_rows} + quarantined {quarantined} != input {input_rows}",
        )

    # 5. Dataset rules on the clean rows; a NULL is never a duplicate (MK-10).
    for rule in dataset_rules(obj):
        cols = ", ".join(ident(n) for n in rule.columns)
        not_null = " AND ".join(f"{ident(n)} IS NOT NULL" for n in rule.columns)
        dup = con.execute(
            f"SELECT {cols} FROM _flagged WHERE _rule IS NULL AND {not_null} "
            f"GROUP BY {cols} HAVING count(*) > 1 LIMIT 1"
        ).fetchone()
        if dup:
            value = repr(dup[0]) if len(dup) == 1 else repr(tuple(dup))
            kind = "primary key" if rule.op == "primary_key" else "unique"
            raise broken(kind, f"({', '.join(rule.columns)}) has duplicate value {value}")

    # 6. Stage the clean rows, in contract column order.
    staging = ident(staging_schema(c))
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {staging}")
    con.execute(
        f"CREATE OR REPLACE TABLE {staging}.{ident(table_name(obj))} AS "
        f"SELECT {', '.join(ident(n) for n in declared)} FROM _flagged WHERE _rule IS NULL"
    )
    return PortResult(port, c, input_rows, clean_rows, quarantined)
