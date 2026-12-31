import csv
import gzip
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NOAA_FOLDER = ROOT / "data" / "raw" / "noaa"


def profile_file(file):
    file = Path(file)
    file_year = int(file.name.rsplit("_d", 1)[1][:4])

    rows = 0
    cz_types = Counter()
    event_types = Counter()
    damage_suffixes = Counter()
    other_damage_values = Counter()
    blank_damage = 0
    county_missing_fips = 0
    year_mismatches = 0

    with gzip.open(file, "rt", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)

        for row in reader:
            rows += 1

            cz_type = row.get("CZ_TYPE", "").strip() or "(blank)"
            cz_types[cz_type] += 1

            if cz_type == "C":
                if (
                    not row.get("STATE_FIPS", "").strip()
                    or not row.get("CZ_FIPS", "").strip()
                ):
                    county_missing_fips += 1

            begin_year_month = row.get("BEGIN_YEARMONTH", "").strip()
            if begin_year_month and begin_year_month[:4] != str(file_year):
                year_mismatches += 1

            event_type = row.get("EVENT_TYPE", "").strip() or "(blank)"
            event_types[event_type] += 1

            damage = row.get("DAMAGE_PROPERTY", "").strip()
            if not damage:
                blank_damage += 1
            elif damage[-1].upper() in "KMB":
                damage_suffixes[damage[-1].upper()] += 1
            else:
                damage_suffixes["no K/M/B suffix"] += 1
                other_damage_values[damage] += 1

    return {
        "filename": file.name,
        "rows": rows,
        "cz_types": dict(cz_types),
        "county_missing_fips": county_missing_fips,
        "year_mismatches": year_mismatches,
        "blank_damage": blank_damage,
        "damage_suffixes": dict(damage_suffixes),
        "common_event_types": event_types.most_common(5),
        "other_damage_values": other_damage_values.most_common(20),
    }


def profile_noaa(folder=NOAA_FOLDER):
    folder = Path(folder)
    files = sorted(folder.glob("StormEvents_details*.csv.gz"))
    return [profile_file(file) for file in files]


def main():
    for report in profile_noaa():
        print(f"\n{report['filename']}")
        print("  rows:", report["rows"])
        print("  CZ_TYPE counts:", report["cz_types"])
        print(
            "  county rows missing state/county FIPS:",
            report["county_missing_fips"],
        )
        print("  begin-year mismatches:", report["year_mismatches"])
        print("  blank property damage:", report["blank_damage"])
        print("  damage suffix counts:", report["damage_suffixes"])
        print("  common event types:", report["common_event_types"])
        print("  values without suffix:", report["other_damage_values"])


if __name__ == "__main__":
    main()