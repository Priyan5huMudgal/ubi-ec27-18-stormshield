import csv
import tempfile
import unittest
from pathlib import Path

from pipelines.build_gold import aggregate_silver_rows, build_gold
from pipelines.score_hazards import calculate_hazard_scores, score_hazards


class BuildGoldTests(unittest.TestCase):
    def test_aggregates_damage_and_counts_missing_values(self):
        rows = [
            {
                "county_fips": "01001",
                "begin_date": "2016-01-03",
                "event_type": "Hail",
                "damage_property_usd": "100.50",
                "damage_crops_usd": "",
            },
            {
                "county_fips": "01001",
                "begin_date": "2016-02-10",
                "event_type": "Hail",
                "damage_property_usd": "",
                "damage_crops_usd": "25.00",
            },
        ]

        result = aggregate_silver_rows(rows)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["event_count"], 2)
        self.assertEqual(result[0]["property_damage_usd"], "100.50")
        self.assertEqual(result[0]["property_damage_reported_count"], 1)
        self.assertEqual(result[0]["property_damage_missing_count"], 1)
        self.assertEqual(result[0]["crop_damage_usd"], "25.00")
        self.assertEqual(result[0]["crop_damage_reported_count"], 1)
        self.assertEqual(result[0]["crop_damage_missing_count"], 1)

    def test_separates_county_year_and_peril_groups(self):
        rows = [
            {
                "county_fips": "01001",
                "begin_date": "2016-01-03",
                "event_type": "Hail",
                "damage_property_usd": "0",
                "damage_crops_usd": "0",
            },
            {
                "county_fips": "01001",
                "begin_date": "2017-01-03",
                "event_type": "Hail",
                "damage_property_usd": "0",
                "damage_crops_usd": "0",
            },
            {
                "county_fips": "01001",
                "begin_date": "2016-01-03",
                "event_type": "Flood",
                "damage_property_usd": "0",
                "damage_crops_usd": "0",
            },
        ]

        result = aggregate_silver_rows(rows)

        self.assertEqual(len(result), 3)
        self.assertEqual(
            [(row["year"], row["peril"]) for row in result],
            [(2016, "Flood"), (2016, "Hail"), (2017, "Hail")],
        )

    def test_build_gold_reads_silver_and_writes_csv(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            silver_folder = root / "silver"
            gold_folder = root / "gold"
            silver_folder.mkdir()

            input_file = silver_folder / "storm_events_2016.csv"
            with input_file.open("w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(
                    target,
                    fieldnames=[
                        "county_fips",
                        "begin_date",
                        "event_type",
                        "damage_property_usd",
                        "damage_crops_usd",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "county_fips": "01001",
                        "begin_date": "2016-01-03",
                        "event_type": "Hail",
                        "damage_property_usd": "40.00",
                        "damage_crops_usd": "",
                    }
                )

            output_file, file_count, group_count = build_gold(
                silver_folder,
                gold_folder,
            )

            self.assertEqual(file_count, 1)
            self.assertEqual(group_count, 1)
            self.assertTrue(output_file.exists())

            with output_file.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as source:
                output_rows = list(csv.DictReader(source))

            self.assertEqual(output_rows[0]["county_fips"], "01001")
            self.assertEqual(output_rows[0]["peril"], "Hail")
            self.assertEqual(output_rows[0]["property_damage_usd"], "40.00")

    def test_build_gold_requires_at_least_one_silver_file(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            silver_folder = root / "silver"
            silver_folder.mkdir()

            with self.assertRaises(SystemExit):
                build_gold(silver_folder, root / "gold")


class HazardScoreTests(unittest.TestCase):
    def test_scores_tied_counties_equally_and_highest_count_first(self):
        rows = [
            {
                "county_fips": "01001",
                "peril": "Hail",
                "event_count": "1",
                "property_damage_usd": "10.00",
                "property_damage_missing_count": "0",
                "crop_damage_usd": "0",
                "crop_damage_missing_count": "1",
            },
            {
                "county_fips": "01003",
                "peril": "Hail",
                "event_count": "1",
                "property_damage_usd": "0",
                "property_damage_missing_count": "1",
                "crop_damage_usd": "5.00",
                "crop_damage_missing_count": "0",
            },
            {
                "county_fips": "01005",
                "peril": "Hail",
                "event_count": "3",
                "property_damage_usd": "20.00",
                "property_damage_missing_count": "0",
                "crop_damage_usd": "0",
                "crop_damage_missing_count": "0",
            },
        ]

        result = calculate_hazard_scores(rows)
        by_county = {row["county_fips"]: row for row in result}

        self.assertEqual(by_county["01001"]["hazard_score"], 25.0)
        self.assertEqual(by_county["01003"]["hazard_score"], 25.0)
        self.assertEqual(by_county["01005"]["hazard_score"], 100.0)
        self.assertEqual(by_county["01001"]["comparison_counties"], 3)

    def test_single_county_peril_gets_score_100(self):
        rows = [
            {
                "county_fips": "01001",
                "peril": "Flood",
                "event_count": "4",
                "property_damage_usd": "12.50",
                "property_damage_missing_count": "2",
                "crop_damage_usd": "3.00",
                "crop_damage_missing_count": "1",
            }
        ]

        result = calculate_hazard_scores(rows)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["hazard_score"], 100.0)
        self.assertEqual(result[0]["comparison_counties"], 1)
        self.assertEqual(result[0]["property_damage_usd"], "12.50")
        self.assertEqual(result[0]["crop_damage_usd"], "3.00")

    def test_score_hazards_reads_gold_and_writes_csv(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_file = root / "county_peril_year.csv"
            output_file = root / "output" / "county_peril_hazard.csv"

            with input_file.open("w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(
                    target,
                    fieldnames=[
                        "county_fips",
                        "year",
                        "peril",
                        "event_count",
                        "property_damage_usd",
                        "property_damage_missing_count",
                        "crop_damage_usd",
                        "crop_damage_missing_count",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "county_fips": "01001",
                        "year": "2016",
                        "peril": "Flood",
                        "event_count": "2",
                        "property_damage_usd": "12.50",
                        "property_damage_missing_count": "1",
                        "crop_damage_usd": "0",
                        "crop_damage_missing_count": "0",
                    }
                )

            written_file, score_count = score_hazards(
                input_file,
                output_file,
            )

            self.assertEqual(written_file, output_file)
            self.assertEqual(score_count, 1)
            self.assertTrue(output_file.exists())

            with output_file.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as source:
                output_rows = list(csv.DictReader(source))

            self.assertEqual(output_rows[0]["county_fips"], "01001")
            self.assertEqual(output_rows[0]["hazard_score"], "100.0")
            self.assertEqual(output_rows[0]["period_start_year"], "2016")
            self.assertEqual(output_rows[0]["period_end_year"], "2025")


if __name__ == "__main__":
    unittest.main()