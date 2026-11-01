"""The quarantine envelope (MK-08). Values are kept in clear: quarantine is in the producer's own ``ops`` schema."""

import duckdb
from open_data_contract_standard.model import SchemaProperty

from meshkit.records import RunContext
from meshkit.rules import ident, literal


def _payload_sql(columns: list[SchemaProperty]) -> str:
    """The row as JSON."""
    return f"json_object({', '.join(f'{literal(p.name)}, {ident(p.name)}' for p in columns)})"


def append(
    con: duckdb.DuckDBPyConnection,
    table: str,
    flagged_relation: str,
    columns: list[SchemaProperty],
    run_ctx: RunContext,
) -> int:
    """Append the flagged rows of ``flagged_relation`` (rows whose ``_rule`` is not null) to ``ops.<table>``.

    ``flagged_relation`` holds the contract columns plus ``_rule`` and ``_reason``.
    Returns the number of rows appended.
    """
    target = f"ops.{ident(table)}"
    con.execute("CREATE SCHEMA IF NOT EXISTS ops")
    con.execute(
        f"CREATE TABLE IF NOT EXISTS {target} "
        "(run_id VARCHAR, audit_ts TIMESTAMP, rule VARCHAR, reason VARCHAR, payload JSON)"
    )
    (appended,) = con.execute(
        f"INSERT INTO {target} "
        f"SELECT ?, ?, _rule, _reason, {_payload_sql(columns)} "
        f"FROM {ident(flagged_relation)} WHERE _rule IS NOT NULL",
        [run_ctx.run_id, run_ctx.audit_ts],
    ).fetchone()
    return appended
