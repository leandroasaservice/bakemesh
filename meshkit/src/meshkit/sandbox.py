"""Run a transform where it can read only what its product declared (MK-34).

Each transform runs on its own connection to a temporary DuckDB file opened with external access
disabled, so its SQL cannot attach a database, read a file or load an extension. The file holds one
table per declared input, named after the input and holding exactly the view ``inputs`` or ``acl``
built, and a copy of each of the domain's operational schemas. The rest of the domain's database
(``ops``, staging, every schema a product of the domain publishes) and every other domain's database
are out of reach, so a product reads another only through its input ports.
"""

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb

from meshkit.contract import load
from meshkit.errors import GuaranteeBroken
from meshkit.layout import Product
from meshkit.rules import ident, literal

_ALIAS = "_sandbox"  # the sandbox file while meshkit's own connection has it attached


class Sandbox:
    """A temporary database holding one product's declared inputs and its domain's operational schemas."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def build(self, con: duckdb.DuckDBPyConnection, sql: str) -> None:
        """Run the transform ``sql`` in the sandbox and copy its rows into ``con`` as the temp table ``_built``.

        Raises ``duckdb.Error`` when the SQL fails, including when it reads anything outside the sandbox.
        """
        with duckdb.connect(str(self.path), config={"enable_external_access": False}) as box:
            box.execute(f"CREATE OR REPLACE TABLE _built AS {sql}")
        con.execute(f"ATTACH {literal(str(self.path))} AS {_ALIAS} (READ_ONLY)")
        try:
            con.execute(f"CREATE OR REPLACE TEMP TABLE _built AS SELECT * FROM {_ALIAS}.main._built")
        finally:
            con.execute(f"DETACH {_ALIAS}")


@contextmanager
def prepared(con: duckdb.DuckDBPyConnection, product: Product, inputs: list[str]) -> Iterator[Sandbox]:
    """A sandbox filled from ``con``, deleted on exit: the operational schemas, then each input's view."""
    published = _published_schemas(product)
    with tempfile.TemporaryDirectory(prefix="meshkit-sandbox-") as folder:
        path = Path(folder) / "sandbox.duckdb"
        con.execute(f"ATTACH {literal(str(path))} AS {_ALIAS}")
        try:
            for schema, table in _operational_tables(con, published):
                con.execute(f"CREATE SCHEMA IF NOT EXISTS {_ALIAS}.{ident(schema)}")
                con.execute(
                    f"CREATE TABLE {_ALIAS}.{ident(schema)}.{ident(table)} AS "
                    f"SELECT * FROM {ident(schema)}.{ident(table)}"
                )
            # An input shadows an operational table of the same name, as its temp view does in ``con``.
            for name in inputs:
                con.execute(f"CREATE OR REPLACE TABLE {_ALIAS}.main.{ident(name)} AS SELECT * FROM {ident(name)}")
        finally:
            con.execute(f"DETACH {_ALIAS}")
        yield Sandbox(path)


def _published_schemas(product: Product) -> set[str]:
    """The schemas the output contracts of every product in ``product``'s domain publish into."""
    schemas = set()
    for sibling in sorted(d for d in product.dir.parent.iterdir() if d.is_dir()):
        for path in Product(sibling).contracts:
            try:
                c = load(path)
                if not c.is_acl:
                    schemas.add(c.server.schema_)
            except Exception as e:
                reason = " ".join(str(e).split())
                raise GuaranteeBroken(
                    "transform isolation",
                    f"cannot tell which schemas {product.domain} publishes: "
                    f"{path.relative_to(product.root)} cannot be read: {reason}",
                    product=product.name,
                    contract=path,
                ) from e
    return schemas


def _operational_tables(con: duckdb.DuckDBPyConnection, published: set[str]) -> list[tuple[str, str]]:
    """(schema, table or view) of the domain database's operational data: neither ``ops``, staging nor published."""
    rows = con.execute(
        "SELECT schema_name, table_name FROM duckdb_tables() "
        "WHERE database_name = current_database() AND NOT internal AND NOT temporary "
        "UNION ALL SELECT schema_name, view_name FROM duckdb_views() "
        "WHERE database_name = current_database() AND NOT internal AND NOT temporary "
        "ORDER BY 1, 2"
    ).fetchall()
    return [
        (schema, table)
        for schema, table in rows
        if schema != "ops" and not schema.endswith("__staging") and schema not in published
    ]
