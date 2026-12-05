import csv
import unittest
from datetime import date
from unittest.mock import Mock

from sqlalchemy import select
from sqlalchemy.dialects import mysql

from backend.app.errors import APIError
from backend.app.queries import MatchScope, MatchQuery
from backend.app.repositories.catalog import CatalogRepository, match_predicates, matches
from backend.app.settings import PROJECT_ROOT


class RepositoryTests(unittest.TestCase):
    def test_filters_bind_values_and_fixture_team_membership_is_or(self):
        query = MatchScope(season=[2026, 2008, 2008], team_id=[2, 1], venue_id=[3],
            date_from=date(2008, 1, 1), date_to=date(2026, 12, 31), result_type=["tie"])
        predicates, params = match_predicates(query)
        sql = str(select(matches).where(*predicates).compile(dialect=mysql.dialect()))
        self.assertNotIn("2026", sql)
        self.assertNotIn("2008-01-01", sql)
        self.assertIn(" OR ", sql)
        self.assertEqual(params["season"], [2008, 2026])
        self.assertEqual(params["team_id"], [1, 2])
        self.assertEqual(params["result_type"], ["tie"])

    def test_unknown_query_ids_are_not_treated_as_empty_population(self):
        session = Mock()
        session.select.return_value = []
        with self.assertRaises(APIError) as caught:
            CatalogRepository(session).list_matches(MatchQuery(team_id=[1]))
        self.assertEqual(caught.exception.status, 422)

    def real_match_fixture(self):
        # Real saved project data for offline row-mapping verification only.
        folder = PROJECT_ROOT / "data/output/powerbi"
        def rows(name):
            with (folder / name).open(encoding="utf-8-sig", newline="") as stream:
                return list(csv.DictReader(stream))
        row = rows("fact_matches.csv")[0]
        team_names = {int(r["team_id"]): r["team_name"] for r in rows("dim_teams.csv")}
        venue_names = {int(r["venue_id"]): r for r in rows("dim_venues.csv")}
        for key in ("season", "venue_id", "team1_id", "team2_id", "winner_id", "is_tie", "is_no_result", "has_super_over", "margin_runs", "margin_wickets"):
            row[key] = int(float(row[key])) if row[key] else None
        row["method"] = row["method"] or None
        row.update(team1_name=team_names[row["team1_id"]], team2_name=team_names[row["team2_id"]],
                   winner_name=team_names.get(row["winner_id"]),
                   venue_name=venue_names[row["venue_id"]]["venue_name"],
                   city=venue_names[row["venue_id"]]["city"] or None)
        return row

    def test_real_saved_match_maps_without_recomputing_an_outcome(self):
        row = self.real_match_fixture()
        session = Mock()
        session.select.side_effect = [[{"total": 1}], [row]]
        page = CatalogRepository(session).list_matches(MatchQuery())
        item = page.items[0]
        self.assertEqual(item.match_id, row["match_id"])
        self.assertEqual(item.winner.team_id if item.winner else None, row["winner_id"])
        self.assertEqual(item.regulation_result, row["result_type"])
        self.assertEqual(item.venue.name, row["venue_name"])
        self.assertIsNone(item.method)
        self.assertEqual(session.select.call_args.args[1]["page_size"], 25)

    def test_missing_dimension_joins_fail_instead_of_partial_success(self):
        session = Mock()
        session.select.side_effect = [[{"total": 1}], []]
        with self.assertRaises(APIError) as caught:
            CatalogRepository(session).list_matches(MatchQuery())
        self.assertEqual(caught.exception.code, "DATA_INCONSISTENT")

    def test_conflicting_result_flags_fail_without_reclassifying_the_match(self):
        row = self.real_match_fixture() | {"is_no_result": 1}
        session = Mock()
        session.select.side_effect = [[{"total": 1}], [row]]
        with self.assertRaises(APIError) as caught:
            CatalogRepository(session).list_matches(MatchQuery())
        self.assertEqual(caught.exception.code, "DATA_INCONSISTENT")

    def test_pagination_is_counted_before_slicing_and_has_stable_tiebreaker(self):
        session = Mock()
        session.select.side_effect = [[{"total": 50}], []]
        page = CatalogRepository(session).list_matches(MatchQuery(page=3, page_size=25))
        self.assertEqual(page.pagination.total_pages, 2)
        self.assertTrue(page.pagination.has_previous)
        self.assertFalse(page.pagination.has_next)
        self.assertEqual(page.items, [])
        self.assertEqual(session.select.call_count, 1)
        session.select.side_effect = [[{"total": 1}], [self.real_match_fixture()]]
        CatalogRepository(session).list_matches(MatchQuery(order="asc"))
        sql = str(session.select.call_args.args[0].compile(dialect=mysql.dialect()))
        self.assertIn("fact_matches.match_date ASC, fact_matches.match_id ASC", sql)
