"""Shared helpers of the failure demos (BH-18..BH-22).

A demo changes one thing, runs the affected product(s), exits 0 only if the expected failure happened, and on the way
out (pass, fail or Ctrl-C) restores every file it touched and rebuilds the mesh to its ``task up`` state.
"""

import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]


class DemoFailed(Exception):
    """The demo's expected outcome did not happen; the message reads ``expected <x>, got <y>``."""


def sh(*cmd: str | Path) -> subprocess.CompletedProcess:
    """Run a command from the mesh root, capturing text output; a non-zero exit does not raise."""
    proc = subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True)
    if "lock on file" in proc.stderr.lower():
        print("close other connections to warehouse/*.duckdb and run the demo again", file=sys.stderr)
    return proc


def expect(condition: bool, expected: str, got: str) -> None:
    """Fail the demo with ``expected <expected>, got <got>`` unless ``condition`` holds."""
    if not condition:
        raise DemoFailed(f"expected {expected}, got {got}")


def expect_failure(proc: subprocess.CompletedProcess, *needles: str) -> str:
    """The command exited non-zero and every needle is in its stderr; returns the stderr."""
    expect(proc.returncode != 0, f"{' '.join(map(str, proc.args))!r} to fail", "exit 0")
    missing = [n for n in needles if n not in proc.stderr]
    expect(not missing, f"stderr to contain {missing}", f"stderr {proc.stderr.strip()!r}")
    lines = proc.stderr.strip().splitlines()
    print(f"  failed as expected (exit {proc.returncode}): {lines[-1] if lines else ''}")
    return proc.stderr


def query(db: str | Path, sql: str, *params) -> list[tuple]:
    """Rows of a query on a warehouse file (a bare name such as ``catalog`` means ``warehouse/catalog.duckdb``).

    The connection is read-only and closed straight after, so a demo never holds the file.
    """
    path = Path(db) if Path(db).suffix else ROOT / "warehouse" / f"{db}.duckdb"
    expect(path.exists(), "the mesh to be built (run `task up`)", f"no {path}")
    con = duckdb.connect(str(path), read_only=True)
    try:
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


def count(db: str | Path, table: str, where: str = "") -> int:
    """Number of rows in ``table`` (optionally ``WHERE <where>``)."""
    return query(db, f"SELECT count(*) FROM {table}" + (f" WHERE {where}" if where else ""))[0][0]


@contextmanager
def restoring(*paths: str | Path):
    """Copy files aside; on exit restore them whatever happened (normal exit, exception, KeyboardInterrupt).

    Yields ``{path: backup path}``, so a demo can compare against the original. A file that did not exist before
    is removed again. Files only, not directories.
    """
    originals = [Path(p) if Path(p).is_absolute() else ROOT / p for p in paths]
    with tempfile.TemporaryDirectory(prefix="demo-restore-") as tmp:
        backups: dict[Path, Path | None] = {}
        for i, path in enumerate(originals):
            if path.exists():
                backups[path] = Path(tmp) / f"{i}-{path.name}"
                shutil.copy2(path, backups[path])
            else:
                backups[path] = None
        try:
            yield {path: backup for path, backup in backups.items() if backup is not None}
        finally:
            for path, backup in backups.items():
                if backup is None:
                    path.unlink(missing_ok=True)
                else:
                    shutil.copy2(backup, path)


def rebuild() -> None:
    """Bring the mesh back to its ``task up`` state: regenerate every data set and run every product."""
    proc = sh("task", "sample", "run")
    expect(
        proc.returncode == 0, "`task sample run` to rebuild the mesh", f"exit {proc.returncode}: {proc.stderr.strip()}"
    )


def step(text: str) -> None:
    """Narrate what the demo is about to do."""
    print(f"\n==> {text}", flush=True)
