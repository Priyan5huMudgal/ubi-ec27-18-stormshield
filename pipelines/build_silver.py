import argparse
import csv
import gzip
from datetime import date
from pathlib import Path

if __package__:
    from .clean_noaa import parse_damage
else:
    from clean_noaa import parse_damage

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_FOLDER = PROJECT_ROOT / "data" / "raw" / "noaa"
SILVER_FOLDER = PROJECT_ROOT / "data" / "processed" / "silver"

OUTPUT_COLUMNS = [
    "event_id",
    "begin_date",
    "state",
    "state_fips",
    "county_fips",
    "county_name",
    "event_type",
    "damage_property_usd",
    "damage_crops_usd",
    "injuries_direct",
    "deaths_direct",
]


def parse_optional_integer(value: str) -> int | None:
    value = value.strip()
    return int(value) if value else None


def clean_year(year: int) -> tuple[int, int]:
    pattern = f"StormEvents_details*_d{year}_*.csv.gz"
    matching_files = list(RAW_FOLDER.glob(pattern))

    if len(matching_files) != 1:
        raise ValueError(
            f"Expected one NOAA detail file for {year}; found {len(matching_files)}"
        )

    source_file = matching_files[0]
    output_file = SILVER_FOLDER / f"storm_events_{year}.csv"
    SILVER_FOLDER.mkdir(parents=True, exist_ok=True)

    county_rows = 0
    skipped_non_county_rows = 0

    with gzip.open(source_file, "rt", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)

        with output_file.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=OUTPUT_COLUMNS)
            writer.writeheader()

            for row in reader:
                # C means county/parish. Z and M are not county-level records.
                if row["CZ_TYPE"].strip() != "C":
                    skipped_non_county_rows += 1
                    continue

                state_fips = row["STATE_FIPS"].strip().zfill(2)
                county_code = row["CZ_FIPS"].strip().zfill(3)

                if not state_fips.isdigit() or not county_code.isdigit():
                    raise ValueError(
                        f"Missing or invalid county FIPS in event {row['EVENT_ID']}"
                    )

                year_month = row["BEGIN_YEARMONTH"].strip()
                begin_year = int(year_month[:4])
                begin_month = int(year_month[4:6])
                begin_day = int(row["BEGIN_DAY"].strip())

                if begin_year != year:
                    raise ValueError(
                        f"Event {row['EVENT_ID']} begin year {begin_year} "
                        f"does not match file year {year}"
                    )

                begin_date = date(begin_year, begin_month, begin_day)

                writer.writerow(
                    {
                        "event_id": row["EVENT_ID"].strip(),
                        "begin_date": begin_date.isoformat(),
                        "state": row["STATE"].strip(),
                        "state_fips": state_fips,
                        "county_fips": state_fips + county_code,
                        "county_name": row["CZ_NAME"].strip(),
                        "event_type": row["EVENT_TYPE"].strip(),
                        "damage_property_usd": parse_damage(row["DAMAGE_PROPERTY"]),
                        "damage_crops_usd": parse_damage(row["DAMAGE_CROPS"]),
                        "injuries_direct": parse_optional_integer(
                            row["INJURIES_DIRECT"]
                        ),
                        "deaths_direct": parse_optional_integer(
                            row["DEATHS_DIRECT"]
                        ),
                    }
                )
                county_rows += 1

    return county_rows, skipped_non_county_rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--year",
        type=int,
        action="append",
        help="Year to clean; repeat this option for multiple years.",
    )
    args = parser.parse_args()

    years = args.year or list(range(2016, 2026))

    for year in years:
        county_rows, skipped_rows = clean_year(year)
        print(
            f"{year}: wrote {county_rows} county rows; "
            f"skipped {skipped_rows} non-county rows"
        )


if __name__ == "__main__":
    main()