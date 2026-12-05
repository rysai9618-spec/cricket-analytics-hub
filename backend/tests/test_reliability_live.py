"""Opt-in real-source, mixed-load and socket-timeout recovery checks.

The fault test executes one read-only SELECT SLEEP(6) on its own connection to
exercise the existing five-second driver timeout. It changes no tables/settings.
"""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import csv
import json
import os
import time
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import event, select, func

from backend.app.database import Database
from backend.app.main import create_app
from backend.app.settings import PROJECT_ROOT


def source_rows(path):
    with (PROJECT_ROOT / path).open(encoding='utf-8-sig', newline='') as stream:
        yield from csv.DictReader(stream)


class TimeoutOnceDatabase(Database):
    """Test-only fault injection; never selected by the application factory."""
    def __init__(self):
        super().__init__()
        self.inject_timeout = True
        self.sleep_calls = self.read_calls = 0

    @contextmanager
    def read(self):
        self.read_calls += 1
        with super().read() as session:
            database = self
            class FaultSession:
                def select(self, statement, parameters=None):
                    if database.inject_timeout:
                        database.inject_timeout = False
                        database.sleep_calls += 1
                        return session.select(select(func.sleep(database.settings.read_timeout + 1)))
                    return session.select(statement, parameters)
            yield FaultSession()


@unittest.skipUnless(os.environ.get('CRICKET_RUN_LIVE_DB_TESTS') == '1',
                     'Live reliability integration not opted in.')
class LiveReliabilityTests(unittest.TestCase):
    def test_every_bowler_page_matches_independently_recomputed_source_totals(self):
        expected = defaultdict(lambda: dict(innings=set(), matches=set(), balls=0, runs=0, wickets=0, dots=0))
        credited = {'bowled', 'caught', 'lbw', 'stumped', 'hit wicket', 'caught and bowled'}
        for delivery in source_rows('data/processed/deliveries_enriched.csv'):
            if delivery['is_super_over_innings'] == 'True':
                continue
            person = expected[delivery['bowler_id']]
            legal = int(delivery['wides']) == 0 and int(delivery['noballs']) == 0
            person['innings'].add((delivery['match_id'], int(delivery['innings_no'])))
            person['balls'] += int(legal)
            person['runs'] += int(delivery['runs_off_bat']) + int(delivery['wides']) + int(delivery['noballs'])
            person['wickets'] += int(delivery['is_wicket'] == 'True' and delivery['wicket_kind'] in credited)
            person['dots'] += int(legal and int(delivery['runs_total']) == 0)
        for squad in source_rows('data/processed/cleaned_squads.csv'):
            if squad['person_id'] in expected:
                expected[squad['person_id']]['matches'].add(squad['match_id'])
        timings, observed = [], []
        database = Database()
        with TestClient(create_app(database)) as client:
            page, pages = 1, 1
            while page <= pages:
                start = time.perf_counter()
                response = client.get('/api/v1/bowling', params={'page_size': 100, 'page': page})
                timings.append(round(time.perf_counter() - start, 4))
                self.assertEqual(response.status_code, 200)
                body = response.json()['data']
                pages = body['pagination']['total_pages']
                self.assertEqual(body['pagination']['total_items'], len(expected))
                observed.extend(body['items'])
                page += 1
            self.assertEqual(database.engine.pool.checkedout(), 0)
        self.assertEqual([r['player']['person_id'] for r in observed],
                         sorted(expected, key=lambda person: (-expected[person]['wickets'], person)))
        for row in observed:
            original, metrics = expected[row['player']['person_id']], row['metrics']
            for field, value in [('innings', len(original['innings'])), ('matches_played', len(original['matches'])),
                                 ('legal_balls', original['balls']), ('runs_conceded', original['runs']),
                                 ('wickets', original['wickets'])]:
                self.assertEqual(metrics[field]['value'], value)
            for field, numerator, denominator, scale, minimum in [
                ('economy', original['runs'], original['balls'], 6, 500),
                ('average', original['runs'], original['wickets'], 1, 30),
                ('strike_rate', original['balls'], original['wickets'], 1, 30),
                ('team_scoreless_dot_pct', original['dots'], original['balls'], 100, 500)]:
                metric = metrics[field]
                status = 'undefined' if denominator == 0 else 'insufficient_sample' if denominator < minimum else 'available'
                self.assertEqual(metric['status'], status)
                self.assertEqual(metric['numerator'], numerator)
                self.assertEqual(metric['denominator'], denominator)
                self.assertEqual(metric['value'], round(scale * numerator / denominator, 2) if status == 'available' else None)
        print(json.dumps({'reliability': 'all_bowler_pages', 'statuses': [200]*len(timings),
                          'seconds': timings, 'players_verified': len(expected)}), flush=True)

    def test_repeated_mixed_reads_succeed_with_existing_pool_and_timeouts(self):
        database = Database()
        query_times = []
        @event.listens_for(database.engine, 'before_cursor_execute')
        def before(connection, cursor, statement, parameters, context, executemany):
            context.reliability_started = time.perf_counter()
        @event.listens_for(database.engine, 'after_cursor_execute')
        def after(connection, cursor, statement, parameters, context, executemany):
            query_times.append(time.perf_counter() - context.reliability_started)
        results = []
        with TestClient(create_app(database)) as client:
            def get(path):
                start = time.perf_counter()
                response = client.get('/api/v1'+path)
                result = dict(path=path, status=response.status_code, seconds=round(time.perf_counter()-start, 4))
                return result, response
            for _ in range(2):
                with ThreadPoolExecutor(max_workers=3) as executor:
                    responses = list(executor.map(get, ['/overview', '/bowling?page_size=2', '/bowling?page_size=2']))
                for result, response in responses:
                    results.append(result)
                    self.assertEqual(response.status_code, 200, result)
                    self.assertEqual(response.json()['meta']['sources'][0]['verification'], 'database_read')
                self.assertEqual(database.engine.pool.checkedout(), 0)
            self.assertEqual(database.settings.read_timeout, 5)
            self.assertEqual(database.engine.pool.size(), 3)
        print(json.dumps({'reliability': 'mixed_load', 'requests': results,
                          'max_query_seconds': round(max(query_times), 4)}), flush=True)

    def test_real_socket_timeout_is_503_then_fresh_connection_recovers_without_replay(self):
        database = TimeoutOnceDatabase()
        connections, failures = [], []
        @event.listens_for(database.engine, 'connect')
        def connected(connection, record):
            connections.append(connection)
        @event.listens_for(database.engine, 'handle_error')
        def failed(context):
            original = context.original_exception
            failures.append(dict(code=original.args[0] if isinstance(original.args[0], int) else None,
                disconnect=context.is_disconnect, context_type=type(original.__context__).__name__))
        season = max(int(row['season']) for row in source_rows('data/processed/cleaned_matches.csv'))
        with TestClient(create_app(database)) as client:
            start = time.perf_counter()
            bad = client.get('/api/v1/bowling?page_size=2')
            failed_seconds = round(time.perf_counter()-start, 4)
            self.assertEqual(bad.status_code, 503)
            self.assertEqual(bad.json()['error']['code'], 'DATA_SOURCE_UNAVAILABLE')
            self.assertTrue(bad.json()['error']['retryable'])
            self.assertNotIn('data', bad.json())
            self.assertNotIn('SLEEP', bad.text.upper())
            self.assertEqual(database.engine.pool.checkedout(), 0)
            start = time.perf_counter()
            good = client.get('/api/v1/bowling', params={'season': season, 'page_size': 2})
            recovery_seconds = round(time.perf_counter()-start, 4)
            self.assertEqual(good.status_code, 200)
            self.assertTrue(good.json()['data']['items'])
            self.assertEqual(database.engine.pool.checkedout(), 0)
        self.assertEqual(database.sleep_calls, 1)
        self.assertEqual(database.read_calls, 2)
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]['code'], 2013)
        self.assertTrue(failures[0]['disconnect'])
        self.assertEqual(failures[0]['context_type'], 'TimeoutError')
        self.assertGreaterEqual(len(connections), 2)
        self.assertIsNot(connections[0], connections[-1])
        print(json.dumps({'reliability': 'intentional_socket_timeout', 'failure_status': bad.status_code,
                          'failure_seconds': failed_seconds, 'recovery_status': good.status_code,
                          'recovery_seconds': recovery_seconds, 'driver': failures[0], 'replayed': False}), flush=True)
