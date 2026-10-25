"""MK-29/30: the run log in ``ops.runs``, the per-port summary lines and warnings."""

import sys
from datetime import datetime

import duckdb

from meshkit.layout import Product
from meshkit.records import PortResult, RunContext


def record(
    con: duckdb.DuckDBPyConnection,
    product: Product,
    run_ctx: RunContext,
    results: list[PortResult],
    status: str,
    error: object = None,
) -> None:
    """Append one ``ops.runs`` row per port; ``status`` is ``published`` or ``failed``, ``error`` null on success."""
    con.execute("CREATE SCHEMA IF NOT EXISTS ops")
    con.execute(
        "CREATE TABLE IF NOT EXISTS ops.runs ("
        "run_id VARCHAR, product VARCHAR, port VARCHAR, contract_id VARCHAR, contract_version VARCHAR, "
        "started_at TIMESTAMP, finished_at TIMESTAMP, input_rows BIGINT, published_rows BIGINT, "
        "quarantined_rows BIGINT, status VARCHAR, error VARCHAR)"
    )
    finished_at = datetime.now()
    for r in results:
        con.execute(
            "INSERT INTO ops.runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                run_ctx.run_id, product.name, r.port, r.contract.id, r.contract.version,
                run_ctx.started_at, finished_at, r.input_rows, r.published_rows, r.quarantined_rows,
                status, None if error is None else str(error),
            ],
        )  # fmt: skip


def summary(product: Product, results: list[PortResult], error: object = None) -> list[str]:
    """One line per port: ``<product>.<port> v<version>: published N, quarantined M`` or ``…: FAILED: <reason>``."""
    lines = []
    for r in results:
        head = f"{product.name}.{r.port} v{r.contract.version}:"
        if error is None:
            lines.append(f"{head} published {r.published_rows}, quarantined {r.quarantined_rows}")
        else:
            lines.append(f"{head} FAILED: {error}")
    return lines


def warn(msg: str) -> None:
    print(f"meshkit: warning: {msg}", file=sys.stderr)
