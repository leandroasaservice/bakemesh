"""MK-06: replace a contract's published tables from staging in one transaction."""

import duckdb

from meshkit.contract import Contract
from meshkit.errors import GuaranteeBroken
from meshkit.gate import staging_schema, table_name
from meshkit.rules import ident


def swap(con: duckdb.DuckDBPyConnection, c: Contract) -> None:
    """Replace every published table of ``c`` with its staged copy, then drop the staging schema.

    Either every table is replaced or none is: any failure rolls the whole transaction back.
    """
    published = ident(c.server.schema_)
    staging = ident(staging_schema(c))
    con.begin()
    try:
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {published}")
        for obj in c.objects():
            table = ident(table_name(obj))
            con.execute(f"CREATE OR REPLACE TABLE {published}.{table} AS SELECT * FROM {staging}.{table}")
        con.execute(f"DROP SCHEMA {staging} CASCADE")
        con.commit()
    except duckdb.Error as e:
        con.rollback()
        raise GuaranteeBroken("publish", " ".join(str(e).split()), contract=c.path) from e


def discard(con: duckdb.DuckDBPyConnection, c: Contract) -> None:
    """Drop the staging schema of ``c`` (a no-op when there is none)."""
    con.execute(f"DROP SCHEMA IF EXISTS {ident(staging_schema(c))} CASCADE")
