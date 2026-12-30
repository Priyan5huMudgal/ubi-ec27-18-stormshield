import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SILVER = ROOT / "data" / "processed" / "silver"
GOLD = ROOT / "data" / "processed" / "gold"
OUTPUT = ROOT / "data" / "processed" / "db_import"
OUTPUT.mkdir(parents=True, exist_ok=True)


def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file)


# Build one unique county row per FIPS code from the Silver files.
counties = {}

for path in sorted(SILVER.glob("storm_events_*.csv")):
    for row in read_csv(path):
        county = (
            row["state_fips"],
            row["state"],
            row["county_name"],
        )
        fips = row["county_fips"]

        if fips in counties and counties[fips] != county:
            raise ValueError(f"Conflicting county details for FIPS {fips}")

        counties[fips] = county


with (OUTPUT / "counties.csv").open("w", encoding="utf-8", newline="") as file:
    writer = csv.writer(file)
    writer.writerow(["county_fips", "state_fips", "state_name", "county_name"])

    for fips, (state_fips, state_name, county_name) in sorted(counties.items()):
        writer.writerow([fips, state_fips, state_name, county_name])


# Keep only columns that exist in the PostgreSQL annual aggregate table.
annual_columns = [
    "county_fips",
    "year",
    "peril",
    "event_count",
    "property_damage_usd",
    "property_damage_missing_count",
    "crop_damage_usd",
    "crop_damage_missing_count",
]

with (OUTPUT / "storm_events_agg.csv").open("w", encoding="utf-8", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=annual_columns)
    writer.writeheader()

    for row in read_csv(GOLD / "county_peril_year.csv"):
        writer.writerow({column: row[column] for column in annual_columns})


hazard_columns = [
    "county_fips",
    "peril",
    "period_start_year",
    "period_end_year",
    "event_count",
    "hazard_score",
    "comparison_counties",
    "property_damage_usd",
    "property_damage_missing_count",
    "crop_damage_usd",
    "crop_damage_missing_count",
]

with (OUTPUT / "hazard_scores.csv").open("w", encoding="utf-8", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=hazard_columns)
    writer.writeheader()

    for row in read_csv(GOLD / "county_peril_hazard.csv"):
        writer.writerow({column: row[column] for column in hazard_columns})


property_columns = [
    "property_id",
    "county_fips",
    "sum_insured_usd",
    "construction_type",
]

with (OUTPUT / "properties.csv").open("w", encoding="utf-8", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=property_columns)
    writer.writeheader()

    for row in read_csv(SILVER / "synthetic_portfolio.csv"):
        writer.writerow({column: row[column] for column in property_columns})


print(f"Prepared {len(counties)} counties")
print(f"Import files are in: {OUTPUT}")