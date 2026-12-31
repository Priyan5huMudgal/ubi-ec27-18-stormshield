import csv
import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipelines import check_noaa_headers, profile_noaa


NOAA_COLUMNS = [
    "CZ_TYPE",
    "STATE_FIPS",
    "CZ_FIPS",
    "BEGIN_YEARMONTH",
    "EVENT_TYPE",
    "DAMAGE_PROPERTY",
]


def write_noaa_gzip(folder, filename, columns, rows):
    path = Path(folder) / filename

    with gzip.open(path, "wt", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    return path


class CheckNoaaHeadersTests(unittest.TestCase):
    def test_reports_matching_and_mismatching_headers(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            folder = Path(temporary_directory)
            write_noaa_gzip(
                folder,
                "StormEvents_details_d2016_c_first.csv.gz",
                ["EVENT_ID", "STATE"],
                [],
            )
            write_noaa_gzip(
                folder,
                "StormEvents_details_d2017_c_second.csv.gz",
                ["EVENT_ID", "STATE"],
                [],
            )
            write_noaa_gzip(
                folder,
                "StormEvents_details_d2018_c_third.csv.gz",
                ["EVENT_ID", "COUNTY"],
                [],
            )

            results = check_noaa_headers.inspect_headers(folder)

        self.assertEqual(len(results), 3)
        self.assertTrue(results[0]["matches_first"])
        self.assertTrue(results[1]["matches_first"])
        self.assertFalse(results[2]["matches_first"])
        self.assertEqual(results[0]["column_count"], 2)

    def test_no_matching_files_raises_system_exit(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            with self.assertRaisesRegex(SystemExit, "No NOAA files found"):
                check_noaa_headers.inspect_headers(temporary_directory)

    def test_main_prints_header_check_results(self):
        fake_results = [
            {
                "filename": "StormEvents_details_d2016_c_test.csv.gz",
                "column_count": 2,
                "matches_first": True,
                "columns": ["EVENT_ID", "STATE"],
            }
        ]

        with (
            patch.object(
                check_noaa_headers,
                "inspect_headers",
                return_value=fake_results,
            ),
            patch("builtins.print") as mocked_print,
        ):
            check_noaa_headers.main()

        mocked_print.assert_called_once()
        self.assertIn("2 columns", mocked_print.call_args.args[0])


class ProfileNoaaTests(unittest.TestCase):
    def test_profiles_county_zone_damage_and_year_values(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            folder = Path(temporary_directory)
            file = write_noaa_gzip(
                folder,
                "StormEvents_details_d2016_c_test.csv.gz",
                NOAA_COLUMNS,
                [
                    {
                        "CZ_TYPE": "C",
                        "STATE_FIPS": "01",
                        "CZ_FIPS": "001",
                        "BEGIN_YEARMONTH": "201601",
                        "EVENT_TYPE": "Hail",
                        "DAMAGE_PROPERTY": "2.00K",
                    },
                    {
                        "CZ_TYPE": "Z",
                        "STATE_FIPS": "",
                        "CZ_FIPS": "",
                        "BEGIN_YEARMONTH": "201701",
                        "EVENT_TYPE": "",
                        "DAMAGE_PROPERTY": "",
                    },
                    {
                        "CZ_TYPE": "C",
                        "STATE_FIPS": "01",
                        "CZ_FIPS": "",
                        "BEGIN_YEARMONTH": "",
                        "EVENT_TYPE": "Hail",
                        "DAMAGE_PROPERTY": "0",
                    },
                ],
            )

            result = profile_noaa.profile_file(file)

        self.assertEqual(result["rows"], 3)
        self.assertEqual(result["cz_types"], {"C": 2, "Z": 1})
        self.assertEqual(result["county_missing_fips"], 1)
        self.assertEqual(result["year_mismatches"], 1)
        self.assertEqual(result["blank_damage"], 1)
        self.assertEqual(
            result["damage_suffixes"],
            {"K": 1, "no K/M/B suffix": 1},
        )
        self.assertEqual(result["other_damage_values"], [("0", 1)])
        self.assertEqual(result["common_event_types"][0], ("Hail", 2))

    def test_profile_noaa_returns_empty_list_without_matching_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            result = profile_noaa.profile_noaa(temporary_directory)

        self.assertEqual(result, [])

    def test_profile_main_prints_report(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            folder = Path(temporary_directory)
            write_noaa_gzip(
                folder,
                "StormEvents_details_d2016_c_test.csv.gz",
                NOAA_COLUMNS,
                [
                    {
                        "CZ_TYPE": "C",
                        "STATE_FIPS": "01",
                        "CZ_FIPS": "001",
                        "BEGIN_YEARMONTH": "201601",
                        "EVENT_TYPE": "Hail",
                        "DAMAGE_PROPERTY": "2.00K",
                    }
                ],
            )

            with patch.object(profile_noaa, "NOAA_FOLDER", folder):
                with patch("builtins.print") as mocked_print:
                    profile_noaa.main()

        self.assertGreater(mocked_print.call_count, 1)
        self.assertIn("rows:", str(mocked_print.call_args_list))


if __name__ == "__main__":
    unittest.main()