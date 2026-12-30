import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPUT_FILE = PROJECT_ROOT / "data" / "processed" / "gold" / "county_peril_year.csv"
OUTPUT_FILE = (
    PROJECT_ROOT / "data" / "processed" / "gold" / "county_peril_hazard.csv"
)

totals = defaultdict(
    lambda: {
        "event_count": 0,
        "property_damage": Decimal("0"),
        "property_missing": 0,
        "crop_damage": Decimal("0"),
        "crop_missing": 0,
    }
)

with INPUT_FILE.open("r", encoding="utf-8", newline="") as source:
    reader = csv.DictReader(source)

    for row in reader:
        key = (row["county_fips"], row["peril"])
        total = totals[key]

        total["event_count"] += int(row["event_count"])
        total["property_damage"] += Decimal(row["property_damage_usd"])
        total["property_missing"] += int(row["property_damage_missing_count"])
        total["crop_damage"] += Decimal(row["crop_damage_usd"])
        total["crop_missing"] += int(row["crop_damage_missing_count"])


by_peril = defaultdict(list)

for (county_fips, peril), values in totals.items():
    by_peril[peril].append((county_fips, values["event_count"]))


scores = {}

for peril, counties in by_peril.items():
    ranked = sorted(counties, key=lambda item: item[1])
    county_count = len(ranked)
    position = 0

    while position < county_count:
        end = position + 1
        event_count = ranked[position][1]

        while end < county_count and ranked[end][1] == event_count:
            end += 1

        # Tied counties share the average of their rank positions.
        average_rank = ((position + 1) + end) / 2

        if county_count == 1:
            score = 100.0
        else:
            score = 100 * (average_rank - 1) / (county_count - 1)

        for county_fips, _ in ranked[position:end]:
            scores[(county_fips, peril)] = (round(score, 2), county_count)

        position = end


columns = [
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

with OUTPUT_FILE.open("w", encoding="utf-8", newline="") as target:
    writer = csv.DictWriter(target, fieldnames=columns)
    writer.writeheader()

    for (county_fips, peril), values in sorted(totals.items()):
        hazard_score, comparison_counties = scores[(county_fips, peril)]

        writer.writerow(
            {
                "county_fips": county_fips,
                "peril": peril,
                "period_start_year": 2016,
                "period_end_year": 2025,
                "event_count": values["event_count"],
                "hazard_score": hazard_score,
                "comparison_counties": comparison_counties,
                "property_damage_usd": format(values["property_damage"], "f"),
                "property_damage_missing_count": values["property_missing"],
                "crop_damage_usd": format(values["crop_damage"], "f"),
                "crop_damage_missing_count": values["crop_missing"],
            }
        )

print(f"Read annual Gold groups from {INPUT_FILE}")
print(f"Wrote {len(totals)} county/peril scores to {OUTPUT_FILE}")
