import unittest
from decimal import Decimal

from pipelines.clean_noaa import parse_damage


class DamageParserTests(unittest.TestCase):
    def test_k_suffix(self):
        self.assertEqual(parse_damage("2.00K"), Decimal("2000"))

    def test_m_suffix(self):
        self.assertEqual(parse_damage("1.25M"), Decimal("1250000"))

    def test_b_suffix(self):
        self.assertEqual(parse_damage("1.5B"), Decimal("1500000000"))

    def test_plain_zero(self):
        self.assertEqual(parse_damage("0"), Decimal("0"))

    def test_blank_is_missing(self):
        self.assertIsNone(parse_damage(""))

    def test_invalid_value_raises_error(self):
        with self.assertRaises(ValueError):
            parse_damage("12X")


if __name__ == "__main__":
    unittest.main()