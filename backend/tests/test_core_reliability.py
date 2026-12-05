"""Offline core-query regressions. Constructed records never serve runtime data."""
from datetime import date
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import OperationalError

from backend.app.main import create_app
from backend.app.queries import BattingQuery, MatchScope
from backend.app.repositories.analytics import AnalyticsRepository, d
from backend.tests.test_reliability import FixtureDatabase


class CoreSession:
    def __init__(self, *, fail=False, empty=False):
        self.fail, self.empty = fail, empty
        self.parts, self.parameters, self.sql = [], [], []
        self.season_reads = 0

    def select(self, statement, parameters=None):
        params = parameters or {}
        columns = list(statement.selected_columns.keys())
        if columns == ['matches', 'venues']:
            return [dict(matches=0 if self.empty else 4, venues=0 if self.empty else 1)]
        if columns == ['players']:
            return [dict(players=0 if self.empty else 3)]
        if columns in (['season'], ['season', 'matches']):
            self.season_reads += 1
            return [] if self.empty else [dict(season=s, matches=n) for s, n in [(2008, 1), (2009, 2), (2010, 1)]]
        if columns in (['team_id'], ['venue_id']):
            return [{columns[0]: value} for value in params['ids']]
        if columns == ['player_id', 'person_id', 'player_name']:
            return [dict(player_id=i, person_id=c*8, player_name='Fixture '+c) for i, c in [(1, 'a'), (2, 'b'), (3, 'c')]]
        if columns == ['player_id', 'matches']:
            return [] if self.empty else [dict(player_id=i, matches=n) for i, n in [(1, 3), (2, 1), (3, 1)]]
        if columns == ['first_match_date', 'last_match_date']:
            return [dict(first_match_date=date(2008, 4, 18), last_match_date=date(2010, 5, 24))]
        overview = columns == ['phase', 'phase_order', 'runs', 'balls', 'wickets', 'dismissals']
        appearance = columns == ['player_id', 'innings']
        season = params.get('internal_overview_season' if overview else 'internal_batting_season', 2008)
        self.parameters.append(dict(params))
        self.sql.append(str(statement.compile(dialect=mysql.dialect(paramstyle='pyformat'))))
        if overview or appearance:
            self.parts.append(season)
            if self.fail and season == 2009:
                raise OperationalError('SELECT private-sql-sentinel', {},
                    Exception('private-credential-sentinel'), connection_invalidated=True)
        if season == 2010 or self.empty:
            return []
        if overview:
            return ([dict(phase='Powerplay', phase_order=1, runs=1, balls=3, wickets=1, dismissals=1)] if season == 2008 else [
                dict(phase='Powerplay', phase_order=1, runs=4, balls=4, wickets=2, dismissals=3),
                dict(phase='Middle', phase_order=2, runs=7, balls=3, wickets=0, dismissals=1)])
        if appearance:
            return ([dict(player_id=1, innings=1), dict(player_id=3, innings=1)] if season == 2008 else
                    [dict(player_id=1, innings=2), dict(player_id=2, innings=1)])
        if columns == ['player_id', 'runs', 'balls_faced', 'fours', 'sixes', 'dots']:
            return ([dict(player_id=1, runs=100, balls_faced=200, fours=10, sixes=5, dots=100)] if season == 2008 else [
                dict(player_id=1, runs=400, balls_faced=300, fours=40, sixes=20, dots=100),
                dict(player_id=2, runs=250, balls_faced=500, fours=30, sixes=10, dots=200)])
        if columns == ['player_id', 'dismissals']:
            return [dict(player_id=1, dismissals=15)] + ([] if season == 2008 else [dict(player_id=2, dismissals=30)])
        raise AssertionError('Unexpected fixture SELECT shape')


class CoreReliabilityTests(unittest.TestCase):
    def test_overview_merges_raw_counts_and_preserves_fixture_only_season(self):
        session = CoreSession()
        result = AnalyticsRepository(session).overview(MatchScope())
        self.assertEqual(result.totals.matches.value, 4)
        self.assertEqual(result.totals.venues.value, 1)  # Distinct globally, never summed per season.
        self.assertEqual(result.totals.players_in_squads.value, 3)
        self.assertEqual(result.totals.regulation_runs.value, 12)
        self.assertEqual([s.season for s in result.seasons], [2008, 2009, 2010])
        self.assertEqual(result.seasons[2].matches.value, 1)
        self.assertEqual(result.seasons[2].regulation_runs.value, 0)
        self.assertEqual(result.seasons[2].pooled_run_rate.status, 'undefined')
        phase = result.phases[0]
        self.assertEqual(phase.phase, 'powerplay')
        self.assertEqual(phase.run_rate.value, 4.29)  # 6*5/7, not the mean of seasonal rates.
        self.assertEqual(phase.legal_balls.value, 7)
        self.assertEqual(phase.bowler_wickets.value, 3)
        self.assertEqual(phase.batter_dismissals.value, 4)
        self.assertEqual(session.parts, [2008, 2009, 2010])

    def test_batting_qualifies_and_paginates_only_after_raw_merge(self):
        session = CoreSession()
        page = AnalyticsRepository(session).batting(BattingQuery(page_size=1))
        self.assertEqual(page.pagination.total_items, 3)
        self.assertTrue(page.pagination.has_next)
        metrics = page.items[0].metrics
        self.assertEqual(page.items[0].player.person_id, 'aaaaaaaa')
        self.assertEqual(metrics.innings.value, 3)
        self.assertEqual(metrics.matches_played.value, 3)
        self.assertEqual(metrics.strike_rate.status, 'available')
        self.assertEqual(metrics.strike_rate.value, 100)
        self.assertEqual(metrics.average.value, 16.67)
        self.assertEqual(metrics.boundary_run_pct.value, 70)
        self.assertEqual(metrics.batter_dot_pct.value, 40)
        self.assertEqual(session.parts, [2008, 2009, 2010])
        qualified = AnalyticsRepository(CoreSession()).batting(BattingQuery(view='qualified_rate', sort='strike_rate'))
        self.assertEqual(qualified.pagination.total_items, 2)

    def test_zero_ball_appearance_and_phase_withholding_survive_partitioning(self):
        result = AnalyticsRepository(CoreSession()).batting(BattingQuery())
        zero = next(row.metrics for row in result.items if row.player.person_id == 'cccccccc')
        self.assertEqual(zero.innings.value, 1)
        self.assertEqual(zero.balls_faced.value, 0)
        self.assertEqual(zero.average.status, 'undefined')
        phase = AnalyticsRepository(CoreSession()).batting(BattingQuery(phase=['death']))
        for row in phase.items:
            self.assertEqual(row.metrics.strike_rate.status, 'withheld')
            self.assertIsNone(row.metrics.strike_rate.value)
            self.assertIsNone(row.metrics.strike_rate.numerator)
            self.assertIsNone(row.metrics.strike_rate.denominator)

    def test_filters_are_bound_and_retained_in_every_partition(self):
        scope = dict(season=[2008, 2009], team_id=[1], venue_id=[2], result_type=['no_result'],
                     date_from=date(2008, 1, 1), date_to=date(2009, 12, 31))
        for kind in ('overview', 'batting'):
            session = CoreSession()
            query = MatchScope(**scope) if kind == 'overview' else BattingQuery(**scope,
                represented_team_id=[1], phase=['death'], innings_no=[2])
            getattr(AnalyticsRepository(session), kind)(query)
            for params, sql in zip(session.parameters, session.sql):
                for key, value in scope.items():
                    self.assertEqual(params[key], value)
                key = 'internal_'+kind+'_season'
                self.assertIn(key, params)
                self.assertIn('%('+key+')s', sql)
                self.assertIn('is_super_over', sql)
                self.assertNotIn('2008', sql)
                if kind == 'batting':
                    self.assertEqual(params['represented'], [1])
                    self.assertEqual(params['phase'], ['Death'])
                    self.assertEqual(params['innings'], [2])

    def test_both_routes_fail_closed_mid_partition_then_next_request_recovers(self):
        for route in ('overview', 'batting'):
            with self.subTest(route=route):
                failed, healthy = CoreSession(fail=True), CoreSession()
                database = FixtureDatabase([failed, healthy])
                with TestClient(create_app(database)) as client:
                    bad = client.get('/api/v1/'+route)
                    good = client.get('/api/v1/'+route)
                self.assertEqual(bad.status_code, 503)
                self.assertEqual(bad.json()['error']['code'], 'DATA_SOURCE_UNAVAILABLE')
                self.assertTrue(bad.json()['error']['retryable'])
                self.assertNotIn('data', bad.json())
                self.assertNotIn('private-', bad.text)
                self.assertEqual(failed.parts, [2008, 2009])
                self.assertEqual(good.status_code, 200)
                self.assertEqual(database.calls, 2)
                self.assertEqual(database.exits, 2)

    def test_empty_scopes_are_empty_without_invented_partitions(self):
        session = CoreSession(empty=True)
        result = AnalyticsRepository(session).overview(MatchScope(season=[9999]))
        self.assertEqual(result.totals.regulation_runs.value, 0)
        self.assertEqual(result.seasons, [])
        self.assertEqual(result.phases, [])
        batting = AnalyticsRepository(session).batting(BattingQuery(season=[9999]))
        self.assertEqual(batting.items, [])
        self.assertEqual(batting.pagination.total_items, 0)
        self.assertEqual(session.parts, [])

    def test_scorecard_population_without_season_keeps_narrow_path(self):
        session = CoreSession()
        query = BattingQuery()
        repository = AnalyticsRepository(session)
        selected, _, params = repository.populations(query)
        narrow = select(d).cte('scorecard_deliveries')  # No season column, as in match detail.
        result = repository.batting_from_population(selected, narrow, params, query)
        self.assertEqual(session.season_reads, 0)
        self.assertEqual(session.parts, [2008])
        self.assertEqual(result.pagination.total_items, 2)
