import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SILVER_FOLDER = PROJECT_ROOT / "data" / "processed" / "silver"
GOLD_FOLDER = PROJECT_ROOT / "data" / "processed" / "gold"

groups = defaultdict(
    lambda: {
        "event_count": 0,
        "property_damage_total": Decimal("0"),
        "property_damage_reported": 0,
        "property_damage_missing": 0,
        "crop_damage_total": Decimal("0"),
        "crop_damage_reported": 0,
        "crop_damage_missing": 0,
    }
)

silver_files = sorted(SILVER_FOLDER.glob("storm_events_*.csv"))
if not silver_files:
    raise SystemExit(f"No Silver files found in {SILVER_FOLDER}")

for file in silver_files:
    with file.open("r", encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            key = (
                row["county_fips"],
                int(row["begin_date"][:4]),
                row["event_type"],
            )
            group = groups[key]
            group["event_count"] += 1

            property_damage = row["damage_property_usd"].strip()
            if property_damage:
                group["property_damage_total"] += Decimal(property_damage)
                group["property_damage_reported"] += 1
            else:
                group["property_damage_missing"] += 1

            crop_damage = row["damage_crops_usd"].strip()
            if crop_damage:
                group["crop_damage_total"] += Decimal(crop_damage)
                group["crop_damage_reported"] += 1
            else:
                group["crop_damage_missing"] += 1


GOLD_FOLDER.mkdir(parents=True, exist_ok=True)
output_file = GOLD_FOLDER / "county_peril_year.csv"

columns = [
    "county_fips",
    "year",
    "peril",
    "event_count",
    "property_damage_usd",
    "property_damage_reported_count",
    "property_damage_missing_count",
    "crop_damage_usd",
    "crop_damage_reported_count",
    "crop_damage_missing_count",
]

with output_file.open("w", encoding="utf-8", newline="") as target:
    writer = csv.DictWriter(target, fieldnames=columns)
    writer.writeheader()

    for (county_fips, year, peril), group in sorted(groups.items()):
        writer.writerow(
            {
                "county_fips": county_fips,
                "year": year,
                "peril": peril,
                "event_count": group["event_count"],
                "property_damage_usd": format(
                    group["property_damage_total"], "f"
                ),
                "property_damage_reported_count": group[
                    "property_damage_reported"
                ],
                "property_damage_missing_count": group[
                    "property_damage_missing"
                ],
                "crop_damage_usd": format(group["crop_damage_total"], "f"),
                "crop_damage_reported_count": group["crop_damage_reported"],
                "crop_damage_missing_count": group["crop_damage_missing"],
            }
        )

print(f"Read {len(silver_files)} Silver files")
print(f"Wrote {len(groups)} county/year/peril groups to {output_file}")