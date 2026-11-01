"""Run state per port (criteria 20 to 22, 28): the last run, the last runs, and the freshness verdict."""

import subprocess
import sys
from datetime import timedelta

from meshportal import cards, index

DAILY = [{"property": "frequency", "value": 1, "unit": "day"}]


def products(mesh, version="1.0.0", sla=DAILY, domain="catalog"):
    doc = mesh.contract(
        f"{domain}.products", domain, f"products_v{version[0]}", [mesh.obj("products", mesh.prop("product_id"))],
        version=version, slaProperties=sla,
    )  # fmt: skip
    mesh.add(domain, "products", f"products.v{version[0]}.odcs.yaml", doc)
    return f"products_v{version[0]}.products"


def port_status(mesh, at, cid="catalog.products", version="1.0.0"):
    con = index.build(mesh.root, now=at)
    return cards.card(con, cid, version)["ports"][0]


def test_the_last_run_is_keyed_by_contract_id_version_and_port(mesh, at):
    port = products(mesh)
    v2_port = products(mesh, version="2.0.0")
    mesh.runs(
        "catalog",
        ("catalog.products", "1.0.0", port, "published", at - timedelta(hours=5), 10, 1),
        ("catalog.products", "1.0.0", port, "failed", at - timedelta(hours=2), 0, 0),
        ("catalog.products", "2.0.0", v2_port, "published", at - timedelta(hours=1), 99, 9),  # another version
        ("catalog.products", "1.0.0", "products_v1.other", "published", at - timedelta(minutes=5), 77, 7),  # port
        ("catalog.other", "1.0.0", port, "published", at - timedelta(minutes=1), 55, 5),  # another contract
    )
    s = port_status(mesh, at)["status"]
    assert (s["last_status"], s["last_published_rows"], s["last_quarantined_rows"]) == ("failed", 0, 0)
    assert s["last_finished_at"] == str(at - timedelta(hours=2))
    assert s["last_published_at"] == str(at - timedelta(hours=5))
    v2 = port_status(mesh, at, version="2.0.0")["status"]
    assert (v2["last_status"], v2["last_published_rows"], v2["last_quarantined_rows"]) == ("published", 99, 9)


def test_freshness_verdict(tmp_path, at, mesh):
    Mesh = type(mesh)

    def case(name, sla=DAILY, runs=(), with_file=True):
        m = Mesh(tmp_path / name)
        port = products(m, sla=sla)
        if with_file:
            m.runs("catalog", *[("catalog.products", "1.0.0", port, st, at - age, 1, 0) for st, age in runs])
        return port_status(m, at)["status"]["freshness_detail"]

    hour, day = timedelta(hours=1), timedelta(days=1)
    assert case("fresh", runs=[("published", hour)]) == "fresh"
    assert case("boundary", runs=[("published", day)]) == "fresh"
    second = timedelta(seconds=1)
    assert case("past", runs=[("published", day + second)]) == "stale (last published 1 days ago, promised every 1 day)"
    half = [{"property": "frequency", "value": 0.5, "unit": "day"}]
    assert case("half-fresh", sla=half, runs=[("published", 11 * hour)]) == "fresh"
    assert case("half-stale", sla=half, runs=[("published", 13 * hour)]) == (
        "stale (last published 13 hours ago, promised every 0.5 day)"
    )
    assert case("stale", runs=[("published", 2 * day)]) == "stale (last published 2 days ago, promised every 1 day)"
    fortnight = [{"property": "frequency", "value": 1, "unit": "fortnight"}]
    assert case("fortnight", sla=fortnight, runs=[("published", hour)]) == "no sla"
    assert case("no-frequency", sla=None, runs=[("published", hour)]) == "no sla"
    assert case("absent", with_file=False) == "never published"
    assert case("failed-only", runs=[("failed", hour)]) == "never published"

    keyed = Mesh(tmp_path / "keyed")
    v1, v2 = products(keyed), products(keyed, version="2.0.0")
    keyed.runs(
        "catalog",
        ("catalog.products", "1.0.0", v1, "published", at - hour, 1, 0),
        ("catalog.products", "2.0.0", v2, "published", at - 3 * day, 1, 0),
    )
    assert port_status(keyed, at)["status"]["freshness"] == "fresh"
    assert port_status(keyed, at, version="2.0.0")["status"]["freshness"] == "stale"


HOLD = """
import duckdb, sys
con = duckdb.connect(sys.argv[1])
print("holding", flush=True)
sys.stdin.read()
"""


def assert_unknown(mesh, cli, port):
    out = mesh.root / "discovery"
    for args in (["show", "catalog.products"], ["build", "--out", str(out)]):
        proc = cli(*args, "--root", str(mesh.root))
        assert proc.returncode == 0, proc.stderr
        assert proc.stderr.startswith("meshkit: warning: cannot read warehouse/catalog.duckdb: "), proc.stderr
    show = cli("show", "catalog.products", "--root", str(mesh.root)).stdout.splitlines()
    assert "    last run: unknown" in show and "    freshness: unknown" in show
    assert "catalog.products v1.0.0 (active) Products" in show  # the contract facts are all there
    assert any(line.startswith("  purpose: ") for line in show)


def test_a_domain_file_held_for_writing_reads_as_unknown_and_exits_0(mesh, cli, at):
    port = products(mesh)
    mesh.runs("catalog", ("catalog.products", "1.0.0", port, "published", at, 1, 0))
    holder = subprocess.Popen(
        [sys.executable, "-c", HOLD, str(mesh.root / "warehouse" / "catalog.duckdb")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    )  # fmt: skip
    try:
        assert holder.stdout.readline().strip() == "holding"
        assert_unknown(mesh, cli, port)
    finally:
        holder.stdin.close()
        holder.wait(timeout=30)


def test_a_domain_file_that_is_not_duckdb_reads_as_unknown_and_exits_0(mesh, cli):
    port = products(mesh)
    (mesh.root / "warehouse").mkdir(parents=True)
    (mesh.root / "warehouse" / "catalog.duckdb").write_bytes(b"this is not a DuckDB database\n" * 100)
    assert_unknown(mesh, cli, port)


def test_a_card_lists_the_ten_newest_runs_newest_first(mesh, at):
    port = products(mesh)
    mesh.runs("catalog", *[("catalog.products", "1.0.0", port, "published", at - timedelta(hours=h), h, 0)
                           for h in range(12)])  # fmt: skip
    runs = port_status(mesh, at)["runs"]
    assert [r["published_rows"] for r in runs] == list(range(10))  # 0 is the newest; 10 and 11 are left out
    con = index.build(mesh.root, now=at)
    assert con.execute("SELECT count(*) FROM runs").fetchone() == (10,)


def test_a_frequency_that_is_not_a_number_is_no_sla(mesh, cli, at):
    port = products(mesh, sla=[{"property": "frequency", "value": "daily", "unit": "day"}])
    mesh.runs("catalog", ("catalog.products", "1.0.0", port, "published", at, 1, 0))
    assert port_status(mesh, at)["status"]["freshness_detail"] == "no sla"
    show = cli("show", "catalog.products", "--root", str(mesh.root))
    assert show.returncode == 0, show.stderr
    assert "    freshness: no sla" in show.stdout.splitlines()
    build = cli("build", "--root", str(mesh.root), "--out", str(mesh.root / "out"))
    assert build.returncode == 0, build.stderr
