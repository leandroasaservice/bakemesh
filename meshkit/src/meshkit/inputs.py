"""Read another product only through its contract (MK-19, MK-20, MK-24..MK-27).

Each declared input becomes a temp view named after the input. Its location comes from the upstream
contract, its columns are exactly the contract's properties, and a table that does not honour the
contract fails the run before any transform. A restricted column read from another domain arrives as
its SHA-256 digest unless the upstream grants this product. Upstream rows are never quarantined.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import duckdb

from meshkit.contract import Contract, InputDecl, is_restricted, load
from meshkit.errors import GuaranteeBroken
from meshkit.gate import table_name
from meshkit.layout import Product
from meshkit.rules import ident, literal
from meshkit.runlog import warn
from meshkit.types import conforms, family_names, family_of

# ODCS slaProperties units meshkit understands for ``frequency``; any other unit disables the check.
_UNITS = {
    "min": "minutes", "minute": "minutes", "minutes": "minutes",
    "h": "hours", "hour": "hours", "hours": "hours",
    "d": "days", "day": "days", "days": "days",
    "w": "weeks", "week": "weeks", "weeks": "weeks",
}  # fmt: skip


@dataclass
class BoundInput:
    name: str
    contract: Contract
    object: str
    rows: int


def bind(con: duckdb.DuckDBPyConnection, product: Product, decls: list[InputDecl]) -> list[BoundInput]:
    """Create the view of every non-ACL input in ``decls``; fail on the first upstream that breaks its contract."""
    return [_bind_one(con, product, d) for d in decls]


def _catalog(con: duckdb.DuckDBPyConnection, db_file: Path) -> str:
    """The catalog holding ``db_file``: the connection's own file or one already attached are reused (MK-27)."""
    attached = con.execute("SELECT database_name, path FROM duckdb_databases() WHERE path IS NOT NULL").fetchall()
    for name, path in attached:
        if Path(path).resolve() == db_file:
            return name
    alias = f"up_{db_file.stem}"
    con.execute(f"ATTACH {literal(str(db_file))} AS {ident(alias)} (READ_ONLY)")
    return alias


def _bind_one(con: duckdb.DuckDBPyConnection, product: Product, decl: InputDecl) -> BoundInput:
    up = load(product.resolve(decl.contract))
    who = f"upstream {up.id} v{up.version}"

    def broken(guarantee: str, detail: str) -> GuaranteeBroken:
        return GuaranteeBroken(guarantee, detail, product=product.name, port=decl.name, contract=up.path)

    # MK-26 / MK-25: status.
    if up.status == "retired":
        raise broken("input status", f"{who} is retired")
    if up.status == "deprecated":
        successor = f"; superseded by {up.superseded_by}" if up.superseded_by else ""
        warn(f"{up.id} v{up.version} is deprecated{successor}")

    try:
        obj = up.object(decl.object)
    except KeyError:
        raise broken("input conformance", f"{who} declares no object {decl.object}") from None
    where = f"{who} object {decl.object}"

    # MK-19: locate the table through the contract's server and the object's physical name.
    server = up.server
    db_file = product.resolve(server.database).resolve()
    try:
        catalog = _catalog(con, db_file)
    except duckdb.Error as e:
        reason = " ".join(str(e).split())
        raise broken("input conformance", f"{where}: database {server.database} cannot be read: {reason}") from e
    table = f"{ident(catalog)}.{ident(server.schema_)}.{ident(table_name(obj))}"

    # MK-20: the table exists and each contract property is there, in its type family.
    try:
        found = dict(con.execute(f"SELECT column_name, column_type FROM (DESCRIBE {table})").fetchall())
    except duckdb.Error:
        missing = f"{server.schema_}.{table_name(obj)}"
        raise broken("input conformance", f"{where}: table {missing} is missing") from None
    props = obj.properties or []
    for p in props:
        if p.name not in found:
            raise broken("input conformance", f"{where}: column {p.name} is missing")
        if p.logicalType and not conforms(p.logicalType, found[p.name]):
            allowed = family_names(p.logicalType)
            actual = family_of(found[p.name])
            raise broken(
                "input conformance",
                f"{where}: column {p.name} is {actual}, expected the {p.logicalType} family ({allowed})",
            )

    # MK-24: another domain sees restricted values hashed, unless the upstream's roles grant this product.
    masked = up.domain != product.domain and not up.grants_restricted(f"{product.domain}.{product.name}")
    cols = ", ".join(
        f"sha256(CAST({ident(p.name)} AS VARCHAR)) AS {ident(p.name)}" if masked and is_restricted(p) else ident(p.name)
        for p in props
    )
    con.execute(f"CREATE OR REPLACE TEMP VIEW {ident(decl.name)} AS SELECT {cols} FROM {table}")
    (rows,) = con.execute(f"SELECT count(*) FROM {ident(decl.name)}").fetchone()
    _warn_if_stale(con, up, catalog)
    return BoundInput(decl.name, up, decl.object, rows)


def _age(age: timedelta) -> str:
    if age >= timedelta(days=1):
        return f"{age.days} days"
    if age >= timedelta(hours=1):
        return f"{age // timedelta(hours=1)} hours"
    return f"{age // timedelta(minutes=1)} minutes"


def _warn_if_stale(con: duckdb.DuckDBPyConnection, up: Contract, catalog: str) -> None:
    """MK-33: warn when the upstream's latest published run is older than its declared ``frequency``."""
    sla = next((s for s in up.odcs.slaProperties or [] if s.property == "frequency"), None)
    unit = _UNITS.get(str(sla.unit).lower()) if sla else None
    if unit is None:
        return
    has_runs = con.execute(
        "SELECT count(*) FROM duckdb_tables() WHERE database_name = ? AND schema_name = 'ops' AND table_name = 'runs'",
        [catalog],
    ).fetchone()[0]
    if not has_runs:
        return
    (last,) = con.execute(
        f"SELECT max(finished_at) FROM {ident(catalog)}.ops.runs WHERE contract_id = ? AND status = 'published'",
        [up.id],
    ).fetchone()
    if last is not None and datetime.now() - last > timedelta(**{unit: float(sla.value)}):
        age = _age(datetime.now() - last)
        warn(f"{up.id} v{up.version} is stale: last published {age} ago, promised every {sla.value} {sla.unit}")
