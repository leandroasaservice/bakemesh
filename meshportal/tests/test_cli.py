"""``python -m meshportal search`` and ``show``: output and exit codes (Surface, criteria 10, 13, 14, 23)."""

import pytest


@pytest.fixture
def small(mesh):
    mesh.add("ordering", "customers", "customers.v1.odcs.yaml", mesh.contract(
        "ordering.customers", "ordering", "customers",
        [mesh.obj("customers", mesh.prop("customer_id", primaryKey=True), mesh.prop("email", description="Address."))],
        name="Customers", description={"purpose": "One row per customer."},
    ))  # fmt: skip
    mesh.add("ordering", "franchises", "franchises.v1.odcs.yaml", mesh.contract(
        "ordering.franchises", "ordering", "franchises", [mesh.obj("franchises", mesh.prop("franchise_id"))],
        name="Franchises", description={"purpose": "One row per franchise."},
    ))  # fmt: skip
    return mesh


def test_search_prints_a_line_and_a_matched_line_per_match_and_exits_0(small, cli):
    proc = cli("search", "email", "--root", str(small.root))
    assert proc.returncode == 0
    assert proc.stdout.splitlines() == [
        "ordering.customers v1.0.0 (active) Customers",
        "  matched: column email",
    ]
    proc = cli("search", "one", "row", "--root", str(small.root))
    assert proc.returncode == 0
    lines = proc.stdout.splitlines()
    assert set(lines[0::2]) == {  # the order is bm25's (test_search.py)
        "ordering.customers v1.0.0 (active) Customers",
        "ordering.franchises v1.0.0 (active) Franchises",
    }
    assert lines[1::2] == ["  matched: purpose", "  matched: purpose"]


def test_a_lone_quote_matches_nothing_and_exits_1(small, cli):
    proc = cli("search", '"', "--root", str(small.root))
    assert proc.returncode == 1
    assert proc.stdout == ""
    assert proc.stderr.strip() == "no output contract matches '\"'"


def test_no_match_prints_the_message_on_stderr_and_exits_1(small, cli):
    proc = cli("search", "zzzz", "--root", str(small.root))
    assert (proc.returncode, proc.stdout, proc.stderr) == (1, "", "no output contract matches 'zzzz'\n")


def test_search_without_a_term_prints_usage_and_exits_2(small, cli):
    proc = cli("search", "--root", str(small.root))
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert proc.stderr.startswith("usage: python -m meshportal search")


@pytest.mark.parametrize("command", ["search email", "show ordering.customers", "build"])
def test_an_unknown_option_prints_usage_and_exits_2(small, cli, command):
    proc = cli(*command.split(), "--frobnicate", "--root", str(small.root))
    assert proc.returncode == 2
    assert proc.stderr.startswith("usage: ")


def test_show_an_unknown_id_exits_1(small, cli):
    proc = cli("show", "ordering.nope", "--root", str(small.root))
    assert (proc.returncode, proc.stdout, proc.stderr) == (
        1,
        "",
        "meshkit: no output contract with id 'ordering.nope'\n",
    )


def test_show_without_an_id_prints_usage_and_exits_2(small, cli):
    proc = cli("show", "--root", str(small.root))
    assert proc.returncode == 2
    assert proc.stderr.startswith("usage: python -m meshportal show")


def test_show_a_known_id_exits_0(small, cli):
    proc = cli("show", "ordering.customers", "--root", str(small.root))
    assert proc.returncode == 0
    assert proc.stdout.startswith("ordering.customers v1.0.0 (active) Customers\n")
