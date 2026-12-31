import csv
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from pipelines import generate_portfolio, generate_renewals


class FixedDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 1, 1)


class PortfolioGeneratorTests(unittest.TestCase):
    def write_hazard_file(self, path, county_fips):
        with path.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=["county_fips"])
            writer.writeheader()
            for fips in county_fips:
                writer.writerow({"county_fips": fips})

    def test_creates_expected_properties_with_valid_values(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            hazard_file = root / "hazards.csv"
            output_file = root / "silver" / "portfolio.csv"
            self.write_hazard_file(
                hazard_file,
                ["01001", "01003", "01005"],
            )

            with (
                patch.object(generate_portfolio, "HAZARD_FILE", hazard_file),
                patch.object(generate_portfolio, "OUTPUT_FILE", output_file),
                patch.object(generate_portfolio, "PROPERTY_COUNT", 5),
                patch.object(
                    sys,
                    "argv",
                    ["generate_portfolio", "--seed", "13"],
                ),
            ):
                generate_portfolio.main()

            with output_file.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as source:
                rows = list(csv.DictReader(source))

            self.assertEqual(len(rows), 5)
            self.assertEqual(rows[0]["property_id"], "PROP-000001")
            self.assertEqual(rows[-1]["property_id"], "PROP-000005")

            for row in rows:
                self.assertIn(
                    row["county_fips"],
                    {"01001", "01003", "01005"},
                )
                self.assertGreaterEqual(
                    int(row["sum_insured_usd"]),
                    generate_portfolio.MIN_SUM_INSURED,
                )
                self.assertLessEqual(
                    int(row["sum_insured_usd"]),
                    generate_portfolio.MAX_SUM_INSURED,
                )
                self.assertIn(
                    row["construction_type"],
                    generate_portfolio.CONSTRUCTION_TYPES,
                )

    def test_same_seed_creates_same_portfolio(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            hazard_file = root / "hazards.csv"
            output_file = root / "portfolio.csv"
            self.write_hazard_file(hazard_file, ["01001", "01003"])

            with (
                patch.object(generate_portfolio, "HAZARD_FILE", hazard_file),
                patch.object(generate_portfolio, "OUTPUT_FILE", output_file),
                patch.object(generate_portfolio, "PROPERTY_COUNT", 5),
                patch.object(
                    sys,
                    "argv",
                    ["generate_portfolio", "--seed", "42"],
                ),
            ):
                generate_portfolio.main()
                first_output = output_file.read_text(encoding="utf-8")

                generate_portfolio.main()
                second_output = output_file.read_text(encoding="utf-8")

            self.assertEqual(first_output, second_output)

    def test_missing_hazard_file_stops_generation(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            missing_file = root / "missing.csv"

            with (
                patch.object(
                    generate_portfolio,
                    "HAZARD_FILE",
                    missing_file,
                ),
                patch.object(
                    generate_portfolio,
                    "OUTPUT_FILE",
                    root / "portfolio.csv",
                ),
                patch.object(
                    sys,
                    "argv",
                    ["generate_portfolio", "--seed", "42"],
                ),
            ):
                with self.assertRaises(SystemExit):
                    generate_portfolio.main()

    def test_empty_hazard_file_stops_generation(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            hazard_file = root / "hazards.csv"
            self.write_hazard_file(hazard_file, [])

            with (
                patch.object(generate_portfolio, "HAZARD_FILE", hazard_file),
                patch.object(
                    generate_portfolio,
                    "OUTPUT_FILE",
                    root / "portfolio.csv",
                ),
                patch.object(
                    sys,
                    "argv",
                    ["generate_portfolio", "--seed", "42"],
                ),
            ):
                with self.assertRaises(SystemExit):
                    generate_portfolio.main()


class RenewalGeneratorTests(unittest.TestCase):
    def write_portfolio_file(self, path, properties):
        columns = [
            "property_id",
            "county_fips",
            "sum_insured_usd",
            "construction_type",
        ]
        with path.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=columns)
            writer.writeheader()
            writer.writerows(properties)

    def test_creates_sorted_renewals_from_portfolio(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            portfolio_file = root / "portfolio.csv"
            output_file = root / "renewals.csv"
            properties = [
                {
                    "property_id": "PROP-000001",
                    "county_fips": "01001",
                    "sum_insured_usd": "250000",
                    "construction_type": "Masonry",
                },
                {
                    "property_id": "PROP-000002",
                    "county_fips": "01003",
                    "sum_insured_usd": "500000",
                    "construction_type": "Frame",
                },
                {
                    "property_id": "PROP-000003",
                    "county_fips": "01005",
                    "sum_insured_usd": "750000",
                    "construction_type": "Steel",
                },
            ]
            self.write_portfolio_file(portfolio_file, properties)

            with (
                patch.object(
                    generate_renewals,
                    "PORTFOLIO_FILE",
                    portfolio_file,
                ),
                patch.object(generate_renewals, "OUTPUT_FILE", output_file),
                patch.object(generate_renewals, "RENEWAL_COUNT", 5),
                patch.object(generate_renewals, "date", FixedDate),
            ):
                generate_renewals.main()

            with output_file.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as source:
                rows = list(csv.DictReader(source))

            self.assertEqual(len(rows), 3)
            self.assertEqual(
                [row["renewal_date"] for row in rows],
                sorted(row["renewal_date"] for row in rows),
            )

            for row in rows:
                self.assertTrue(row["renewal_id"].startswith("DEMO-REN-"))
                self.assertIn(
                    row["property_id"],
                    {item["property_id"] for item in properties},
                )
                self.assertIn(
                    row["county_fips"],
                    {item["county_fips"] for item in properties},
                )
                self.assertEqual(row["workflow_status"], "pending_review")
                self.assertEqual(row["data_source"], "synthetic_demo")

                renewal_date = date.fromisoformat(row["renewal_date"])
                days_ahead = (renewal_date - FixedDate.today()).days
                self.assertGreaterEqual(days_ahead, 1)
                self.assertLessEqual(days_ahead, generate_renewals.DAYS_AHEAD)

    def test_same_seed_and_date_create_same_renewals(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            portfolio_file = root / "portfolio.csv"
            output_file = root / "renewals.csv"
            properties = [
                {
                    "property_id": f"PROP-{number:06d}",
                    "county_fips": "01001",
                    "sum_insured_usd": str(100000 + number),
                    "construction_type": "Masonry",
                }
                for number in range(1, 6)
            ]
            self.write_portfolio_file(portfolio_file, properties)

            with (
                patch.object(
                    generate_renewals,
                    "PORTFOLIO_FILE",
                    portfolio_file,
                ),
                patch.object(generate_renewals, "OUTPUT_FILE", output_file),
                patch.object(generate_renewals, "RENEWAL_COUNT", 4),
                patch.object(generate_renewals, "date", FixedDate),
            ):
                generate_renewals.main()
                first_output = output_file.read_text(encoding="utf-8")

                generate_renewals.main()
                second_output = output_file.read_text(encoding="utf-8")

            self.assertEqual(first_output, second_output)

    def test_empty_portfolio_raises_error(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            portfolio_file = root / "portfolio.csv"
            output_file = root / "renewals.csv"
            self.write_portfolio_file(portfolio_file, [])

            with (
                patch.object(
                    generate_renewals,
                    "PORTFOLIO_FILE",
                    portfolio_file,
                ),
                patch.object(generate_renewals, "OUTPUT_FILE", output_file),
            ):
                with self.assertRaisesRegex(ValueError, "No properties found"):
                    generate_renewals.main()


if __name__ == "__main__":
    unittest.main()