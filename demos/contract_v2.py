"""BH-22: products v1 and v2 live side by side.

Expected: the versioning check between v1 and v2 reports the breaking change and passes because the major was bumped;
both published tables hold the same product_ids; Recommendations (still on v1) prints the deprecation warning and
Marketing (on v2) prints none. Nothing is broken here, so there is nothing to restore but the rebuild at the end.

    task demo:contract-v2
"""

import sys

from _harness import ROOT, DemoFailed, expect, query, rebuild, sh, step

V1 = ROOT / "catalog" / "products" / "contracts" / "products.v1.odcs.yaml"
V2 = ROOT / "catalog" / "products" / "contracts" / "products.v2.odcs.yaml"


def run_ok(product: str):
    proc = sh("uv", "run", "python", f"{product}/run.py")
    expect(proc.returncode == 0, f"{product} to run", f"exit {proc.returncode}: {proc.stderr.strip()}")
    return proc


def main() -> int:
    try:
        step("products v2 changes unit_price to unit_price_cents: breaking, so the major goes from 1 to 2")
        proc = sh("uv", "run", "python", "-m", "meshkit.versioning", "--before", V1, "--after", V2)
        print("  " + proc.stdout.strip().replace("\n", "\n  "))
        expect(proc.returncode == 0, "the versioning check to pass", f"exit {proc.returncode}: {proc.stdout.strip()}")
        expect("unit_price" in proc.stdout, "the breaking change on unit_price listed", repr(proc.stdout))
        expect("allowed (major 1 → 2)" in proc.stdout, "the change allowed by the major bump", repr(proc.stdout))
        expect("NOT allowed" not in proc.stdout, "no change rejected", repr(proc.stdout))

        step("both majors stay published, and describe the same cookies")
        v1 = {r[0] for r in query("catalog", "SELECT product_id FROM products.products")}
        v2 = {r[0] for r in query("catalog", "SELECT product_id FROM products_v2.products")}
        expect(
            v1 == v2 and len(v1) == 6,
            "the same 6 product_ids in products and products_v2",
            f"{sorted(v1)} vs {sorted(v2)}",
        )
        print(f"  products.products and products_v2.products both hold {sorted(v1)}")

        step("Recommendations still reads v1: the deprecation warning is printed")
        for product in ("recommendations/product_affinity", "recommendations/next_cookie"):
            stderr = run_ok(product).stderr
            expect("deprecated" in stderr, f"{product} to warn that products v1 is deprecated", repr(stderr))
            print(f"  {product}: {stderr.strip().splitlines()[0]}")

        step("Marketing has migrated to v2: no warning")
        stderr = run_ok("marketing/campaign_audience").stderr
        expect("deprecated" not in stderr, "marketing/campaign_audience to print no deprecation warning", repr(stderr))
        print("  marketing/campaign_audience: no deprecation warning")
        step("PASS: v1 and v2 coexist; only the consumer that has not migrated is warned")
        return 0
    except DemoFailed as err:
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    finally:
        step("restore: rebuild the mesh to its `task up` state")
        rebuild()


if __name__ == "__main__":
    raise SystemExit(main())
