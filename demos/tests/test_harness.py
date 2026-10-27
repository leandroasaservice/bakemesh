"""Unit tests of the demo harness helpers (BH-18..BH-22 shared behaviour, the "demo interrupted" edge case).

They touch only temporary files, so they are parallel-safe.
"""

import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _harness as h  # noqa: E402


def proc(returncode: int, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(["fake", "cmd"], returncode, stdout, stderr)


# --- sh ----------------------------------------------------------------------------------------------------------------


def test_sh_runs_from_the_mesh_root_and_captures_output_without_raising_on_failure():
    ok = h.sh("pwd")
    assert ok.returncode == 0 and ok.stdout.strip() == str(h.ROOT)
    bad = h.sh(sys.executable, "-c", "import sys; print('out'); sys.exit('boom')")
    assert bad.returncode == 1 and bad.stdout.strip() == "out" and bad.stderr.strip() == "boom"


# --- expect_failure ------------------------------------------------------------------------------------------------


def test_expect_failure_accepts_a_non_zero_exit_with_every_needle_in_stderr(capsys):
    stderr = "meshkit: catalog.ingredients [catalog.supplier-feed] broke a guarantee: missing INGREDIENT\n"
    assert h.expect_failure(proc(1, stderr=stderr), "INGREDIENT", "catalog.ingredients") == stderr
    assert "INGREDIENT" in capsys.readouterr().out  # the demo shows the failure it caused


def test_expect_failure_rejects_exit_0_even_when_the_needles_are_there():
    with pytest.raises(h.DemoFailed, match=r"expected .* to fail, got exit 0"):
        h.expect_failure(proc(0, stderr="INGREDIENT"), "INGREDIENT")


def test_expect_failure_rejects_a_missing_needle_and_names_it():
    with pytest.raises(
        h.DemoFailed, match=r"expected stderr to contain \['transaction_id'\], got stderr 'something else'"
    ):
        h.expect_failure(proc(1, stderr="something else"), "something", "transaction_id")


def test_expect_failure_looks_in_stderr_only():
    with pytest.raises(h.DemoFailed):
        h.expect_failure(proc(1, stdout="INGREDIENT", stderr="other"), "INGREDIENT")


def test_expect_reports_what_was_expected_and_what_happened():
    h.expect(True, "x", "y")
    with pytest.raises(h.DemoFailed, match="^expected 2,997 rows, got 3,001$"):
        h.expect(False, "2,997 rows", "3,001")


# --- count / query -------------------------------------------------------------------------------------------------


@pytest.fixture
def db(tmp_path) -> Path:
    path = tmp_path / "t.duckdb"
    con = duckdb.connect(str(path))
    con.execute("CREATE SCHEMA s; CREATE TABLE s.t AS SELECT * FROM range(10) r(i)")
    con.close()
    return path


def test_count_reads_the_rows_of_a_table_and_applies_an_optional_filter(db):
    assert h.count(db, "s.t") == 10
    assert h.count(db, "s.t", "i >= 7") == 3
    assert h.query(db, "SELECT i FROM s.t WHERE i < ? ORDER BY i", 2) == [(0,), (1,)]


def test_count_connection_is_read_only_and_closed_straight_after(db):
    h.count(db, "s.t")
    con = duckdb.connect(str(db))  # a writer can open the file: nothing is still holding it
    con.execute("INSERT INTO s.t VALUES (99)")
    con.close()
    assert h.count(db, "s.t") == 11
    with pytest.raises(duckdb.Error):
        h.query(db, "INSERT INTO s.t VALUES (100)")


def test_count_on_a_mesh_that_is_not_built_says_so(tmp_path):
    with pytest.raises(h.DemoFailed, match=r"expected the mesh to be built \(run `task up`\), got no .*missing.duckdb"):
        h.count(tmp_path / "missing.duckdb", "s.t")


def test_a_bare_database_name_means_the_warehouse_file_of_that_domain(monkeypatch, tmp_path):
    (tmp_path / "warehouse").mkdir()
    con = duckdb.connect(str(tmp_path / "warehouse" / "dom.duckdb"))
    con.execute("CREATE TABLE t AS SELECT 1 AS a")
    con.close()
    monkeypatch.setattr(h, "ROOT", tmp_path)
    assert h.count("dom", "t") == 1


# --- restoring -----------------------------------------------------------------------------------------------------


@pytest.fixture
def files(tmp_path) -> tuple[Path, Path]:
    a, b = tmp_path / "a.yaml", tmp_path / "b.sql"
    a.write_text("original a")
    b.write_text("original b")
    return a, b


def test_restoring_puts_the_files_back_after_a_normal_exit(files):
    a, b = files
    with h.restoring(a, b):
        a.write_text("changed")
        b.unlink()
    assert (a.read_text(), b.read_text()) == ("original a", "original b")


def test_restoring_puts_the_files_back_after_an_exception_and_lets_it_propagate(files):
    a, b = files
    with pytest.raises(RuntimeError, match="demo blew up"):
        with h.restoring(a, b):
            a.write_text("changed")
            b.write_text("changed")
            raise RuntimeError("demo blew up")
    assert (a.read_text(), b.read_text()) == ("original a", "original b")


def test_restoring_puts_the_files_back_after_a_keyboard_interrupt(files):
    a, b = files
    with pytest.raises(KeyboardInterrupt):
        with h.restoring(a, b):
            a.write_text("changed")
            raise KeyboardInterrupt
    assert (a.read_text(), b.read_text()) == ("original a", "original b")


def test_restoring_yields_a_backup_of_each_original_for_comparison(files):
    a, b = files
    with h.restoring(a) as backups:
        a.write_text("changed")
        assert backups[a].read_text() == "original a" and backups[a] != a
        assert b not in backups
    assert a.read_text() == "original a"


def test_restoring_removes_a_file_the_block_created_and_resolves_relative_paths_from_the_mesh_root(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(h, "ROOT", tmp_path)
    with h.restoring("new.txt"):
        (tmp_path / "new.txt").write_text("created")
    assert not (tmp_path / "new.txt").exists()
    (tmp_path / "old.txt").write_text("old")
    with h.restoring("old.txt"):
        (tmp_path / "old.txt").write_text("new")
    assert (tmp_path / "old.txt").read_text() == "old"


def test_restoring_leaves_no_backup_behind(files, tmp_path):
    a, _ = files
    with h.restoring(a) as backups:
        backup = backups[a]
    assert not backup.exists()


# --- rebuild / step ------------------------------------------------------------------------------------------------


def test_rebuild_runs_task_sample_run_and_fails_loudly_when_it_fails(monkeypatch):
    calls = []
    monkeypatch.setattr(h, "sh", lambda *cmd: calls.append(cmd) or proc(0))
    h.rebuild()
    assert calls == [("task", "sample", "run")]
    monkeypatch.setattr(h, "sh", lambda *cmd: proc(1, stderr="catalog is locked"))
    with pytest.raises(h.DemoFailed, match="rebuild the mesh, got exit 1: catalog is locked"):
        h.rebuild()


def test_step_narrates_on_stdout(capsys):
    h.step("the supplier renames INGREDIENT")
    out = capsys.readouterr()
    assert "the supplier renames INGREDIENT" in out.out and out.err == ""
