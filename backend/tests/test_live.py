"""Opt-in read-only live tests. An enabled connection failure is an ERROR, not a skip."""
import csv
import os
import unittest
from decimal import Decimal
from sqlalchemy import select, table, column, func

from backend.app.database import Database
from backend.app.services.readiness import check_readiness
from backend.app.settings import PROJECT_ROOT
from backend.app.repositories.catalog import CatalogRepository
from backend.app.queries import MatchQuery
from backend.app.main import create_app
from fastapi.testclient import TestClient


@unittest.skipUnless(os.environ.get("CRICKET_RUN_LIVE_DB_TESTS") == "1",
                     "Live database integration not opted in; offline success is not reconciliation.")
class LiveDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database = Database()
        cls.addClassCleanup(cls.database.close)
        try:
            with cls.database.read() as session:
                check_readiness(session, cls.database.settings.database)
        except Exception:
            raise RuntimeError("Live database readiness failed; integration and reconciliation are NOT verified. Run backend.diagnose.") from None

    def csv_count(self, relative):
        with (PROJECT_ROOT / relative).open(encoding="utf-8-sig", newline="") as stream:
            return sum(1 for _ in csv.DictReader(stream))

    def csv_sum(self, relative, key):
        with (PROJECT_ROOT / relative).open(encoding="utf-8-sig", newline="") as stream:
            return sum((Decimal(row[key]) for row in csv.DictReader(stream) if row[key]), Decimal(0))

    def test_fact_and_player_counts_match_real_artifacts(self):
        comparisons = {
            "fact_matches": "data/processed/cleaned_matches.csv",
            "fact_deliveries": "data/processed/deliveries_enriched.csv",
            "fact_squads": "data/processed/cleaned_squads.csv",
            "dim_players": "data/processed/players.csv"}
        with self.database.read() as session:
            for relation, artifact in comparisons.items():
                with self.subTest(table=relation):
                    result = session.select(select(func.count().label("count")).select_from(table(relation)))
                    self.assertEqual(result[0]["count"], self.csv_count(artifact))

    def test_aggregate_counts_reconcile_without_publishing_disputed_rates(self):
        comparisons = (("agg_batting_summary", "runs", "data/output/batting_summary.csv", "runs"),
                       ("agg_bowling_summary", "balls", "data/output/bowling_summary.csv", "balls"),
                       ("agg_bowling_summary", "wickets", "data/output/bowling_summary.csv", "wickets"))
        with self.database.read() as session:
            for relation, key, artifact, csv_key in comparisons:
                with self.subTest(table=relation, key=key):
                    source = table(relation, column(key))
                    total = session.select(select(func.sum(source.c[key]).label("total")))[0]["total"]
                    self.assertEqual(Decimal(total or 0), self.csv_sum(artifact, csv_key))

    def test_paginated_match_names_dates_and_outcomes_match_cleaned_data(self):
        with (PROJECT_ROOT / "data/processed/cleaned_matches.csv").open(encoding="utf-8-sig", newline="") as stream:
            expected = {r["match_id"]: r for r in csv.DictReader(stream)}
        with self.database.read() as session:
            page = CatalogRepository(session).list_matches(MatchQuery(page_size=100))
            self.assertEqual(page.pagination.total_items, len(expected))
            for match in page.items:
                row = expected[match.match_id]
                self.assertEqual(match.match_date.isoformat(), row["match_date"])
                self.assertEqual(match.team1.name, row["team1"])
                self.assertEqual(match.team2.name, row["team2"])
                self.assertEqual(match.venue.name, row["venue"])
                self.assertEqual(match.winner.name if match.winner else "", row["winner"])

    def test_live_http_readiness_filters_and_parameterized_match_selection(self):
        # Actual MySQL via the ASGI app; no stub or fallback is injected.
        with TestClient(create_app()) as client:
            ready = client.get("/api/v1/health/ready")
            self.assertEqual(ready.status_code, 200)
            self.assertEqual(ready.json()["reconciliation"], "unverified")
            choices = client.get("/api/v1/filters")
            self.assertEqual(choices.status_code, 200)
            catalog = choices.json()["data"]
            self.assertGreater(len(catalog["teams"]), 0)
            initial = client.get("/api/v1/matches?page_size=1")
            self.assertEqual(initial.status_code, 200)
            match = initial.json()["data"]["items"][0]
            params = {"season": match["season"], "team_id": match["team1"]["team_id"],
                      "venue_id": match["venue"]["venue_id"], "result_type": match["regulation_result"],
                      "date_from": match["match_date"], "date_to": match["match_date"]}
            selection = client.get("/api/v1/matches", params=params)
            self.assertEqual(selection.status_code, 200)
            selected = selection.json()
            self.assertIn(match["match_id"], [r["match_id"] for r in selected["data"]["items"]])
            for row in selected["data"]["items"]:
                self.assertEqual(row["season"], params["season"])
                self.assertEqual(row["venue"]["venue_id"], params["venue_id"])
                self.assertEqual(row["match_date"], params["date_from"])
                self.assertIn(params["team_id"], [row["team1"]["team_id"], row["team2"]["team_id"]])
            filtered_catalog = client.get("/api/v1/filters", params=params)
            self.assertEqual(filtered_catalog.status_code, 200)
            self.assertEqual(filtered_catalog.json()["data"]["seasons"], [params["season"]])
            unknown_id = max(t["team_id"] for t in catalog["teams"]) + 1
            self.assertEqual(client.get("/api/v1/matches", params={"team_id": unknown_id}).status_code, 422)
            empty = client.get("/api/v1/matches?season=9999")
            self.assertEqual(empty.status_code, 200)
            self.assertEqual(empty.json()["data"]["items"], [])
