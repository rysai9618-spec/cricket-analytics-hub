"""Opt-in read-only reproduction of core-query contention and disconnect recovery."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from threading import Barrier
import time
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import event

from backend.app.database import Database
from backend.app.main import create_app
from backend.app.queries import MatchScope, BattingQuery
from backend.app.repositories.analytics import AnalyticsRepository
from backend.tests.test_reliability_live import TimeoutOnceDatabase, source_rows


@unittest.skipUnless(os.environ.get('CRICKET_RUN_LIVE_DB_TESTS') == '1', 'Live core reliability not opted in.')
class LiveCoreReliabilityTests(unittest.TestCase):
    def test_competing_overview_and_batting_reads_succeed_with_existing_limits(self):
        database, independent = Database(), Database()
        query_times, failures, requests = [], [], []
        for engine in (database.engine, independent.engine):
            @event.listens_for(engine, 'before_cursor_execute')
            def before(connection, cursor, statement, parameters, context, executemany):
                context.core_started = time.perf_counter()

            @event.listens_for(engine, 'after_cursor_execute')
            def after(connection, cursor, statement, parameters, context, executemany):
                query_times.append(time.perf_counter()-context.core_started)

            @event.listens_for(engine, 'handle_error')
            def failed(context):
                failures.append(type(context.original_exception).__name__)

        try:
            with TestClient(create_app(database)) as client:
                for route in ('overview', 'batting'):
                    barrier = Barrier(6)

                    def read(number):
                        barrier.wait(timeout=10)
                        start = time.perf_counter()
                        if number < 3:
                            path = '/api/v1/'+route+('?page_size=100' if route == 'batting' else '')
                            response = client.get(path)
                            requests.append(dict(path=path, status=response.status_code,
                                seconds=round(time.perf_counter()-start, 4)))
                            self.assertEqual(response.status_code, 200, requests[-1])
                            self.assertEqual(response.json()['meta']['sources'][0]['verification'], 'database_read')
                            return response.json()['data']
                        with independent.read() as session:
                            repository = AnalyticsRepository(session)
                            result = (repository.overview(MatchScope()) if route == 'overview' else
                                      repository.batting(BattingQuery(page_size=100)))
                            return result.model_dump(mode='json')

                    with ThreadPoolExecutor(max_workers=6) as executor:
                        results = list(executor.map(read, range(6)))
                    for result in results[1:]:
                        self.assertEqual(result, results[0])
                    for db in (database, independent):
                        self.assertEqual(db.engine.pool.checkedout(), 0)
                        self.assertEqual(db.engine.pool.size(), 3)
                        self.assertEqual(db.settings.read_timeout, 5)
                self.assertEqual(failures, [])
        finally:
            independent.close()
            database.close()
        print(json.dumps(dict(reliability='core_competing_reads', requests=requests,
            max_query_seconds=round(max(query_times), 4), independent_reads=6)), flush=True)

    def test_each_core_route_returns_503_on_real_disconnect_then_recovers_without_replay(self):
        season = max(int(row['season']) for row in source_rows('data/processed/cleaned_matches.csv'))
        timings = []
        for route in ('overview', 'batting'):
            with self.subTest(route=route):
                database = TimeoutOnceDatabase()
                connections, errors = [], []

                @event.listens_for(database.engine, 'connect')
                def connected(connection, record):
                    connections.append(connection)

                @event.listens_for(database.engine, 'handle_error')
                def failed(context):
                    error = context.original_exception
                    errors.append(dict(code=error.args[0], disconnect=context.is_disconnect,
                                       context=type(error.__context__).__name__))

                with TestClient(create_app(database)) as client:
                    start = time.perf_counter()
                    bad = client.get('/api/v1/'+route)
                    bad_seconds = round(time.perf_counter()-start, 4)
                    self.assertEqual(bad.status_code, 503)
                    self.assertEqual(bad.json()['error']['code'], 'DATA_SOURCE_UNAVAILABLE')
                    self.assertTrue(bad.json()['error']['retryable'])
                    self.assertNotIn('data', bad.json())
                    self.assertNotIn('SLEEP', bad.text.upper())
                    self.assertEqual(database.engine.pool.checkedout(), 0)
                    start = time.perf_counter()
                    good = client.get('/api/v1/'+route, params={'season': season})
                    good_seconds = round(time.perf_counter()-start, 4)
                    self.assertEqual(good.status_code, 200)
                    self.assertEqual(database.engine.pool.checkedout(), 0)
                self.assertEqual(database.sleep_calls, 1)
                self.assertEqual(database.read_calls, 2)
                self.assertEqual(errors, [dict(code=2013, disconnect=True, context='TimeoutError')])
                self.assertGreaterEqual(len(connections), 2)
                self.assertIsNot(connections[0], connections[-1])
                timings.append(dict(route=route, failure_status=503, failure_seconds=bad_seconds,
                                    recovery_status=200, recovery_seconds=good_seconds, replayed=False))
        print(json.dumps(dict(reliability='core_disconnect_recovery', requests=timings)), flush=True)
