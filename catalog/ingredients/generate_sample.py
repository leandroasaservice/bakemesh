"""Simulate the supplier: write external/supplier/ingredients_feed.csv in the supplier's own vocabulary (BH-06).

Thirty literal rows over twelve suppliers and thirteen ingredients. Three rows are planted bad (a null
INGREDIENT, a LATITUDE of 123.4, a CONTINENT of Atlantis); matcha's only supplier is not approved. The
supplier's habits stay as they are: mixed case and stray spaces in INGREDIENT, Y/N codes for APPROVED.

    uv run python catalog/ingredients/generate_sample.py [--root PATH] [--scenario rename-column]
"""

import argparse
import csv
from pathlib import Path

HEADER = [
    "SUPPLIER_ID",
    "SUPPLIER_NAME",
    "INGREDIENT",
    "CONTINENT",
    "CITY",
    "DISTRICT",
    "SIZE",
    "LONGITUDE",
    "LATITUDE",
    "APPROVED",
]

# supplier_id: (name, continent, city, district, size, longitude, latitude)
SUPPLIERS = {
    101: ("Prairie Mills Co", "North America", "Wichita", "Kansas", "L", "-97.34", "37.69"),
    102: ("Nile Delta Sugar", "Africa", "Cairo", "Giza", "XL", "31.21", "30.04"),
    103: ("Dairy Hills Creamery", "Europe", "Cork", "Munster", "M", "-8.47", "51.90"),
    104: ("Highland Farm Eggs", "Europe", "Inverness", "Highland", "S", "-4.22", "57.48"),
    105: ("Spice Route Trading", "Asia", "Kochi", "Kerala", "L", "76.27", "9.93"),
    106: ("Recife Molasses Works", "South America", "Recife", "Pernambuco", "M", "-34.88", "-8.05"),
    107: ("Oat Fields Cooperative", "Europe", "Tampere", "Pirkanmaa", "M", "23.76", "61.50"),
    108: ("Sun Valley Orchards", "North America", "Fresno", "California", "L", "-119.79", "36.74"),
    109: ("Uji Tea Gardens", "Asia", "Uji", "Kyoto", "S", "135.80", "34.88"),
    110: ("Southern Pecan Growers", "North America", "Albany", "Georgia", "M", "-84.16", "31.58"),
    111: ("Murray Orchard Co", "Oceania", "Mildura", "Victoria", "L", "142.16", "-34.19"),
    112: ("Poseidon Spice Imports", "Atlantis", "Poseidonis", "", "S", "-24.50", "31.00"),
}

# (supplier_id, INGREDIENT as the supplier writes it, APPROVED).
ROWS = [
    (101, "flour", "Y"), (107, "flour", "Y"), (102, "flour", "N"),
    (103, "Butter", "Y"), (104, "butter", "Y"),
    (102, "sugar", "Y"), (106, "sugar", "Y"),
    (104, "eggs", "Y"), (103, "EGGS", "N"),
    (105, "ginger", "Y"), (106, "ginger", "Y"),
    (106, "molasses", "Y"), (102, "molasses", "N"),
    (107, "oats", "Y"), (101, "oats", "N"),
    (111, "raisins", "Y"), (108, "raisins", "Y"),
    (111, "almonds", "Y"), (110, "almonds", "Y"),
    (109, "matcha", "N"),
    (110, "pecans", "Y"), (111, "pecans", "Y"),
    (108, "apples", "Y"), (110, "apples", "Y"),
    (105, "cinnamon", "Y"), (106, "cinnamon", "Y"), (101, " cinnamon", "N"),
]  # fmt: skip
PLANTED = [
    (103, "", "Y", {}),  # null INGREDIENT
    (107, "sugar", "Y", {"LATITUDE": "123.4"}),  # latitude out of range
    (112, "cinnamon", "Y", {}),  # CONTINENT Atlantis (set by the supplier row itself)
]


def feed_rows() -> list[list[str]]:
    rows = []
    for supplier_id, ingredient, approved in ROWS:
        rows.append(_row(supplier_id, ingredient, approved, {}))
    for supplier_id, ingredient, approved, override in PLANTED:
        rows.append(_row(supplier_id, ingredient, approved, override))
    # Spread the planted rows through the file instead of leaving them at the end.
    good, bad = rows[: len(ROWS)], rows[len(ROWS) :]
    for position, row in zip((7, 16, 24), bad):
        good.insert(position, row)
    return good


def _row(supplier_id: int, ingredient: str, approved: str, override: dict[str, str]) -> list[str]:
    name, continent, city, district, size, longitude, latitude = SUPPLIERS[supplier_id]
    values = dict(
        zip(
            HEADER, [str(supplier_id), name, ingredient, continent, city, district, size, longitude, latitude, approved]
        )
    )
    values.update(override)
    return [values[column] for column in HEADER]


def write_feed(root: Path, scenario: str | None = None) -> Path:
    header = ["INGREDIENT_NAME" if c == "INGREDIENT" and scenario == "rename-column" else c for c in HEADER]
    path = root / "external" / "supplier" / "ingredients_feed.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(feed_rows())
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[2], help="mesh root (default: this repository)"
    )
    parser.add_argument(
        "--scenario",
        choices=["rename-column"],
        help="rename-column: the supplier renames INGREDIENT to INGREDIENT_NAME",
    )
    args = parser.parse_args(argv)
    print(f"wrote {write_feed(args.root, args.scenario)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
