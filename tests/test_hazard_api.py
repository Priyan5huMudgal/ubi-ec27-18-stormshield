import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend import main as api


class FakeCursor:
    def __init__(self, total=0, rows=None, perils=None):
        self.total = total
        self.rows = rows or []
        self.perils = perils or []
        self.fetchall_calls = 0
        self.queries = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query, parameters=None):
        self.queries.append((query, parameters))

    def fetchone(self):
        return (self.total,)

    def fetchall(self):
        self.fetchall_calls += 1
        if self.fetchall_calls == 1:
            return self.rows
        return self.perils


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def cursor(self):
        return self.fake_cursor


class HazardSearchTests(unittest.TestCase):
    def setUp(self):
        self.user = {
            "user_id": 1,
            "username": "demo_senior",
            "role": "senior_reviewer",
        }

    def test_returns_hazard_rows_and_available_perils(self):
        rows = [
            (
                "12029",
                "DIXIE",
                "FLORIDA",
                "Flood",
                60.38,
                6,
                2016,
                2025,
                9,
                3817081.0,
            )
        ]
        cursor = FakeCursor(
            total=1,
            rows=rows,
            perils=[("Flood",), ("Hail",)],
        )

        with patch.object(
            api,
            "connect_to_database",
            return_value=FakeConnection(cursor),
        ):
            result = api.search_hazards(
                q="Florida",
                peril=None,
                limit=25,
                offset=0,
                current_user=self.user,
            )

        self.assertEqual(result["total"], 1)
        self.assertEqual(result["available_perils"], ["Flood", "Hail"])
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["county_fips"], "12029")
        self.assertEqual(result["items"][0]["county_name"], "DIXIE")
        self.assertEqual(result["items"][0]["state_name"], "FLORIDA")
        self.assertEqual(result["items"][0]["peril"], "Flood")
        self.assertEqual(result["items"][0]["hazard_score"], 60.38)
        self.assertEqual(result["items"][0]["event_count"], 6)
        self.assertEqual(result["items"][0]["period_start_year"], 2016)
        self.assertEqual(result["items"][0]["period_end_year"], 2025)
        self.assertEqual(result["items"][0]["property_count"], 9)
        self.assertEqual(result["items"][0]["total_insured_usd"], 3817081.0)

    def test_applies_peril_filter_and_pagination(self):
        cursor = FakeCursor(
            total=0,
            rows=[],
            perils=[("Hail",)],
        )

        with patch.object(
            api,
            "connect_to_database",
            return_value=FakeConnection(cursor),
        ):
            result = api.search_hazards(
                q="",
                peril="Hail",
                limit=10,
                offset=20,
                current_user=self.user,
            )

        self.assertEqual(result["items"], [])
        self.assertEqual(result["total"], 0)

        count_parameters = cursor.queries[0][1]
        page_parameters = cursor.queries[1][1]

        self.assertEqual(count_parameters[-2:], ("Hail", "Hail"))
        self.assertEqual(page_parameters[-4:], ("Hail", "Hail", 10, 20))

    def test_database_error_returns_service_unavailable(self):
        with patch.object(
            api,
            "connect_to_database",
            side_effect=RuntimeError("database unavailable"),
        ):
            with self.assertRaises(HTTPException) as raised:
                api.search_hazards(
                    q="Florida",
                    peril=None,
                    limit=25,
                    offset=0,
                    current_user=self.user,
                )

        self.assertEqual(raised.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()