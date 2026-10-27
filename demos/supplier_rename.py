"""BH-18: the supplier renames INGREDIENT to INGREDIENT_NAME.

Expected: catalog/ingredients fails before its transform, naming the missing INGREDIENT, and the published
ingredient_sources table keeps its rows. Exits 0 only if that happened; restores and rebuilds the mesh either way.

    task demo:supplier-rename
"""

import sys

from _harness import DemoFailed, count, expect, expect_failure, rebuild, sh, step


def main() -> int:
    try:
        before = count("catalog", "ingredients.ingredient_sources")
        step(f"baseline: catalog.ingredients publishes {before} rows in ingredients.ingredient_sources")

        step("the supplier renames the column INGREDIENT to INGREDIENT_NAME in its feed")
        generated = sh("uv", "run", "python", "catalog/ingredients/generate_sample.py", "--scenario", "rename-column")
        expect(generated.returncode == 0, "the rename-column feed to be written", generated.stderr.strip())

        step("run catalog/ingredients: the ACL contract is the only reader of the feed")
        stderr = expect_failure(
            sh("uv", "run", "python", "catalog/ingredients/run.py"), "meshkit: ", "missing ['INGREDIENT']"
        )
        expect(stderr.count("meshkit: ") == 1, "exactly one meshkit error line", repr(stderr))

        step("the published table is untouched: nothing downstream sees the supplier's change")
        after = count("catalog", "ingredients.ingredient_sources")
        expect(after == before, f"{before} published rows unchanged", f"{after} rows")
        print(f"  ingredients.ingredient_sources still holds {after} rows")
        step("PASS: the ACL failed fast on the renamed column")
        return 0
    except DemoFailed as err:
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    finally:
        step("restore: rebuild the mesh to its `task up` state")
        rebuild()


if __name__ == "__main__":
    raise SystemExit(main())
