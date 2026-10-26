"""BH-21: Catalog breaks the products v1 contract, in two ways.

(a) Catalog renames product_name in its published v1 table without going through the gate: the consumer,
    recommendations/product_affinity, fails before its transform, naming catalog.products 1.0.0, object products and
    column product_name, and its published table is unchanged.
(b) Catalog renames the property in products.v1.odcs.yaml in place, without a major bump: the versioning check fails
    listing the removed property. The contract file is restored afterwards.

Exits 0 only if both happened; restores and rebuilds the mesh either way.

    task demo:upstream-break
"""

import sys

import duckdb
from _harness import ROOT, DemoFailed, count, expect, expect_failure, rebuild, restoring, sh, step

CATALOG_DB = ROOT / "warehouse" / "catalog.duckdb"
V1 = ROOT / "catalog" / "products" / "contracts" / "products.v1.odcs.yaml"
RENAMED = "      - name: product_name\n"


def half_a() -> None:
    published = count("recommendations", "product_affinity.product_affinity")
    step(f"(a) baseline: recommendations.product_affinity publishes {published} rows from catalog.products v1")

    step("(a) Catalog renames product_name to name in products.products, bypassing its own contract gate")
    con = duckdb.connect(str(CATALOG_DB))
    try:
        con.execute("ALTER TABLE products.products RENAME COLUMN product_name TO name")
    finally:
        con.close()

    step("(a) run recommendations/product_affinity: its input view is bound to the upstream contract")
    expect_failure(
        sh("uv", "run", "python", "recommendations/product_affinity/run.py"),
        "meshkit: ",
        "catalog.products",
        "1.0.0",
        "object products",
        "column product_name is missing",
    )
    after = count("recommendations", "product_affinity.product_affinity")
    expect(after == published, f"{published} published rows unchanged", f"{after} rows")
    print(f"  recommendations.product_affinity still holds {after} rows")


def half_b() -> None:
    step("(b) Catalog renames the property product_name in products.v1.odcs.yaml without bumping the major version")
    original = V1.read_text()
    with restoring(V1) as backups:
        edited = original.replace(RENAMED, "      - name: name\n", 1)
        expect(edited != original, f"`{RENAMED.strip()}` in {V1.name}", "no such line")
        V1.write_text(edited)
        proc = sh("uv", "run", "python", "-m", "meshkit.versioning", "--before", backups[V1], "--after", V1)
        print(f"  {proc.stdout.strip()}")
        expect(proc.returncode == 1, "the versioning check to exit 1", f"exit {proc.returncode}: {proc.stderr.strip()}")
        expect("product_name" in proc.stdout, "the removed property product_name listed", repr(proc.stdout))
        expect("NOT allowed" in proc.stdout, "the change rejected because the major stays 1", repr(proc.stdout))
    expect(V1.read_text() == original, f"{V1.name} restored", "a modified file")


def main() -> int:
    try:
        half_a()
        half_b()
        step("PASS: the consumer failed fast on the broken upstream, and the contract change was rejected")
        return 0
    except DemoFailed as err:
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    finally:
        step("restore: rebuild the mesh to its `task up` state")
        rebuild()


if __name__ == "__main__":
    raise SystemExit(main())
