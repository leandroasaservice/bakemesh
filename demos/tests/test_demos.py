"""BH-18..BH-22 and AD-016 e2e: each demo exits 0 and leaves the mesh and the working tree as it found them.

Not parallel-safe: the demos rewrite the shared warehouse. Each case runs the demo through its Taskfile entry, so the
wiring is covered too. The tree is compared before and after (empty after, whenever it was clean before; the working
tree is clean in the committed state, so both readings agree).
"""

import hashlib
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

import duckdb
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
DEMOS = [
    "supplier-rename",
    "quarantine",
    "duplicate-key",
    "upstream-break",
    "contract-v2",
    "unknown-cookie",
]  # one entry per demo, in the order of the Taskfile `demos` task
HIDDEN_SCHEMAS = {"information_schema", "ops"}  # ops tables are an append-only log, not published state


def run(*cmd: str, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)


def porcelain() -> str:
    return run("git", "status", "--porcelain").stdout


def mesh_state() -> dict[str, int]:
    """Row count of every table of every domain warehouse file, except the ops log."""
    state = {}
    for db in sorted((ROOT / "warehouse").glob("*.duckdb")):
        con = duckdb.connect(str(db), read_only=True)
        try:
            tables = con.execute("SELECT table_schema, table_name FROM information_schema.tables").fetchall()
            for schema, table in tables:
                if schema not in HIDDEN_SCHEMAS:
                    state[f"{db.stem}.{schema}.{table}"] = con.execute(
                        f'SELECT count(*) FROM "{schema}"."{table}"'
                    ).fetchone()[0]
        finally:
            con.close()
    return state


def external_state() -> dict[str, str]:
    """Content hash of every file under external/ (the git-ignored supplier feed the demos rewrite)."""
    return {
        str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
        for f in sorted((ROOT / "external").rglob("*"))
        if f.is_file()
    }


@pytest.fixture(scope="module")
def built_mesh():
    assert run("task", "sample", "run").returncode == 0
    return mesh_state()


@pytest.fixture(scope="module")
def built_external(built_mesh):
    return external_state()


def test_every_demo_has_a_task_and_the_demos_task_runs_them_in_order():
    tasks = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]
    assert tasks["demos"]["cmds"] == [{"task": f"demo:{name}"} for name in DEMOS]
    for name in DEMOS:
        assert tasks[f"demo:{name}"]["cmds"] == [f"uv run python demos/{name.replace('-', '_')}.py"]


def test_the_mesh_state_helper_sees_the_published_tables(built_mesh):
    assert built_mesh["catalog.ingredients.ingredient_sources"] == 27
    assert built_mesh["ordering.transactions.transactions"] == 2997
    assert not any(".ops." in key for key in built_mesh)


def test_the_external_state_helper_sees_the_supplier_feed(built_external):
    assert list(built_external) == ["external/supplier/ingredients_feed.csv"]


def run_demo(name: str, built_mesh: dict[str, int], built_external: dict[str, str]) -> subprocess.CompletedProcess:
    tree = porcelain()
    proc = run("task", f"demo:{name}")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert porcelain() == tree, "the demo left changes in the working tree"
    assert mesh_state() == built_mesh, "the demo did not leave the mesh in its `task up` state"
    assert external_state() == built_external, "the demo did not restore the files under external/"
    return proc


def test_supplier_rename_fails_the_acl_before_the_transform_and_restores_the_mesh(built_mesh, built_external):
    proc = run_demo("supplier-rename", built_mesh, built_external)
    assert "missing ['INGREDIENT']" in proc.stdout  # the ACL's message, shown by the demo
    assert "ingredients.ingredient_sources still holds 27 rows" in proc.stdout
    assert "PASS" in proc.stdout


def test_quarantine_labels_each_baseline_rule_then_the_breaker_blocks_the_publish(built_mesh, built_external):
    proc = run_demo("quarantine", built_mesh, built_external)
    for label in ("INGREDIENT not_null", "LATITUDE <=", "CONTINENT pattern", "email pattern", "quantity >="):
        assert label in proc.stdout
    assert "quarantine threshold" in proc.stdout and "203 of 3000" in proc.stdout
    assert "transactions.transactions still holds 2997 rows" in proc.stdout
    assert "PASS" in proc.stdout


def test_duplicate_key_blocks_the_publish_naming_the_key_and_the_value(built_mesh, built_external):
    proc = run_demo("duplicate-key", built_mesh, built_external)
    assert "transaction_id" in proc.stdout and "duplicate value 42" in proc.stdout
    assert "transactions.transactions still holds 2997 rows" in proc.stdout
    assert "PASS" in proc.stdout


def test_upstream_break_fails_the_consumer_then_the_versioning_check_and_restores_the_contract(
    built_mesh, built_external
):
    contract = ROOT / "catalog" / "products" / "contracts" / "products.v1.odcs.yaml"
    original = contract.read_text()
    proc = run_demo("upstream-break", built_mesh, built_external)
    assert "catalog.products v1.0.0 object products: column product_name is missing" in proc.stdout  # (a)
    assert "property-added-or-removed at schema.products.properties.product_name" in proc.stdout  # (b)
    assert "PASS" in proc.stdout
    assert contract.read_text() == original


def till_zero_quantity_rows() -> int:
    con = duckdb.connect(str(ROOT / "warehouse" / "ordering.duckdb"), read_only=True)
    try:
        return con.execute("SELECT count(*) FROM till.transactions WHERE quantity = 0").fetchone()[0]
    finally:
        con.close()


INTERRUPT_AFTER = (
    "==> run ordering/transactions"  # the quarantine demo's step after the till wrote its 200 extra quantity = 0 rows
)
STEP_TIMEOUT = 600  # seconds the demo gets to reach INTERRUPT_AFTER (a full rebuild plus the over-threshold data)


def test_unknown_cookie_quarantines_the_unlisted_name_in_v2_keeps_it_in_v1_and_restores_the_mesh(
    built_mesh, built_external
):
    proc = run_demo("unknown-cookie", built_mesh, built_external)
    assert "transactions v2.0.0: published 2985, quarantined 15 {'product_id not_null': 12, 'quantity >=': 3}" in (
        proc.stdout
    )
    assert "transactions v1.0.0: published 2997, quarantined 3" in proc.stdout
    assert "restore: rebuild the mesh" in proc.stdout
    assert "PASS" in proc.stdout
    assert mesh_state()["ordering.transactions_v2.transactions"] == 2997


def test_unknown_cookie_fails_naming_the_counts_when_nothing_is_quarantined_and_still_rebuilds(monkeypatch, capsys):
    sys.path.insert(0, str(ROOT / "demos"))
    import unknown_cookie as demo

    rebuilt = []
    monkeypatch.setattr(demo, "rebuild", lambda: rebuilt.append(True))
    monkeypatch.setattr(demo, "sh", lambda *cmd: subprocess.CompletedProcess(cmd, 0, "", ""))
    monkeypatch.setattr(demo, "latest_run", lambda: "run-1")
    monkeypatch.setattr(demo, "quarantined", lambda table, run_id: {"quantity >=": 3})  # no product_id row
    monkeypatch.setattr(demo, "count", lambda db, table, where="": 2997)

    assert demo.main() == 1
    assert "expected 12 sales quarantined on product_id, got 0" in capsys.readouterr().err
    assert rebuilt  # the restore ran


def test_a_demo_interrupted_with_ctrl_c_still_restores_and_rebuilds_the_mesh(built_mesh, built_external):
    tree = porcelain()
    assert till_zero_quantity_rows() == 3  # the three planted rows (BH-04)
    demo = subprocess.Popen(
        [sys.executable, "demos/quarantine.py"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,  # its own process group, so the signal below reaches the whole tree as Ctrl-C does
        preexec_fn=lambda: signal.signal(
            signal.SIGINT, signal.SIG_DFL
        ),  # a runner that ignores SIGINT (a background job) must not leak that into the demo
    )
    watchdog = threading.Timer(
        STEP_TIMEOUT, lambda: os.killpg(demo.pid, signal.SIGKILL)
    )  # a stuck demo fails the test instead of hanging it
    watchdog.start()
    seen = []
    try:
        for (
            line
        ) in demo.stdout:  # wait on output, not on time: the interrupt must land after the till data was rewritten
            seen.append(line)
            if line.startswith(INTERRUPT_AFTER):
                break
        else:
            pytest.fail(
                f"the demo never printed {INTERRUPT_AFTER!r} within {STEP_TIMEOUT}s; output so far: {''.join(seen)!r}"
            )
    finally:
        watchdog.cancel()
    os.killpg(demo.pid, signal.SIGINT)
    out, err = demo.communicate(timeout=600)
    out = "".join(seen) + out
    assert demo.returncode != 0
    assert "PASS" not in out
    assert "restore: rebuild the mesh" in out
    assert till_zero_quantity_rows() == 3, (
        "the interrupted demo left the till's extra quantity = 0 rows: the restore rebuild did not run"
    )
    assert porcelain() == tree
    assert mesh_state() == built_mesh
    assert external_state() == built_external


def test_contract_v2_allows_the_major_bump_and_warns_only_the_consumer_still_on_v1(built_mesh, built_external):
    proc = run_demo("contract-v2", built_mesh, built_external)
    assert "unit_price -- allowed (major 1 → 2)" in proc.stdout
    assert "products_v2.products both hold ['ck-001', 'ck-002', 'ck-003', 'ck-004', 'ck-005', 'ck-006']" in proc.stdout
    assert "recommendations/product_affinity: meshkit: warning: catalog.products v1.0.0 is deprecated" in proc.stdout
    assert "recommendations/next_cookie: meshkit: warning: catalog.products v1.0.0 is deprecated" in proc.stdout
    assert "marketing/campaign_audience: no deprecation warning" in proc.stdout
    assert "PASS" in proc.stdout
