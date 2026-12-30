import csv
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTFOLIO_FILE = (
    ROOT / "data" / "processed" / "silver" / "synthetic_portfolio.csv"
)
OUTPUT_FILE = (
    ROOT / "data" / "processed" / "silver" / "synthetic_renewals.csv"
)

RENEWAL_COUNT = 50
DAYS_AHEAD = 90
SEED = 42


def main():
    with PORTFOLIO_FILE.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        properties = list(csv.DictReader(file))

    if not properties:
        raise ValueError(f"No properties found in {PORTFOLIO_FILE}")

    rng = random.Random(SEED)
    selected = rng.sample(properties, min(RENEWAL_COUNT, len(properties)))
    today = date.today()

    renewals = []
    for number, property_row in enumerate(selected, start=1):
        renewal_date = today + timedelta(days=rng.randint(1, DAYS_AHEAD))
        renewals.append(
            {
                "renewal_id": f"DEMO-REN-{number:04d}",
                "property_id": property_row["property_id"],
                "county_fips": property_row["county_fips"],
                "renewal_date": renewal_date.isoformat(),
                "sum_insured_usd": property_row["sum_insured_usd"],
                "workflow_status": "pending_review",
                "data_source": "synthetic_demo",
            }
        )

    renewals.sort(key=lambda row: row["renewal_date"])

    with OUTPUT_FILE.open("w", encoding="utf-8", newline="") as file:
        columns = [
            "renewal_id",
            "property_id",
            "county_fips",
            "renewal_date",
            "sum_insured_usd",
            "workflow_status",
            "data_source",
        ]
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(renewals)

    print(f"Created {len(renewals)} synthetic demo renewal records")
    print(f"Renewal window: next {DAYS_AHEAD} days")
    print(f"Output: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()