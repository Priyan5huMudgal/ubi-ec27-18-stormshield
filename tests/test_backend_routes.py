import os
import unittest
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException

from backend import main as api


class FakeCursor:
    def __init__(self, fetchone_results=None, fetchall_results=None):
        self.fetchone_results = list(fetchone_results or [])
        self.fetchall_results = list(fetchall_results or [])
        self.queries = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query, parameters=None):
        self.queries.append((query, parameters))

    def fetchone(self):
        if not self.fetchone_results:
            return None
        return self.fetchone_results.pop(0)

    def fetchall(self):
        if not self.fetchall_results:
            return []
        return self.fetchall_results.pop(0)


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def cursor(self):
        return self.fake_cursor


class BackendRouteTests(unittest.TestCase):
    def setUp(self):
        self.user = {
            "user_id": 1,
            "username": "demo_senior",
            "role": "senior_reviewer",
        }

    def test_health_check(self):
        self.assertEqual(api.health_check(), {"status": "ok"})

    def test_portfolio_summary_returns_counts(self):
        cursor = FakeCursor(fetchone_results=[(20, 1234567.0)])

        with patch.object(
            api,
            "connect_to_database",
            return_value=FakeConnection(cursor),
        ):
            result = api.portfolio_summary(current_user=self.user)

        self.assertEqual(result["property_count"], 20)
        self.assertEqual(result["total_insured_usd"], 1234567.0)

    def test_portfolio_summary_database_error_returns_503(self):
        with patch.object(
            api,
            "connect_to_database",
            side_effect=RuntimeError("database unavailable"),
        ):
            with self.assertRaises(HTTPException) as raised:
                api.portfolio_summary(current_user=self.user)

        self.assertEqual(raised.exception.status_code, 503)

    def test_top_hazard_counties_returns_database_rows(self):
        cursor = FakeCursor(
            fetchall_results=[
                [
                    ("01001", "AUTAUGA", "ALABAMA", "Hail", 90.5, 12),
                ]
            ]
        )

        with patch.object(
            api,
            "connect_to_database",
            return_value=FakeConnection(cursor),
        ):
            result = api.top_hazard_counties(current_user=self.user)

        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["county_fips"], "01001")
        self.assertEqual(result["items"][0]["county_name"], "AUTAUGA")
        self.assertEqual(result["items"][0]["peril"], "Hail")
        self.assertEqual(result["items"][0]["hazard_score"], 90.5)
        self.assertEqual(result["items"][0]["event_count"], 12)

    def test_upcoming_renewals_returns_database_rows(self):
        cursor = FakeCursor(
            fetchall_results=[
                [
                    (
                        "DEMO-REN-0001",
                        "PROP-000001",
                        "AUTAUGA",
                        "ALABAMA",
                        date(2027, 1, 5),
                        250000.0,
                        "pending_review",
                    )
                ]
            ]
        )

        with patch.object(
            api,
            "connect_to_database",
            return_value=FakeConnection(cursor),
        ):
            result = api.upcoming_renewals(current_user=self.user)

        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["renewal_id"], "DEMO-REN-0001")
        self.assertEqual(result["items"][0]["renewal_date"], "2027-01-05")
        self.assertEqual(result["items"][0]["workflow_status"], "pending_review")

    def test_saved_reviews_returns_review_details(self):
        generated_at = datetime(2026, 12, 31, tzinfo=timezone.utc)
        cursor = FakeCursor(
            fetchall_results=[
                [
                    (
                        7,
                        "DEMO-REN-0001",
                        generated_at,
                        "pending_review",
                        "qwen3.5:0.8b",
                        "Evidence summary",
                        {"hazards": []},
                        [{"tool_name": "get_renewal"}],
                    )
                ]
            ]
        )

        with patch.object(
            api,
            "connect_to_database",
            return_value=FakeConnection(cursor),
        ):
            result = api.get_saved_renewal_reviews(
                renewal_id="DEMO-REN-0001",
                limit=10,
                current_user=self.user,
            )

        review = result["items"][0]
        self.assertEqual(review["review_id"], 7)
        self.assertEqual(review["renewal_id"], "DEMO-REN-0001")
        self.assertEqual(review["review_status"], "pending_review")
        self.assertEqual(review["summary"], "Evidence summary")
        self.assertEqual(review["evidence"], {"hazards": []})
        self.assertEqual(review["trace"], [{"tool_name": "get_renewal"}])

    def test_guideline_search_returns_matching_sections(self):
        cursor = FakeCursor(
            fetchall_results=[
                [
                    (
                        "underwriting_guidelines.md",
                        "Senior approval",
                        5,
                        "A senior reviewer makes the final decision.",
                        0.8,
                    )
                ]
            ]
        )
        connection = FakeConnection(cursor)
        embedding_model = Mock()
        embedding_model.encode.return_value = [0.1, 0.2, 0.3]

        with (
            patch.object(api, "connect_to_database", return_value=connection),
            patch.object(api, "get_embedding_model", return_value=embedding_model),
            patch.object(api, "register_vector"),
        ):
            result = api.search_guidelines(
                q="senior approval",
                current_user=self.user,
            )

        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(
            result["items"][0]["section_title"],
            "Senior approval",
        )
        self.assertEqual(result["items"][0]["similarity_score"], 0.8)
        embedding_model.encode.assert_called_once()

    def test_login_returns_token_for_valid_credentials(self):
        cursor = FakeCursor(
            fetchone_results=[
                ("demo_senior", "stored-hash", "senior_reviewer", True)
            ]
        )
        form_data = SimpleNamespace(
            username=" demo_senior ",
            password="example-password",
        )

        with (
            patch.object(
                api,
                "connect_to_database",
                return_value=FakeConnection(cursor),
            ),
            patch.object(api._password_hash, "verify", return_value=True),
            patch.object(
                api,
                "create_access_token",
                return_value=("test-token", 1800),
            ),
        ):
            result = api.login(form_data=form_data)

        self.assertEqual(result["access_token"], "test-token")
        self.assertEqual(result["token_type"], "bearer")
        self.assertEqual(result["expires_in"], 1800)
        self.assertEqual(result["user"]["username"], "demo_senior")
        self.assertEqual(result["user"]["role"], "senior_reviewer")

    def test_login_rejects_unknown_user(self):
        cursor = FakeCursor(fetchone_results=[None])
        form_data = SimpleNamespace(
            username="unknown",
            password="example-password",
        )

        with patch.object(
            api,
            "connect_to_database",
            return_value=FakeConnection(cursor),
        ):
            with self.assertRaises(HTTPException) as raised:
                api.login(form_data=form_data)

        self.assertEqual(raised.exception.status_code, 401)

    def test_current_user_reads_active_user_from_database(self):
        cursor = FakeCursor(
            fetchone_results=[
                (1, "demo_senior", "senior_reviewer", True)
            ]
        )

        with (
            patch.dict(os.environ, {"JWT_SECRET_KEY": "unit-test-secret"}),
            patch.object(
                api.jwt,
                "decode",
                return_value={"sub": "demo_senior"},
            ),
            patch.object(
                api,
                "connect_to_database",
                return_value=FakeConnection(cursor),
            ),
        ):
            result = api.get_current_user(token="unit-test-token")

        self.assertEqual(result["username"], "demo_senior")
        self.assertEqual(result["role"], "senior_reviewer")

    def test_current_user_rejects_invalid_token(self):
        with (
            patch.dict(os.environ, {"JWT_SECRET_KEY": "unit-test-secret"}),
            patch.object(
                api.jwt,
                "decode",
                side_effect=api.jwt.InvalidTokenError("bad token"),
            ),
        ):
            with self.assertRaises(HTTPException) as raised:
                api.get_current_user(token="invalid-token")

        self.assertEqual(raised.exception.status_code, 401)

    def test_role_check_allows_required_role(self):
        check_senior = api.require_role("senior_reviewer")
        result = check_senior(current_user=self.user)

        self.assertEqual(result, self.user)

    def test_role_check_rejects_other_role(self):
        check_senior = api.require_role("senior_reviewer")
        other_user = {
            "user_id": 2,
            "username": "demo_underwriter",
            "role": "underwriter",
        }

        with self.assertRaises(HTTPException) as raised:
            check_senior(current_user=other_user)

        self.assertEqual(raised.exception.status_code, 403)

    def test_senior_decision_updates_review_and_audit_for_all_decisions(self):
        decided_at = datetime(2026, 12, 31, tzinfo=timezone.utc)

        for decision in ("approved", "declined", "referred"):
            with self.subTest(decision=decision):
                note = f"Reviewed the evidence and marked {decision}."
                cursor = FakeCursor(
                    fetchone_results=[
                        ("pending_review",),
                        (decision, decided_at),
                    ]
                )
                request = api.ReviewDecisionRequest(
                    decision=decision,
                    note=note,
                )

                with patch.object(
                    api,
                    "connect_to_database",
                    return_value=FakeConnection(cursor),
                ):
                    result = api.record_senior_decision(
                        renewal_id="DEMO-REN-0001",
                        review_id=7,
                        request=request,
                        current_user=self.user,
                    )

                self.assertEqual(result["review_status"], decision)
                self.assertEqual(result["decision_note"], note)
                self.assertEqual(result["decided_by"], "demo_senior")

                audit_query, audit_parameters = cursor.queries[-1]
                self.assertIn("INSERT INTO audit_log", audit_query)
                self.assertEqual(
                    audit_parameters[:4],
                    (
                        "DEMO-REN-0001",
                        7,
                        "senior_decision_recorded",
                        "demo_senior",
                    ),
                )
                self.assertEqual(
                    audit_parameters[4].obj,
                    {"decision": decision, "note": note},
                )

    def test_senior_decision_rejects_already_decided_review(self):
        cursor = FakeCursor(fetchone_results=[("approved",)])
        request = api.ReviewDecisionRequest(
            decision="referred",
            note="This note is long enough for the request.",
        )

        with patch.object(
            api,
            "connect_to_database",
            return_value=FakeConnection(cursor),
        ):
            with self.assertRaises(HTTPException) as raised:
                api.record_senior_decision(
                    renewal_id="DEMO-REN-0001",
                    review_id=7,
                    request=request,
                    current_user=self.user,
                )

        self.assertEqual(raised.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
