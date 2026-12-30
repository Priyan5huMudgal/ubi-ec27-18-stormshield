import argparse
import csv
import random
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
HAZARD_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "gold"
    / "county_peril_hazard.csv"
)
OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "silver"
    / "synthetic_portfolio.csv"
)

PROPERTY_COUNT = 20_000
MIN_SUM_INSURED = 100_000
MAX_SUM_INSURED = 1_000_000
CONSTRUCTION_TYPES = ["Frame", "Masonry", "Steel", "Concrete"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not HAZARD_FILE.exists():
        raise SystemExit(f"Hazard file not found: {HAZARD_FILE}")

    with HAZARD_FILE.open("r", encoding="utf-8", newline="") as source:
        counties = sorted(
            {row["county_fips"] for row in csv.DictReader(source)}
        )

    if not counties:
        raise SystemExit("No counties found in the hazard file")

    rng = random.Random(args.seed)
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_FILE.open("w", encoding="utf-8", newline="") as target:
        columns = [
            "property_id",
            "county_fips",
            "sum_insured_usd",
            "construction_type",
        ]
        writer = csv.DictWriter(target, fieldnames=columns)
        writer.writeheader()

        for number in range(1, PROPERTY_COUNT + 1):
            writer.writerow(
                {
                    "property_id": f"PROP-{number:06d}",
                    "county_fips": rng.choice(counties),
                    "sum_insured_usd": rng.randint(
                        MIN_SUM_INSURED, MAX_SUM_INSURED
                    ),
                    "construction_type": rng.choice(CONSTRUCTION_TYPES),
                }
            )

    print(f"Created {PROPERTY_COUNT} synthetic properties")
    print(f"Seed: {args.seed}")
    print(f"Counties available: {len(counties)}")
    print(f"Output: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()