"""AD-016: the tills sell a cookie Catalog has not listed.

Expected: ordering/transactions still publishes. v2, which looks each sale's name up in Catalog's product_names,
quarantines the 12 sales of Seoul Sesame under `product_id not_null` beside the 3 planted quantity = 0 sales; v1, which
carries only the name, publishes them. Exits 0 only if that happened; restores and rebuilds the mesh either way.

    task demo:unknown-cookie
"""

import sys

from _harness import DemoFailed, count, expect, query, rebuild, sh, step

UNKNOWN = 12


def latest_run() -> str:
    """Id of ordering/transactions' most recent run (the quarantine tables are append-only)."""
    return query(
        "ordering", "SELECT run_id FROM ops.runs WHERE product = 'transactions' ORDER BY started_at DESC LIMIT 1"
    )[0][0]


def quarantined(table: str, run_id: str) -> dict[str, int]:
    rows = query(
        "ordering", f"SELECT rule, count(*) FROM ops.{table} WHERE run_id = ? GROUP BY rule ORDER BY rule", run_id
    )
    return dict(rows)


def main() -> int:
    try:
        step("the tills ring 12 sales up as Seoul Sesame, a cookie Catalog has not listed in product_names")
        generated = sh(
            "uv", "run", "python", "ordering/transactions/generate_sample.py", "--scenario", "unknown-cookie"
        )
        expect(generated.returncode == 0, "the unknown-cookie till data to be written", generated.stderr.strip())

        step("run ordering/transactions: v2 looks each name up in Catalog's product_names, v1 keeps the name only")
        ran = sh("uv", "run", "python", "ordering/transactions/run.py")
        expect(ran.returncode == 0, "ordering/transactions to publish", f"exit {ran.returncode}: {ran.stderr.strip()}")

        step("v2 quarantined the unknown name under product_id; v1 published it")
        run_id = latest_run()
        v2 = quarantined("transactions_v2__transactions__quarantine", run_id)
        unknown = v2.get("product_id not_null", 0)
        expect(unknown == UNKNOWN, f"{UNKNOWN} sales quarantined on product_id", str(unknown))
        v2_published = count("ordering", "transactions_v2.transactions")
        expect(v2_published == 2985, "2,985 sales published in v2", str(v2_published))
        v1 = quarantined("transactions__transactions__quarantine", run_id)
        v1_published = count("ordering", "transactions.transactions")
        expect(v1_published == 2997, "2,997 sales published in v1", str(v1_published))
        print(f"  transactions v2.0.0: published {v2_published}, quarantined {sum(v2.values())} {v2}")
        print(f"  transactions v1.0.0: published {v1_published}, quarantined {sum(v1.values())}")
        step("PASS: a name Catalog has not listed is quarantined once, at the source, not dropped by each reader")
        return 0
    except DemoFailed as err:
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    finally:
        step("restore: rebuild the mesh to its `task up` state")
        rebuild()


if __name__ == "__main__":
    raise SystemExit(main())
