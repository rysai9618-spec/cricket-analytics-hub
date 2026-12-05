"""Offline failure/aggregation fixtures; never used as application fallback data."""
from contextlib import contextmanager
from datetime import date
import unittest
from unittest.mock import MagicMock, Mock, patch

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, literal
from sqlalchemy.exc import OperationalError, TimeoutError

from backend.app.database import Database
from backend.app.main import create_app
from backend.app.queries import BowlingQuery
from backend.app.repositories.analytics import AnalyticsRepository
from backend.app.settings import Settings


def row(player, innings, balls, runs, wickets, dots):
    return dict(player_id=player, person_id='aaaaaaaa' if player == 1 else 'bbbbbbbb',
                player_name='Fixture A' if player == 1 else 'Fixture B', innings=innings,
                legal_balls=balls, runs_conceded=runs, wickets=wickets, dots=dots)


class FixtureSession:
    def __init__(self, *, fail=False, empty=False):
        self.fail, self.empty = fail, empty
        self.parts = []
        self.parameters = []

    def select(self, statement, parameters=None):
        parameters = parameters or {}
        columns = list(statement.selected_columns.keys())
        if columns == ['season']:
            return [] if self.empty else [{'season': 2008}, {'season': 2009}]
        if 'person_id' in columns:
            season = parameters['internal_bowling_season']
            self.parts.append(season)
            self.parameters.append(dict(parameters))
            if self.fail and season == 2009:
                raise OperationalError('SELECT private-sql-sentinel', {},
                    Exception('private-credential-sentinel'), connection_invalidated=True)
            return ([row(1, 1, 100, 10, 20, 20)] if season == 2008 else
                    [row(1, 1, 400, 300, 20, 200), row(2, 1, 501, 501, 39, 100)])
        if columns == ['player_id', 'matches']:
            return [] if self.empty else [{'player_id': 1, 'matches': 2}, {'player_id': 2, 'matches': 1}]
        if columns == ['first_match_date', 'last_match_date']:
            return [{'first_match_date': date(2008, 4, 18), 'last_match_date': date(2009, 5, 24)}]
        raise AssertionError('Unexpected fixture query shape')


class FixtureDatabase:
    def __init__(self, sessions):
        self.sessions = sessions
        self.calls = self.exits = 0

    @contextmanager
    def read(self):
        value = self.sessions[self.calls]
        self.calls += 1
        try:
            if isinstance(value, Exception):
                raise value
            yield value
        finally:
            self.exits += 1

    def close(self):
        pass


class ReliabilityTests(unittest.TestCase):
    def test_qualification_rounding_and_pagination_follow_complete_raw_merge(self):
        session = FixtureSession()
        page = AnalyticsRepository(session).bowling(BowlingQuery(page_size=1))
        self.assertEqual(page.pagination.total_items, 2)
        self.assertTrue(page.pagination.has_next)
        self.assertEqual(page.items[0].player.person_id, 'aaaaaaaa')
        metrics = page.items[0].metrics
        self.assertEqual(metrics.innings.value, 2)
        self.assertEqual(metrics.matches_played.value, 2)
        self.assertEqual(metrics.wickets.value, 40)
        # Neither part qualifies alone; the final disjoint population does.
        for key, expected in [('economy', 3.72), ('average', 7.75),
                              ('strike_rate', 12.5), ('team_scoreless_dot_pct', 44)]:
            metric = getattr(metrics, key)
            self.assertEqual(metric.status, 'available')
            self.assertEqual(metric.value, expected)
        self.assertEqual(metrics.economy.numerator, 310)
        self.assertEqual(metrics.economy.denominator, 500)
        self.assertEqual(session.parts, [2008, 2009])

    def test_partitions_retain_bound_filters_and_empty_population_is_honest(self):
        session = FixtureSession()
        query = BowlingQuery(season=[2008, 2009], phase=['death'], innings_no=[2],
                             date_from=date(2008, 1, 1), date_to=date(2009, 12, 31))
        AnalyticsRepository(session).bowling(query)
        for parameters in session.parameters:
            self.assertEqual(parameters['season'], [2008, 2009])
            self.assertEqual(parameters['phase'], ['Death'])
            self.assertEqual(parameters['innings'], [2])
            self.assertEqual(parameters['date_from'], date(2008, 1, 1))
            self.assertEqual(parameters['date_to'], date(2009, 12, 31))
        empty = FixtureSession(empty=True)
        result = AnalyticsRepository(empty).bowling(BowlingQuery(season=[9999]))
        self.assertEqual(result.items, [])
        self.assertEqual(result.pagination.total_items, 0)
        self.assertEqual(empty.parts, [])

    def test_middle_partition_failure_is_not_retried_or_published_and_next_request_recovers(self):
        failed, healthy = FixtureSession(fail=True), FixtureSession()
        database = FixtureDatabase([failed, healthy])
        with TestClient(create_app(database)) as client:
            bad = client.get('/api/v1/bowling?page_size=2')
            good = client.get('/api/v1/bowling?page_size=2')
        self.assertEqual(bad.status_code, 503)
        self.assertNotIn('data', bad.json())
        self.assertEqual(bad.json()['error']['code'], 'DATA_SOURCE_UNAVAILABLE')
        self.assertTrue(bad.json()['error']['retryable'])
        self.assertNotIn('private-', bad.text)
        self.assertEqual(bad.headers['x-request-id'], bad.json()['error']['request_id'])
        self.assertEqual(failed.parts, [2008, 2009])
        self.assertEqual(good.status_code, 200)
        self.assertEqual(good.json()['data']['items'][0]['metrics']['wickets']['value'], 40)
        self.assertNotEqual(bad.headers['x-request-id'], good.headers['x-request-id'])
        self.assertEqual(database.calls, 2)
        self.assertEqual(database.exits, 2)

    def test_pool_wait_failure_is_sanitized_and_next_independent_request_succeeds(self):
        database = FixtureDatabase([TimeoutError('private-connection-sentinel'), FixtureSession()])
        with TestClient(create_app(database)) as client:
            failed = client.get('/api/v1/bowling')
            healthy = client.get('/api/v1/bowling')
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(failed.json()['error']['code'], 'DATA_SOURCE_UNAVAILABLE')
        self.assertNotIn('private-', failed.text)
        self.assertNotIn('data', failed.json())
        self.assertEqual(healthy.status_code, 200)
        self.assertEqual(database.calls, 2)

    def test_disconnected_transaction_is_rolled_back_and_next_connection_is_fresh(self):
        database = Database()
        database._engine = Mock()
        first, second = MagicMock(), MagicMock()
        contexts = [MagicMock(), MagicMock()]
        for context, connection in zip(contexts, [first, second]):
            context.__enter__.return_value = connection
            context.__exit__.return_value = False
        database._engine.connect.side_effect = contexts
        first.execute.side_effect = OperationalError('SELECT fixture', {}, Exception('fixture'),
                                                     connection_invalidated=True)
        second.execute.return_value.mappings.return_value.all.return_value = [{'value': 1}]
        with self.assertRaises(OperationalError):
            with database.read() as session:
                session.select(select(literal(1)))
        with database.read() as session:
            self.assertEqual(session.select(select(literal(1))), [{'value': 1}])
        for connection, context in zip([first, second], contexts):
            connection.rollback.assert_called_once()
            connection.commit.assert_not_called()
            context.__exit__.assert_called_once()
            connection.exec_driver_sql.assert_called_once_with(
                'START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY')

    def test_existing_finite_connection_and_pool_limits_are_preserved(self):
        settings = Settings('fixture', 3306, 'fixture', SecretStr('fixture'), 'fixture')
        with patch('backend.app.database.create_engine') as create_engine:
            database = Database(settings)
            database.engine
        options = create_engine.call_args.kwargs
        self.assertEqual(options['pool_size'], 3)
        self.assertEqual(options['max_overflow'], 0)
        self.assertEqual(options['pool_timeout'], 3)
        self.assertEqual(options['pool_recycle'], 300)
        self.assertTrue(options['pool_pre_ping'])
        self.assertFalse(options['echo'])
        self.assertTrue(options['hide_parameters'])
        self.assertEqual(options['isolation_level'], 'REPEATABLE READ')
        self.assertEqual(options['connect_args']['connect_timeout'], 3)
        self.assertEqual(options['connect_args']['read_timeout'], 5)
        self.assertEqual(options['connect_args']['write_timeout'], 5)
