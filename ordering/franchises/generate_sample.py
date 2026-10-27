"""Ordering's tills: write till.franchises, the 48 franchise tills of the Bakehouse (BH-01).

The `till` schema of warehouse/ordering.duckdb is the system of record behind Ordering's products; it is
internal to Ordering and uncontracted. Rewriting it gives identical rows.

    uv run python ordering/franchises/generate_sample.py [--root PATH]
"""

import argparse
import random
from pathlib import Path

import duckdb

SEED = 20261025
SIZES = ["S", "M", "L", "XL"]

# (city, district, country, longitude, latitude): a fixed list, one franchise per city.
CITIES = [
    ("San Francisco", "California", "USA", -122.42, 37.77),
    ("Austin", "Texas", "USA", -97.74, 30.27),
    ("New York", "New York", "USA", -74.01, 40.71),
    ("Chicago", "Illinois", "USA", -87.63, 41.88),
    ("Seattle", "Washington", "USA", -122.33, 47.61),
    ("Boston", "Massachusetts", "USA", -71.06, 42.36),
    ("Denver", "Colorado", "USA", -104.99, 39.74),
    ("Miami", "Florida", "USA", -80.19, 25.76),
    ("Portland", "Oregon", "USA", -122.68, 45.52),
    ("Nashville", "Tennessee", "USA", -86.78, 36.16),
    ("Toronto", "Ontario", "Canada", -79.38, 43.65),
    ("Vancouver", "British Columbia", "Canada", -123.12, 49.28),
    ("Montreal", "Quebec", "Canada", -73.57, 45.50),
    ("Mexico City", "CDMX", "Mexico", -99.13, 19.43),
    ("Sao Paulo", "Sao Paulo", "Brazil", -46.63, -23.55),
    ("Buenos Aires", "CABA", "Argentina", -58.38, -34.60),
    ("Santiago", "Metropolitana", "Chile", -70.65, -33.45),
    ("Lima", "Lima", "Peru", -77.04, -12.05),
    ("London", "Greater London", "United Kingdom", -0.13, 51.51),
    ("Manchester", "Greater Manchester", "United Kingdom", -2.24, 53.48),
    ("Dublin", "Leinster", "Ireland", -6.26, 53.35),
    ("Paris", "Ile-de-France", "France", 2.35, 48.86),
    ("Lyon", "Auvergne-Rhone-Alpes", "France", 4.84, 45.76),
    ("Berlin", "Berlin", "Germany", 13.40, 52.52),
    ("Munich", "Bavaria", "Germany", 11.58, 48.14),
    ("Amsterdam", "North Holland", "Netherlands", 4.90, 52.37),
    ("Madrid", "Community of Madrid", "Spain", -3.70, 40.42),
    ("Barcelona", "Catalonia", "Spain", 2.17, 41.39),
    ("Lisbon", "Lisbon", "Portugal", -9.14, 38.72),
    ("Rome", "Lazio", "Italy", 12.50, 41.90),
    ("Vienna", "Vienna", "Austria", 16.37, 48.21),
    ("Stockholm", "Stockholm", "Sweden", 18.07, 59.33),
    ("Cairo", "Cairo", "Egypt", 31.24, 30.04),
    ("Lagos", "Lagos", "Nigeria", 3.38, 6.52),
    ("Nairobi", "Nairobi", "Kenya", 36.82, -1.29),
    ("Cape Town", "Western Cape", "South Africa", 18.42, -33.92),
    ("Istanbul", "Marmara", "Turkey", 28.98, 41.01),
    ("Dubai", "Dubai", "United Arab Emirates", 55.27, 25.20),
    ("Mumbai", "Maharashtra", "India", 72.88, 19.08),
    ("Bangkok", "Bangkok", "Thailand", 100.50, 13.76),
    ("Singapore", "Central", "Singapore", 103.82, 1.35),
    ("Seoul", "Seoul", "South Korea", 126.98, 37.57),
    ("Tokyo", "Kanto", "Japan", 139.69, 35.69),
    ("Osaka", "Kansai", "Japan", 135.50, 34.69),
    ("Shanghai", "Shanghai", "China", 121.47, 31.23),
    ("Sydney", "New South Wales", "Australia", 151.21, -33.87),
    ("Melbourne", "Victoria", "Australia", 144.96, -37.81),
    ("Auckland", "Auckland", "New Zealand", 174.76, -36.85),
]  # fmt: skip


def franchise_rows() -> list[tuple]:
    rng = random.Random(SEED)
    return [
        (
            number,
            f"Bakehouse {city}",
            city,
            district,
            country,
            rng.choices(SIZES, weights=[3, 4, 3, 1])[0],
            longitude,
            latitude,
        )
        for number, (city, district, country, longitude, latitude) in enumerate(CITIES, start=1)
    ]


def write_franchises(root: Path) -> Path:
    db = root / "warehouse" / "ordering.duckdb"
    db.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS till")
        con.execute(
            "CREATE OR REPLACE TABLE till.franchises (franchise_id INTEGER, name VARCHAR, city VARCHAR, district VARCHAR, "
            "country VARCHAR, size VARCHAR, longitude DOUBLE, latitude DOUBLE)"
        )
        con.executemany("INSERT INTO till.franchises VALUES (?, ?, ?, ?, ?, ?, ?, ?)", franchise_rows())
    finally:
        con.close()
    return db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[2], help="mesh root (default: this repository)"
    )
    args = parser.parse_args(argv)
    print(f"wrote till.franchises into {write_franchises(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
