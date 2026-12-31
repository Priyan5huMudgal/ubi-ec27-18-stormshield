import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SILVER = ROOT / "data" / "processed" / "silver"
GOLD = ROOT / "data" / "processed" / "gold"
OUTPUT = ROOT / "data" / "processed" / "db_import"


ANNUAL_COLUMNS = [
    "county_fips",
    "year",
    "peril",
    "event_count",
    "property_damage_usd",
    "property_damage_missing_count",
    "crop_damage_usd",
    "crop_damage_missing_count",
]

HAZARD_COLUMNS = [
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

PROPERTY_COLUMNS = [
    "property_id",
    "county_fips",
    "sum_insured_usd",
    "construction_type",
]


def read_csv(path):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file)


def collect_counties(silver_folder):
    counties = {}

    for path in sorted(Path(silver_folder).glob("storm_events_*.csv")):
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

    return counties


def write_counties(counties, output_file):
    with Path(output_file).open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            ["county_fips", "state_fips", "state_name", "county_name"]
        )

        for fips, (state_fips, state_name, county_name) in sorted(
            counties.items()
        ):
            writer.writerow([fips, state_fips, state_name, county_name])


def write_projected_csv(input_file, output_file, columns):
    row_count = 0

    with Path(output_file).open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()

        for row in read_csv(input_file):
            writer.writerow({column: row[column] for column in columns})
            row_count += 1

    return row_count


def prepare_db_import(
    silver_folder=SILVER,
    gold_folder=GOLD,
    output_folder=OUTPUT,
):
    silver_folder = Path(silver_folder)
    gold_folder = Path(gold_folder)
    output_folder = Path(output_folder)
    output_folder.mkdir(parents=True, exist_ok=True)

    counties = collect_counties(silver_folder)
    write_counties(counties, output_folder / "counties.csv")

    annual_count = write_projected_csv(
        gold_folder / "county_peril_year.csv",
        output_folder / "storm_events_agg.csv",
        ANNUAL_COLUMNS,
    )

    hazard_count = write_projected_csv(
        gold_folder / "county_peril_hazard.csv",
        output_folder / "hazard_scores.csv",
        HAZARD_COLUMNS,
    )

    property_count = write_projected_csv(
        silver_folder / "synthetic_portfolio.csv",
        output_folder / "properties.csv",
        PROPERTY_COLUMNS,
    )

    return {
        "county_count": len(counties),
        "storm_events_agg_count": annual_count,
        "hazard_score_count": hazard_count,
        "property_count": property_count,
        "output_folder": output_folder,
    }


def main():
    result = prepare_db_import()
    print(f"Prepared {result['county_count']} counties")
    print(f"Import files are in: {result['output_folder']}")


if __name__ == "__main__":
    main()