import csv
import gzip
from collections import Counter
from pathlib import Path

folder = Path(__file__).resolve().parents[1] / "data" / "raw" / "noaa"
files = sorted(folder.glob("StormEvents_details*.csv.gz"))

for file in files:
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
                if not row.get("STATE_FIPS", "").strip() or not row.get("CZ_FIPS", "").strip():
                    county_missing_fips += 1

            begin_year_month = row.get("BEGIN_YEARMONTH", "").strip()
            if begin_year_month and begin_year_month[:4] != str(file_year):
                year_mismatches += 1

            event_types[row.get("EVENT_TYPE", "").strip() or "(blank)"] += 1

            damage = row.get("DAMAGE_PROPERTY", "").strip()
            if not damage:
                blank_damage += 1
            elif damage[-1].upper() in "KMB":
                damage_suffixes[damage[-1].upper()] += 1
            else:
                damage_suffixes["no K/M/B suffix"] += 1
                other_damage_values[damage] += 1

    print(f"\n{file.name}")
    print("  rows:", rows)
    print("  CZ_TYPE counts:", dict(cz_types))
    print("  county rows missing state/county FIPS:", county_missing_fips)
    print("  begin-year mismatches:", year_mismatches)
    print("  blank property damage:", blank_damage)
    print("  damage suffix counts:", dict(damage_suffixes))
    print("  common event types:", event_types.most_common(5))
    print("  values without suffix:", other_damage_values.most_common(20))