import csv
import tempfile
import unittest
from pathlib import Path

from pipelines.prepare_db_import import (
    collect_counties,
    prepare_db_import,
    read_csv,
)


def write_csv(path, columns, rows, encoding="utf-8"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding=encoding, newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    return path


class PrepareDbImportTests(unittest.TestCase):
    def test_read_csv_handles_utf8_bom(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "bom.csv"
            write_csv(
                path,
                ["county_fips", "county_name"],
                [{"county_fips": "01001", "county_name": "AUTAUGA"}],
                encoding="utf-8-sig",
            )

            rows = list(read_csv(path))

        self.assertEqual(
            rows,
            [{"county_fips": "01001", "county_name": "AUTAUGA"}],
        )

    def test_collect_counties_deduplicates_matching_county_rows(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            silver_folder = Path(temporary_directory)
            columns = [
                "county_fips",
                "state_fips",
                "state",
                "county_name",
            ]
            rows = [
                {
                    "county_fips": "01001",
                    "state_fips": "01",
                    "state": "ALABAMA",
                    "county_name": "AUTAUGA",
                },
                {
                    "county_fips": "01001",
                    "state_fips": "01",
                    "state": "ALABAMA",
                    "county_name": "AUTAUGA",
                },
                {
                    "county_fips": "01003",
                    "state_fips": "01",
                    "state": "ALABAMA",
                    "county_name": "BALDWIN",
                },
            ]
            write_csv(
                silver_folder / "storm_events_2016.csv",
                columns,
                rows,
            )

            counties = collect_counties(silver_folder)

        self.assertEqual(len(counties), 2)
        self.assertEqual(
            counties["01001"],
            ("01", "ALABAMA", "AUTAUGA"),
        )
        self.assertEqual(
            counties["01003"],
            ("01", "ALABAMA", "BALDWIN"),
        )

    def test_collect_counties_rejects_conflicting_details(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            silver_folder = Path(temporary_directory)
            columns = [
                "county_fips",
                "state_fips",
                "state",
                "county_name",
            ]
            write_csv(
                silver_folder / "storm_events_2016.csv",
                columns,
                [
                    {
                        "county_fips": "01001",
                        "state_fips": "01",
                        "state": "ALABAMA",
                        "county_name": "AUTAUGA",
                    }
                ],
            )
            write_csv(
                silver_folder / "storm_events_2017.csv",
                columns,
                [
                    {
                        "county_fips": "01001",
                        "state_fips": "01",
                        "state": "ALABAMA",
                        "county_name": "OTHER NAME",
                    }
                ],
            )

            with self.assertRaisesRegex(
                ValueError,
                "Conflicting county details for FIPS 01001",
            ):
                collect_counties(silver_folder)

    def test_prepare_db_import_writes_all_four_import_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            silver_folder = root / "silver"
            gold_folder = root / "gold"
            output_folder = root / "db_import"

            write_csv(
                silver_folder / "storm_events_2016.csv",
                [
                    "county_fips",
                    "state_fips",
                    "state",
                    "county_name",
                ],
                [
                    {
                        "county_fips": "01001",
                        "state_fips": "01",
                        "state": "ALABAMA",
                        "county_name": "AUTAUGA",
                    }
                ],
            )

            write_csv(
                gold_folder / "county_peril_year.csv",
                [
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
                ],
                [
                    {
                        "county_fips": "01001",
                        "year": "2016",
                        "peril": "Hail",
                        "event_count": "2",
                        "property_damage_usd": "100.00",
                        "property_damage_reported_count": "1",
                        "property_damage_missing_count": "1",
                        "crop_damage_usd": "0",
                        "crop_damage_reported_count": "2",
                        "crop_damage_missing_count": "0",
                    }
                ],
            )

            write_csv(
                gold_folder / "county_peril_hazard.csv",
                [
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
                ],
                [
                    {
                        "county_fips": "01001",
                        "peril": "Hail",
                        "period_start_year": "2016",
                        "period_end_year": "2025",
                        "event_count": "2",
                        "hazard_score": "75.0",
                        "comparison_counties": "10",
                        "property_damage_usd": "100.00",
                        "property_damage_missing_count": "1",
                        "crop_damage_usd": "0",
                        "crop_damage_missing_count": "0",
                    }
                ],
            )

            write_csv(
                silver_folder / "synthetic_portfolio.csv",
                [
                    "property_id",
                    "county_fips",
                    "sum_insured_usd",
                    "construction_type",
                ],
                [
                    {
                        "property_id": "PROP-000001",
                        "county_fips": "01001",
                        "sum_insured_usd": "250000",
                        "construction_type": "Masonry",
                    }
                ],
            )

            result = prepare_db_import(
                silver_folder,
                gold_folder,
                output_folder,
            )

            self.assertEqual(result["county_count"], 1)
            self.assertEqual(result["storm_events_agg_count"], 1)
            self.assertEqual(result["hazard_score_count"], 1)
            self.assertEqual(result["property_count"], 1)

            expected_files = [
                "counties.csv",
                "storm_events_agg.csv",
                "hazard_scores.csv",
                "properties.csv",
            ]
            for filename in expected_files:
                self.assertTrue((output_folder / filename).exists())

            with (output_folder / "counties.csv").open(
                "r",
                encoding="utf-8",
                newline="",
            ) as source:
                county_rows = list(csv.DictReader(source))

            self.assertEqual(
                county_rows[0],
                {
                    "county_fips": "01001",
                    "state_fips": "01",
                    "state_name": "ALABAMA",
                    "county_name": "AUTAUGA",
                },
            )

            with (output_folder / "storm_events_agg.csv").open(
                "r",
                encoding="utf-8",
                newline="",
            ) as source:
                annual_rows = list(csv.DictReader(source))

            self.assertEqual(len(annual_rows[0]), 8)
            self.assertEqual(annual_rows[0]["peril"], "Hail")

            with (output_folder / "properties.csv").open(
                "r",
                encoding="utf-8",
                newline="",
            ) as source:
                property_rows = list(csv.DictReader(source))

            self.assertEqual(property_rows[0]["property_id"], "PROP-000001")


if __name__ == "__main__":
    unittest.main()