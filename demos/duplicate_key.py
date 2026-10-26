"""BH-20: the till duplicates one transaction_id.

Expected: ordering/transactions fails naming transaction_id and the duplicated value, and the published
transactions table is unchanged. Exits 0 only if that happened; restores and rebuilds the mesh either way.

    task demo:duplicate-key
"""

import sys

from _harness import DemoFailed, count, expect, expect_failure, rebuild, sh, step


def main() -> int:
    try:
        published = count("ordering", "transactions.transactions")
        step(f"baseline: ordering.transactions publishes {published} rows")

        step("the till writes transaction 42 twice")
        generated = sh("uv", "run", "python", "ordering/transactions/generate_sample.py", "--scenario", "duplicate-key")
        expect(generated.returncode == 0, "the duplicate-key till data to be written", generated.stderr.strip())
        till = count("ordering", "till.transactions")
        copies = count("ordering", "till.transactions", "transaction_id = 42")
        expect(copies == 2, "two copies of transaction 42 in the till", f"{copies} (till holds {till} rows)")

        step("run ordering/transactions: a primary key must be unique, and quarantine cannot pick which copy is right")
        expect_failure(sh("uv", "run", "python", "ordering/transactions/run.py"), "meshkit: ", "transaction_id", "42")

        step("the published table is untouched")
        after = count("ordering", "transactions.transactions")
        expect(after == published, f"{published} published rows unchanged", f"{after} rows")
        print(f"  transactions.transactions still holds {after} rows")
        step("PASS: a duplicated key blocked the publish")
        return 0
    except DemoFailed as err:
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    finally:
        step("restore: rebuild the mesh to its `task up` state")
        rebuild()


if __name__ == "__main__":
    raise SystemExit(main())
