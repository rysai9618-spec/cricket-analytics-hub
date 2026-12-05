from contextlib import contextmanager
import json
import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from backend.app.main import create_app
from backend.tests import test_database as database_fixtures


class StubDatabase:
    """Offline failure/empty-source fixture; never used by the application factory."""
    def __init__(self, session=None, error=None):
        self.session = session
        self.error = error
        self.calls = 0
        self.settings = Mock(database="fixture_schema")

    @contextmanager
    def read(self):
        self.calls += 1
        if self.error:
            raise self.error
        yield self.session

    def close(self):
        pass


class APITests(unittest.TestCase):
    def test_liveness_and_methodology_work_without_database(self):
        database = StubDatabase(error=RuntimeError("must not connect"))
        with TestClient(create_app(database)) as client:
            live = client.get("/api/v1/health/live")
            self.assertEqual(live.json(), {"status": "ok", "api_version": "v1"})
            policy = client.get("/api/v1/methodology")
            self.assertEqual(policy.status_code, 200)
            self.assertEqual({i["issue_id"] for i in policy.json()["data"]["issues"]}, {"M01", "M02", "M03", "M04"})
            self.assertTrue(all(i["release_status"] == "withheld" for i in policy.json()["data"]["definitions"] if i["issue_ids"]))
        self.assertEqual(database.calls, 0)

    def test_readiness_failure_does_not_expose_exception_or_credentials(self):
        secret = "fixture-password-must-not-appear"
        database = StubDatabase(error=OperationalError("SELECT secret", {}, Exception(secret)))
        with TestClient(create_app(database)) as client:
            for path in ("/health/ready", "/filters", "/matches"):
                response = client.get("/api/v1" + path)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()["error"]["code"], "DATA_SOURCE_UNAVAILABLE")
                self.assertNotIn(secret, response.text)
                self.assertNotIn("SELECT secret", response.text)
                self.assertEqual(response.headers["x-request-id"], response.json()["error"]["request_id"])

    def test_readiness_success_is_explicitly_not_reconciliation(self):
        database = StubDatabase(session=database_fixtures.DatabaseTests().schema_session())
        with TestClient(create_app(database)) as client:
            response = client.get("/api/v1/health/ready")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reconciliation"], "unverified")

    def test_invalid_queries_fail_before_database_access_without_echoing_input(self):
        database = StubDatabase(error=RuntimeError("must not connect"))
        cases = ("page=0", "page_size=101", "sort=credential-sentinel", "phase=death",
                 "team_id=-1", "season=invalid", "date_from=2026-02-01&date_to=2026-01-01",
                 "date_from=2026-01-01T00:00:00",
                 "unknown=credential-sentinel", "season=" + "&season=".join(["2008"] * 51))
        with TestClient(create_app(database)) as client:
            for query in cases:
                with self.subTest(query=query):
                    response = client.get("/api/v1/matches?" + query)
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(response.json()["error"]["code"], "INVALID_QUERY")
                    self.assertNotIn("credential-sentinel", response.text)
        self.assertEqual(database.calls, 0)

    def test_empty_match_population_is_success_with_honest_provenance(self):
        session = Mock()
        session.select.side_effect = [[{"total": 0}], [{"first_match_date": None, "last_match_date": None}]]
        with TestClient(create_app(StubDatabase(session=session))) as client:
            response = client.get("/api/v1/matches?season=2008&season=2008&page=3")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["data"]["items"], [])
        self.assertEqual(body["data"]["pagination"]["total_pages"], 0)
        self.assertFalse(body["data"]["pagination"]["has_previous"])
        self.assertEqual(body["meta"]["applied_filters"]["season"], [2008])
        source = body["meta"]["sources"][0]
        self.assertEqual(source["verification"], "database_read")
        self.assertIsNone(source["snapshot_id"])
        self.assertIsNone(source["refreshed_at"])

    def test_unexpected_failure_is_sanitized_and_not_reraised(self):
        database = StubDatabase(error=RuntimeError("fixture-private-connection-url"))
        with TestClient(create_app(database)) as client:
            response = client.get("/api/v1/health/ready")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("fixture-private", response.text)

    def test_methods_unknown_paths_and_queryless_endpoints(self):
        with TestClient(create_app(StubDatabase())) as client:
            self.assertEqual(client.post("/api/v1/health/live").status_code, 405)
            self.assertEqual(client.get("/api/v1/not-an-endpoint").status_code, 404)
            for path in ("/health/live", "/health/ready", "/methodology"):
                self.assertEqual(client.get("/api/v1" + path + "?unexpected=1").status_code, 422)
            schema = client.get("/api/v1/openapi.json").json()
            self.assertIn("/api/v1/health/ready", schema["paths"])
            self.assertNotIn("password", json.dumps(schema).lower())
