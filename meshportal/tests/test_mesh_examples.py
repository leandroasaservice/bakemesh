"""The plan's examples on the real mesh (criteria 11, 12, 15 to 20, 25 to 28, 30). Needs ``task up`` first."""

import sqlite3
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from meshportal import cards, index

ROOT = Path(__file__).resolve().parents[2]
PII = {"ordering.customers", "ordering.transactions", "marketing.campaign_audience"}


@pytest.fixture(scope="module")
def run():
    def go(*args):
        return subprocess.run([sys.executable, "-m", "meshportal", *args], cwd=ROOT, capture_output=True, text=True)

    return go


def listed(run, term) -> list[str]:
    proc = run("search", *term.split())
    return [line for line in proc.stdout.splitlines() if not line.startswith("  ")]


def matches(run, term) -> list[tuple[str, str]]:
    """``(head line, matched line)`` per match."""
    lines = run("search", *term.split()).stdout.splitlines()
    return list(zip(lines[0::2], lines[1::2]))


def ids(lines) -> list[str]:
    return [line.split()[0] for line in lines]


def card(run, cid) -> list[str]:
    proc = run("show", cid)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.splitlines()


def section(lines, head) -> list[str]:
    """The indented lines under ``head`` (``  Reads:``), up to the next line at the same indent."""
    i = lines.index(head)
    out = []
    for line in lines[i + 1 :]:
        if not line.startswith("    "):
            break
        out.append(line.strip())
    return out


# --- search ----------------------------------------------------------------------------------------------------------


def test_search_customer_lists_ordering_customers_first(run):
    assert ids(listed(run, "customer"))[0] == "ordering.customers"


def test_search_customers_equals_customer(run):
    assert listed(run, "customers") == listed(run, "customer") != []


def test_search_email_lists_the_two_products_with_an_email_column(run):
    found = matches(run, "email")
    assert {head.split()[0] for head, _ in found} == {"ordering.customers", "marketing.campaign_audience"}
    for _, matched in found:
        assert "column email" in matched.removeprefix("  matched: ").split(", ")


def test_search_pii_lists_the_three_products_with_a_pii_column(run):
    # four versions: ordering.transactions v1.0.0 and v2.0.0 both tag card_last4 (AD-016)
    assert set(ids(listed(run, "pii"))) == PII and len(listed(run, "pii")) == 4


def test_search_unit_price_cents_lists_products_v2_only(run):
    lines = listed(run, "unit_price_cents")
    assert "catalog.products v2.1.0 (active) Cookie menu" in lines
    assert not any(line.startswith("catalog.products v1.0.0") for line in lines)


def test_search_campaign_franchise_lists_only_contracts_with_both_words(run):
    both = set(ids(listed(run, "campaign franchise")))
    assert both
    assert both == set(ids(listed(run, "campaign"))) & set(ids(listed(run, "franchise")))
    assert both < set(ids(listed(run, "campaign"))) | set(ids(listed(run, "franchise")))


def test_search_ordering_dot_customers_lists_ordering_customers(run):
    proc = run("search", "ordering.customers")
    assert proc.returncode == 0 and proc.stderr == ""
    assert "ordering.customers" in ids(listed(run, "ordering.customers"))


def test_search_supplier_never_lists_the_acl_feed(run):
    found = ids(listed(run, "supplier"))
    assert "catalog.ingredients" in found and "catalog.supplier-feed" not in found


def test_search_menu_lists_both_product_versions_with_their_status(run):
    lines = listed(run, "menu")
    assert "catalog.products v1.0.0 (deprecated) Cookie menu" in lines
    assert "catalog.products v2.1.0 (active) Cookie menu" in lines


# --- show ------------------------------------------------------------------------------------------------------------


def test_show_catalog_products_prints_v1_then_v2_with_their_schemas(run):
    lines = card(run, "catalog.products")
    heads = [line for line in lines if line.startswith("catalog.products v")]
    assert heads == ["catalog.products v1.0.0 (deprecated) Cookie menu", "catalog.products v2.1.0 (active) Cookie menu"]
    v2 = lines.index(heads[1])
    assert "  Port products.products: warehouse/catalog.duckdb products.products" in lines[:v2]
    assert "  Port products_v2.products: warehouse/catalog.duckdb products_v2.products" in lines[v2:]


def test_show_campaign_audience_reads_with_each_access_suffix(run):
    reads = section(card(run, "marketing.campaign_audience"), "  Reads:")
    assert "customers: ordering.customers v1.0.0 customers.customers (restricted columns in clear)" in reads
    assert (
        "transactions: ordering.transactions v2.0.0 transactions_v2.transactions (restricted columns hashed)" in reads
    )
    assert "franchises: ordering.franchises v1.0.0 franchises.franchises" in reads


def test_show_franchise_campaign_summary_reads_its_own_domain_in_clear(run):
    reads = section(card(run, "marketing.franchise_campaign_summary"), "  Reads:")
    assert (
        "campaign_audience: marketing.campaign_audience v1.0.0 campaign_audience.campaign_audience "
        "(restricted columns in clear)" in reads
    )


def test_show_ingredients_reads_the_supplier_feed_as_an_acl(run):
    reads = section(card(run, "catalog.ingredients"), "  Reads:")
    assert any(r.startswith("supplier_feed: catalog.supplier-feed v1.0.0 ") for r in reads)
    assert all(r.endswith("(external feed, ACL)") for r in reads if r.startswith("supplier_feed:"))


def test_show_catalog_products_read_by_per_version(run):
    lines = card(run, "catalog.products")
    v2 = lines.index("catalog.products v2.1.0 (active) Cookie menu")
    assert section(lines[:v2], "  Read by:") == [
        "recommendations.next_cookie v1.0.0 as products",
        "recommendations.product_affinity v1.0.0 as products",
    ]
    assert section(lines[v2:], "  Read by:") == [
        "marketing.campaign_audience v1.0.0 as products",
        "ordering.transactions v2.0.0 as product_names",
        "procurement.supply_risk v1.0.0 as products",
        "procurement.supply_risk v1.0.0 as recipe_lines",
    ]


def test_show_supply_risk_is_read_by_none(run):
    assert "  Read by: none" in card(run, "procurement.supply_risk")


def test_show_ordering_customers_gives_its_last_run_after_task_up(run):
    lines = card(run, "ordering.customers")
    (last,) = [line for line in lines if line.startswith("    last run: ")]
    assert last.startswith("    last run: published ") and last.endswith("  298 published, 2 quarantined")
    assert any(line.startswith("    last published: 20") for line in lines)


def test_show_ordering_customers_gives_its_inputs_entry_and_query(run):
    lines = [line.strip() for line in card(run, "ordering.customers")]
    i = lines.index("- name: customers")
    assert lines[i + 1 : i + 3] == [
        "contract: ordering/customers/contracts/customers.v1.odcs.yaml",
        "object: customers",
    ]
    assert (
        "query: ATTACH 'warehouse/ordering.duckdb' AS ordering (READ_ONLY); "
        "SELECT * FROM ordering.customers.customers LIMIT 10;" in lines
    )


def test_every_card_query_runs_against_the_built_warehouse(run):
    con = index.build(ROOT)
    queries = [p["query"] for cid, v in cards.keys(con) for p in cards.card(con, cid, v)["ports"]]
    assert len(queries) == 16  # one per port: products_v2.product_names and transactions_v2.transactions are new
    for query in queries:
        db = duckdb.connect()
        try:
            for statement in filter(str.strip, query.split(";")):
                rows = db.execute(statement).fetchall()
            assert rows, query
        finally:
            db.close()


def test_show_ordering_customers_has_the_access_section(run):
    lines = card(run, "ordering.customers")
    assert "  Access: restricted columns first_name, last_name, email, phone, postal_code" in lines
    assert "    granted in clear to: marketing.campaign_audience" in lines
    assert "    Other domains read these columns as SHA-256 digests; ask ordering-team for a roles grant." in lines


def test_show_ordering_franchises_has_no_access_section(run):
    assert not any(line.startswith("  Access:") for line in card(run, "ordering.franchises"))


def test_show_catalog_products_v1_is_superseded_and_still_read(run):
    lines = card(run, "catalog.products")
    v2 = lines.index("catalog.products v2.1.0 (active) Cookie menu")
    assert "  Superseded by catalog.products v2.1.0" in lines[:v2]
    assert "  Still read by: recommendations.next_cookie, recommendations.product_affinity" in lines[:v2]
    assert not any(line.startswith(("  Superseded by", "  Still read by")) for line in lines[v2:])


def test_show_supply_risk_counts_its_quality_rules_per_port(run):
    lines = card(run, "procurement.supply_risk")
    counts = [int(line.split(": ")[1]) for line in lines if line.startswith("    quality rules: ")]
    assert counts == [3, 1]  # product_risk, then ingredient_exposure: 4 in all


# --- build -----------------------------------------------------------------------------------------------------------


def test_build_on_the_mesh_prints_the_counts_and_writes_19_edges(run):
    proc = run("build")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "discovery: 12 contracts, 16 ports, 98 columns, 19 lineage edges -> discovery/\n"
    con = sqlite3.connect(ROOT / "discovery" / "index.sqlite")
    assert con.execute("SELECT count(*) FROM lineage").fetchone() == (19,)
    inputs = sum(1 for _ in con.execute("SELECT 1 FROM lineage GROUP BY consumer_id, consumer_version, input_name"))
    assert inputs == 19


def test_the_index_and_page_hold_no_domain_table_values(built_mesh):
    db = duckdb.connect(str(ROOT / "warehouse" / "ordering.duckdb"), read_only=True)
    try:
        emails = [e for (e,) in db.execute("SELECT email FROM customers.customers WHERE email IS NOT NULL").fetchall()]
        customer_ids = [
            str(c) for (c,) in db.execute("SELECT DISTINCT customer_id FROM transactions.transactions").fetchall()
        ]
    finally:
        db.close()
    assert len(emails) > 100 and len(customer_ids) > 100
    blobs = [
        (built_mesh / "index.sqlite").read_bytes().decode("utf-8", "replace"),
        (built_mesh / "index.html").read_text(),
    ]
    for blob in blobs:
        assert not [e for e in emails if e in blob]
        # ids are short numbers that can occur by chance; a value only counts as leaked in a quoted JSON/SQL string
        assert not [c for c in customer_ids if len(c) >= 4 and f'"{c}"' in blob]


# --- lineage-graph C26: the domains table on the mesh -------------------------------------------------------------


def test_the_domains_table_on_the_mesh_has_5_rows_and_catalogs_first_paragraph(built_mesh):
    con = sqlite3.connect(built_mesh / "index.sqlite")
    rows = {d: (readme, desc) for d, readme, desc in con.execute("SELECT * FROM domains")}
    assert sorted(rows) == ["catalog", "marketing", "ordering", "procurement", "recommendations"]
    assert all(readme == f"{d}/README.md" and desc for d, (readme, desc) in rows.items())
    readme, description = rows["catalog"]
    assert description.startswith("Catalog owns two things: what Bakehouse can buy and what it sells.")
    assert description.endswith(
        "The owner of every contract in the domain is `catalog-team` (`team` with `role: owner`)."
    )
    assert "This page covers the domain." not in description and "\n" not in description
