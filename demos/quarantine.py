"""BH-19: row quarantine, then the circuit breaker.

Baseline: the ACL quarantines 3 supplier rows, customers 2 rows, transactions 3 rows, each labelled with the rule that
caught it. Then the till writes enough quantity = 0 rows to exceed the transactions contract's quarantine_threshold_pct:
the run fails, the published table is unchanged and the new bad rows sit in quarantine. Exits 0 only if that
happened; restores and rebuilds the mesh either way.

    task demo:quarantine
"""

import sys

from _harness import DemoFailed, count, expect, expect_failure, query, rebuild, sh, step

BASELINE = [  # (database, product, quarantine table, expected rows per rule label)
    ("catalog", "ingredients", "acl__supplier_feed__quarantine", {"INGREDIENT not_null": 1, "LATITUDE <=": 1, "CONTINENT pattern": 1}),
    ("ordering", "customers", "customers__customers__quarantine", {"email pattern": 2}),
    ("ordering", "transactions", "transactions__transactions__quarantine", {"quantity >=": 3}),
]  # fmt: skip


def latest_run(db: str, product: str) -> str:
    """Id of the product's most recent run, published or failed (the quarantine tables are append-only)."""
    return query(db, "SELECT run_id FROM ops.runs WHERE product = ? ORDER BY started_at DESC LIMIT 1", product)[0][0]


def quarantined(db: str, table: str, run_id: str) -> dict[str, int]:
    rows = query(db, f"SELECT rule, count(*) FROM ops.{table} WHERE run_id = ? GROUP BY rule", run_id)
    return dict(rows)


def main() -> int:
    try:
        step("start from a freshly built mesh")
        rebuild()

        step("baseline: what each product quarantined on its last run, labelled with the rule that caught it")
        for db, product, table, expected in BASELINE:
            found = quarantined(db, table, latest_run(db, product))
            expect(found == expected, f"{product} to quarantine {expected}", str(found))
            print(f"  {product}: {sum(found.values())} quarantined {found}")
        baseline_run = latest_run("ordering", "transactions")
        published = count("ordering", "transactions.transactions")
        expect(published == 2997, "2,997 published transactions", str(published))

        step("the till writes 200 more quantity = 0 rows: 203 of 3,000 breach quantity >= 1")
        generated = sh(
            "uv", "run", "python", "ordering/transactions/generate_sample.py", "--scenario", "over-threshold"
        )
        expect(generated.returncode == 0, "the over-threshold till data to be written", generated.stderr.strip())

        step("run ordering/transactions: 6.8% quarantined is over the contract's 5% threshold")
        expect_failure(
            sh("uv", "run", "python", "ordering/transactions/run.py"),
            "meshkit: ",
            "quarantine threshold",
            "203 of 3000",
        )

        step("the breaker kept the last good snapshot and the bad rows are in quarantine")
        after = count("ordering", "transactions.transactions")
        expect(after == published, f"{published} published rows unchanged", f"{after} rows")
        failed_run = latest_run("ordering", "transactions")
        expect(failed_run != baseline_run, "a new run of ordering/transactions", "the baseline run")
        found = quarantined("ordering", "transactions__transactions__quarantine", failed_run)
        expect(found == {"quantity >=": 203}, "203 new rows quarantined on quantity >=", str(found))
        print(f"  transactions.transactions still holds {after} rows; the failed run quarantined {found}")
        step("PASS: bad rows are quarantined by rule, and past the threshold the publish is blocked")
        return 0
    except DemoFailed as err:
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    finally:
        step("restore: rebuild the mesh to its `task up` state")
        rebuild()


if __name__ == "__main__":
    raise SystemExit(main())
