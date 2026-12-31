import csv
import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipelines import build_silver


CSV_COLUMNS = [
    "EVENT_ID",
    "CZ_TYPE",
    "STATE_FIPS",
    "CZ_FIPS",
    "BEGIN_YEARMONTH",
    "BEGIN_DAY",
    "STATE",
    "CZ_NAME",
    "EVENT_TYPE",
    "DAMAGE_PROPERTY",
    "DAMAGE_CROPS",
    "INJURIES_DIRECT",
    "DEATHS_DIRECT",
]


def make_event(**changes):
    event = {
        "EVENT_ID": "10001",
        "CZ_TYPE": "C",
        "STATE_FIPS": "1",
        "CZ_FIPS": "1",
        "BEGIN_YEARMONTH": "201601",
        "BEGIN_DAY": "3",
        "STATE": "ALABAMA",
        "CZ_NAME": "AUTAUGA",
        "EVENT_TYPE": "Hail",
        "DAMAGE_PROPERTY": "2.00K",
        "DAMAGE_CROPS": "0.00K",
        "INJURIES_DIRECT": "",
        "DEATHS_DIRECT": "1",
    }
    event.update(changes)
    return event


def write_noaa_file(folder, filename, events):
    path = Path(folder) / filename
    with gzip.open(path, "wt", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(events)
    return path


class BuildSilverTests(unittest.TestCase):
    def test_parse_optional_integer(self):
        self.assertIsNone(build_silver.parse_optional_integer(""))
        self.assertEqual(build_silver.parse_optional_integer(" 3 "), 3)

    def test_parse_optional_integer_rejects_invalid_value(self):
        with self.assertRaises(ValueError):
            build_silver.parse_optional_integer("three")

    def test_clean_year_writes_county_and_skips_non_county_rows(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            raw_folder = root / "raw"
            silver_folder = root / "silver"
            raw_folder.mkdir()

            write_noaa_file(
                raw_folder,
                "StormEvents_details_d2016_c_test.csv.gz",
                [
                    make_event(),
                    make_event(EVENT_ID="10002", CZ_TYPE="Z"),
                ],
            )

            with (
                patch.object(build_silver, "RAW_FOLDER", raw_folder),
                patch.object(build_silver, "SILVER_FOLDER", silver_folder),
            ):
                county_count, skipped_count = build_silver.clean_year(2016)

            self.assertEqual(county_count, 1)
            self.assertEqual(skipped_count, 1)

            output_file = silver_folder / "storm_events_2016.csv"
            self.assertTrue(output_file.exists())

            with output_file.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as source:
                rows = list(csv.DictReader(source))

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["event_id"], "10001")
            self.assertEqual(rows[0]["begin_date"], "2016-01-03")
            self.assertEqual(rows[0]["state_fips"], "01")
            self.assertEqual(rows[0]["county_fips"], "01001")
            self.assertEqual(rows[0]["county_name"], "AUTAUGA")
            self.assertEqual(rows[0]["event_type"], "Hail")
            self.assertEqual(
                rows[0]["damage_property_usd"],
                str(build_silver.parse_damage("2.00K")),
            )
            self.assertEqual(rows[0]["injuries_direct"], "")
            self.assertEqual(rows[0]["deaths_direct"], "1")

    def test_clean_year_fails_when_no_matching_file_exists(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            raw_folder = root / "raw"
            raw_folder.mkdir()

            with patch.object(build_silver, "RAW_FOLDER", raw_folder):
                with self.assertRaisesRegex(ValueError, "found 0"):
                    build_silver.clean_year(2016)

    def test_clean_year_fails_when_multiple_files_match(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            raw_folder = root / "raw"
            raw_folder.mkdir()

            write_noaa_file(
                raw_folder,
                "StormEvents_details_d2016_c_first.csv.gz",
                [make_event()],
            )
            write_noaa_file(
                raw_folder,
                "StormEvents_details_d2016_c_second.csv.gz",
                [make_event()],
            )

            with patch.object(build_silver, "RAW_FOLDER", raw_folder):
                with self.assertRaisesRegex(ValueError, "found 2"):
                    build_silver.clean_year(2016)

    def test_clean_year_rejects_invalid_fips(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            raw_folder = root / "raw"
            raw_folder.mkdir()

            write_noaa_file(
                raw_folder,
                "StormEvents_details_d2016_c_test.csv.gz",
                [make_event(STATE_FIPS="XX")],
            )

            with (
                patch.object(build_silver, "RAW_FOLDER", raw_folder),
                patch.object(build_silver, "SILVER_FOLDER", root / "silver"),
            ):
                with self.assertRaisesRegex(ValueError, "invalid county FIPS"):
                    build_silver.clean_year(2016)

    def test_clean_year_rejects_begin_year_mismatch(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            raw_folder = root / "raw"
            raw_folder.mkdir()

            write_noaa_file(
                raw_folder,
                "StormEvents_details_d2016_c_test.csv.gz",
                [make_event(BEGIN_YEARMONTH="201701")],
            )

            with (
                patch.object(build_silver, "RAW_FOLDER", raw_folder),
                patch.object(build_silver, "SILVER_FOLDER", root / "silver"),
            ):
                with self.assertRaisesRegex(ValueError, "does not match"):
                    build_silver.clean_year(2016)

    def test_clean_year_rejects_invalid_calendar_date(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            raw_folder = root / "raw"
            raw_folder.mkdir()

            write_noaa_file(
                raw_folder,
                "StormEvents_details_d2016_c_test.csv.gz",
                [make_event(BEGIN_DAY="35")],
            )

            with (
                patch.object(build_silver, "RAW_FOLDER", raw_folder),
                patch.object(build_silver, "SILVER_FOLDER", root / "silver"),
            ):
                with self.assertRaises(ValueError):
                    build_silver.clean_year(2016)


if __name__ == "__main__":
    unittest.main()