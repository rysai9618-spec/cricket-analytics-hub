"""Focused API/qualification/SQL safety regressions. Constructed values are test-only."""
import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import OperationalError

from backend.app.main import create_app
from backend.app.errors import APIError
from backend.app.queries import (PlayerDirectoryQuery, PlayerCompareQuery, PlayerScope,
                                 TeamQuery, VenueQuery)
from backend.app.schemas import AppliedFilters, VenueReference, TeamRow, TeamRef
from backend.app.repositories.players import PlayerRepository, batting_metrics, bowling_metrics
from backend.app.repositories.teams import team_metrics, metric_page
from backend.app.repositories.venues import venue_metrics, reference
from backend.app.services.policy import RELEASED_METRICS, BLOCKED_METRICS, methodology
from backend.tests.test_api import StubDatabase


class ExplorerTests(unittest.TestCase):
    def test_exact_approved_get_routes_are_registered(self):
        with TestClient(create_app(StubDatabase())) as client:
            schema = client.get("/api/v1/openapi.json").json()
        expected = {"health/live", "health/ready", "filters", "matches", "overview", "batting", "bowling", "methodology",
            "players", "players/compare", "players/{person_id}", "teams", "teams/{team_id}",
            "venues", "venues/{venue_id}", "matches/{match_id}", "insights"}
        self.assertEqual(set(schema["paths"]), {"/api/v1/"+path for path in expected})
        self.assertTrue(all(set(methods) == {"get"} for methods in schema["paths"].values()))

    def test_compare_validation_preserves_requested_order(self):
        query = PlayerCompareQuery(person_id=["bbbbbbbb", "aaaaaaaa"], phase=["death", "death"], innings_no=["2"])
        self.assertEqual(query.person_id, ["bbbbbbbb", "aaaaaaaa"])
        self.assertEqual(query.applied().phase, ["death"])
        self.assertEqual(query.applied().innings_no, [2])
        for ids in ([], ["aaaaaaaa"], ["aaaaaaaa", "aaaaaaaa"], ["aaaaaaaa", "bbbbbbbb", "cccccccc"], ["invalid", "bbbbbbbb"]):
            with self.subTest(ids=ids), self.assertRaises(ValidationError):
                PlayerCompareQuery(person_id=ids)

    def test_search_is_trimmed_bound_and_wildcards_are_literal(self):
        query = PlayerDirectoryQuery(q="  Name%_!  ")
        statement, params, _ = PlayerRepository(Mock()).directory_statement(query)
        sql = str(statement.compile(dialect=mysql.dialect()))
        self.assertEqual(query.q, "Name%_!")
        self.assertEqual(params["search"], "%name!%!_!!%")
        self.assertNotIn("Name%_!", sql)
        self.assertIn("ESCAPE", sql)
        self.assertIn("name_variants", sql)
        for value in ("", "   ", "a"*101):
            with self.assertRaises(ValidationError):
                PlayerDirectoryQuery(q=value)

    def test_unsupported_filters_invalid_ids_and_compare_fail_before_reads(self):
        database = StubDatabase(error=RuntimeError("must not connect"))
        paths = ("/players?q=", "/players?q=%20%20", "/players?phase=death", "/players?sort=runs",
                 "/players?unknown=private-sentinel", "/players/bad", "/players/compare",
                 "/players/compare?person_id=aaaaaaaa&person_id=aaaaaaaa",
                 "/players/aaaaaaaa?min_balls_faced=1", "/players/aaaaaaaa?opponent_id=0",
                 "/players/aaaaaaaa?innings_no=3", "/teams?phase=death", "/teams/0", "/venues/0",
                 "/venues?represented_team_id=1", "/matches/123?season=2026", "/matches/1234567890123",
                 "/insights?phase=death")
        with TestClient(create_app(database)) as client:
            for path in paths:
                with self.subTest(path=path):
                    response = client.get("/api/v1"+path)
                    self.assertEqual(response.status_code, 422)
                    self.assertNotIn("private-sentinel", response.text)
        self.assertEqual(database.calls, 0)

    def test_disputed_sort_choices_fail_before_database_access(self):
        database = StubDatabase(error=RuntimeError("must not connect"))
        with TestClient(create_app(database)) as client:
            for endpoint, sorts in (("teams", ("win_pct", "win_pct_excl_ties")),
                                    ("venues", ("venue_index", "classification", "chasing_win_pct"))):
                for sort in sorts:
                    response = client.get(f"/api/v1/{endpoint}?sort={sort}")
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(response.json()["error"]["code"], "METRIC_UNAVAILABLE")
        self.assertEqual(database.calls, 0)

    def test_source_failures_are_not_empty_successes_or_secret_disclosures(self):
        secret = "test-only-private-connection-sentinel"
        database = StubDatabase(error=OperationalError("SELECT sentinel", {}, Exception(secret)))
        paths = ("players", "players/aaaaaaaa", "players/compare?person_id=aaaaaaaa&person_id=bbbbbbbb",
                 "teams", "teams/1", "venues", "venues/1", "matches/123", "insights")
        with TestClient(create_app(database)) as client:
            for path in paths:
                response = client.get("/api/v1/"+path)
                self.assertEqual(response.status_code, 503, path)
                self.assertEqual(response.json()["error"]["code"], "DATA_SOURCE_UNAVAILABLE")
                self.assertNotIn(secret, response.text)
                self.assertNotIn("SELECT sentinel", response.text)

    def test_unknown_player_and_missing_squad_identity_are_explicit(self):
        session = Mock()
        session.select.return_value = []
        with self.assertRaises(APIError) as caught:
            PlayerRepository(session).identity("aaaaaaaa")
        self.assertEqual(caught.exception.status, 404)
        session.select.return_value = [{"player_id": 1}]
        with self.assertRaises(APIError) as caught:
            PlayerRepository(session).directory(PlayerDirectoryQuery())
        self.assertEqual(caught.exception.code, "DATA_INCONSISTENT")

    def test_player_thresholds_undefined_and_phase_withholding(self):
        n = {"matches_played": 1, "runs": 100, "balls_faced": 499, "dismissals": 29}
        result = batting_metrics(n)
        self.assertEqual(result.runs.value, 100)
        self.assertEqual(result.strike_rate.status, "insufficient_sample")
        self.assertEqual(result.average.status, "insufficient_sample")
        result = batting_metrics(n | {"balls_faced": 500, "dismissals": 30})
        self.assertEqual(result.strike_rate.value, 20)
        self.assertEqual(result.average.status, "available")
        phase = batting_metrics(n | {"balls_faced": 300}, phase=True)
        self.assertEqual(phase.strike_rate.status, "withheld")
        self.assertIsNone(phase.strike_rate.numerator)
        self.assertEqual(phase.boundary_run_pct.status, "available")
        self.assertEqual(batting_metrics({"matches_played": 0}).average.status, "undefined")
        for balls, status in ((499, "insufficient_sample"), (500, "available")):
            self.assertEqual(bowling_metrics({"matches_played": 1, "legal_balls": balls, "runs_conceded": 0}).economy.status, status)
        self.assertEqual(bowling_metrics({"matches_played": 1}).average.status, "undefined")

    def test_outcome_counts_allow_tie_overlap_but_no_unreconciled_totals(self):
        record = {"matches": 4, "wins": 2, "losses": 1, "ties": 1, "no_results": 1, "decided_matches": 3}
        result = team_metrics(record, {"runs": 100, "balls": 60})
        self.assertEqual(result.ties.value, 1)
        self.assertEqual(result.pooled_run_rate.value, 10)
        self.assertEqual(result.win_pct.status, "withheld")
        self.assertEqual(result.win_pct_excl_ties.status, "withheld")
        self.assertIsNone(result.win_pct_excl_ties.numerator)
        with self.assertRaises(APIError):
            team_metrics(record | {"matches": 3}, {})

    def test_venue_qualification_and_reference_never_compute_disputed_values(self):
        for n, status in ((9, "insufficient_sample"), (10, "available")):
            result = venue_metrics(n, {"runs": 0, "balls": 100}, {"runs": 0, "innings": n})
            self.assertEqual(result.pooled_run_rate.status, status)
            self.assertEqual(result.average_first_innings_score.status, status)
            self.assertEqual(result.pooled_run_rate.sample.count, n)
            self.assertEqual(result.classification.status, "withheld")
            self.assertIsNone(result.venue_index.denominator)
        self.assertEqual(venue_metrics(0, {}, {}).average_first_innings_score.status, "undefined")
        with self.assertRaises(ValidationError):
            VenueReference(reference_filters=AppliedFilters(), eligible_venues=0)
        applied = reference(VenueQuery(season=[2025, 2026], team_id=[1], venue_id=[2]), 2025).reference_filters
        self.assertEqual(applied.venue_id, [])
        self.assertEqual(applied.season, [2025])
        self.assertEqual(applied.team_id, [1])

    def test_stable_identifier_ties_sort_before_pagination(self):
        metric = team_metrics({"matches": 1, "wins": 1, "decided_matches": 1}, {})
        rows = [TeamRow(team=TeamRef(team_id=n, name="test fixture"), metrics=metric) for n in (3, 1, 2)]
        result = metric_page(rows, TeamQuery(page_size=1, page=2), lambda row: row.team.team_id)
        self.assertEqual(result.items[0].team.team_id, 2)
        self.assertEqual(result.pagination.total_items, 3)
        self.assertTrue(result.pagination.has_previous)
        self.assertTrue(result.pagination.has_next)
        empty = metric_page(rows, TeamQuery(page=10), lambda row: row.team.team_id)
        self.assertEqual(empty.items, [])
        self.assertTrue(empty.pagination.has_previous)

    def test_methodology_release_allowlist_and_issue_blocks_agree(self):
        definitions = {definition.metric_id: definition for definition in methodology().definitions}
        self.assertEqual({key for key, definition in definitions.items() if definition.release_status == "verified"}, RELEASED_METRICS)
        for metric_id in BLOCKED_METRICS:
            self.assertEqual(definitions[metric_id].release_status, "withheld")
        self.assertNotIn("team.win_pct", RELEASED_METRICS)
        self.assertNotIn("venue.chasing_win_pct", RELEASED_METRICS)
        self.assertIn("positive denominators", definitions["match.team_wickets"].population)
        self.assertEqual(definitions["phase.runs"].unit, "runs")
        self.assertEqual(definitions["team.legal_balls"].unit, "balls")
        self.assertEqual(definitions["match.team_wickets"].unit, "dismissals")
