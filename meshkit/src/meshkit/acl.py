"""Anti-corruption layer: an external CSV read through a contract the consumer owns alone (MK-15..MK-18, MK-24).

The header must carry every contract property. Values are cast to the declared types; a value that
cannot be cast, or a row that breaks a row rule, is quarantined and kept out of the view the product's
SQL reads. The quarantine payload holds the CSV's own (text) values, so a bad value stays inspectable.
"""

from dataclasses import dataclass

import duckdb

from meshkit import quarantine
from meshkit.contract import InputDecl, load
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product
from meshkit.records import RunContext
from meshkit.rules import flag_sql, ident, literal, reason_sql, row_rules
from meshkit.runlog import warn
from meshkit.types import cast_type


@dataclass
class AclResult:
    name: str
    accepted: int
    quarantined: int


def bind(con: duckdb.DuckDBPyConnection, product: Product, decl: InputDecl, run_ctx: RunContext) -> AclResult:
    """Create the temp view ``decl.name`` over the clean, typed rows of the CSV described by the ACL contract."""
    c = load(product.resolve(decl.contract))
    obj = c.object(decl.object)
    props = obj.properties or []
    name = decl.name

    def broken(guarantee: str, detail: str) -> GuaranteeBroken:
        return GuaranteeBroken(guarantee, detail, product=product.name, port=name, contract=c.path)

    # MK-18: the file is there.
    csv = product.resolve(c.server.path)
    if not csv.is_file():
        raise broken("external feed", f"file not found: {csv}")

    # MK-16: the header carries every contract property; extra columns are ignored with a warning.
    raw = ident(f"_acl_raw__{name}")
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE {raw} AS "
        f"SELECT * FROM read_csv({literal(str(csv))}, header=true, all_varchar=true)"
    )
    found = [r[0] for r in con.execute(f"SELECT column_name FROM (DESCRIBE {raw})").fetchall()]
    expected = [p.name for p in props]
    missing = [n for n in expected if n not in found]
    if missing:
        raise broken("external feed", f"missing {missing}; expected {expected}, found {found}")
    extra = [n for n in found if n not in expected]
    if extra:
        warn(f"{name}: ignoring extra column(s) {extra} in {csv}")

    # MK-15 / MK-17: cast each value; flag a failed cast first, then the contract's row rules.
    uncastable = [f"{p.name} ({p.logicalType})" for p in props if cast_type(p) is None]
    if uncastable:
        raise broken("column type", f"no cast for {uncastable}: logicalType unknown to meshkit; declare a physicalType")

    def raw_col(p) -> str:
        return ident(f"_raw_{p.name}")

    typed = ", ".join(
        f"try_cast({ident(p.name)} AS {cast_type(p)}) AS {ident(p.name)}, {ident(p.name)} AS {raw_col(p)}"
        for p in props
    )
    cast_failed = [(p, f"{raw_col(p)} IS NOT NULL AND {ident(p.name)} IS NULL") for p in props]
    rules = row_rules(obj)
    rule = " ".join(f"WHEN {fail} THEN {literal(f'{p.name} type')}" for p, fail in cast_failed)
    why = " ".join(f"WHEN {fail} THEN {literal(f'{p.name} must be a {p.logicalType}')}" for p, fail in cast_failed)
    flagged_name, rejected_name = f"_acl__{name}", f"_acl_rejected__{name}"
    flagged, rejected = ident(flagged_name), ident(rejected_name)
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE {flagged} AS SELECT *, "
        f"CASE {rule} ELSE {flag_sql(rules)} END AS _rule, CASE {why} ELSE {reason_sql(rules)} END AS _reason "
        f"FROM (SELECT {typed} FROM {raw})"
    )

    # Quarantine the CSV's own values (MK-08 envelope, PII hashed by the envelope), then the breaker.
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE {rejected} AS SELECT "
        + ", ".join(f"{raw_col(p)} AS {ident(p.name)}" for p in props)
        + f", _rule, _reason FROM {flagged} WHERE _rule IS NOT NULL"
    )
    quarantined = quarantine.append(con, f"acl__{name}__quarantine", rejected_name, props, run_ctx)
    (total,) = con.execute(f"SELECT count(*) FROM {flagged}").fetchone()
    if total and quarantined * 100 / total > c.threshold_pct:
        raise broken(
            "quarantine threshold",
            f"{quarantined} of {total} rows quarantined ({quarantined * 100 / total:.1f}% > {c.threshold_pct:g}%); "
            "quarantined rows kept",
        )

    cols = ", ".join(ident(n) for n in expected)
    con.execute(f"CREATE OR REPLACE TEMP VIEW {ident(name)} AS SELECT {cols} FROM {flagged} WHERE _rule IS NULL")
    return AclResult(name, total - quarantined, quarantined)
